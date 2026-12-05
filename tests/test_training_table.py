"""Training table (pipeline/training_table.py): GPS parsing and checks for the MCG list,
rolling rain sums, burst ratio, report links and the published file.
Series and points below are SYNTHETIC test values; no network calls."""
import json

from pipeline import training_table as tt


def series(hours, rain, soil=None):
    times = [f"2024-07-31T{h:02d}:00" for h in hours]
    return {"time": times, "precipitation": rain, "soil": soil or [0.3] * len(rain)}


# ---------------------------------------------------------------- GPS from the MCG list

def test_gps_text_is_read_as_printed():
    assert tt.parse_gps("28.492295 ,77.058738") == [(28.492295, 77.058738)]
    assert tt.parse_gps("28.449237\n 77.016491") == [(28.449237, 77.016491)]
    assert tt.parse_gps("28.247N,77.855E") == [(28.247, 77.855)]
    assert tt.parse_gps("28.453538, 77.058164 & 28.447011, 77.060724") == [(28.453538, 77.058164), (28.447011, 77.060724)]
    assert tt.parse_gps("") is None
    assert tt.parse_gps("28.45") is None                     # half a pair


def pt(pid, lat, lon, ward="1", zone="1"):
    return {"id": pid, "name": pid, "lat": lat, "lon": lon, "ward": ward, "zone": zone, "source_gps": f"{lat},{lon}"}


def test_typos_are_left_out_not_corrected():
    pts = [pt("A", 28.4800, 77.0990), pt("B", 28.4791, 77.0942), pt("C", 88.5157, 77.0720),     # lat typo
           pt("D", 28.4417, 73.0718), pt("E", 28.4831, 77.1644, ward="2", zone="1")]               # lon typo; far off
    keep, skipped = tt.check_points(pts)
    assert [p["id"] for p in keep] == ["A", "B"]
    why = {x["id"]: x["why"] for x in skipped}
    assert "outside the study area" in why["C"] and "outside the study area" in why["D"]
    assert "km from the nearest other point" in why["E"]
    assert all(p["lat"] in (28.48, 28.4791) for p in keep)   # kept values untouched


def test_mcg_list_keeps_no_contact_details():
    header = tt.HOTSPOT_LIST.read_text().splitlines()[0].split(",")
    assert header == ["sr_no", "ward", "zone", "hotspot_name", "gps_text", "landmark", "cause", "note"]
    text = tt.HOTSPOT_LIST.read_text()
    assert "9821395235" not in text and "Sh. Mohit Vats" not in text


# ---------------------------------------------------------------- rain

def test_rolling_sums_end_at_the_timestamp():
    s = series(range(10), [0, 0, 1, 2, 3, 4, 0, 0, 0, 5])
    cols = tt.dynamic_rows(s, ["2024-07-31T05:00", "2024-07-31T09:00"])
    assert cols["rain_1h_mm"] == [4.0, 5.0]
    assert cols["rain_3h_mm"] == [9.0, 5.0]
    assert cols["rain_6h_mm"] == [10.0, 12.0]


def test_too_short_or_gappy_history_stays_blank():
    s = series(range(6), [1, None, 1, 1, 1, 1])
    cols = tt.dynamic_rows(s, ["2024-07-31T05:00"])
    assert cols["rain_3h_mm"] == [3.0]
    assert cols["rain_6h_mm"] == [None]       # a missing hour inside the window
    assert cols["rain_24h_mm"] == [None]      # not enough history
    assert cols["burst_ratio"] == [None]      # needs rain_6h_mm


def test_burst_ratio_follows_the_spec():
    s = series(range(6), [0, 0, 0, 0, 2, 6])
    cols = tt.dynamic_rows(s, ["2024-07-31T05:00"])
    assert cols["burst_ratio"] == [round(6 / (8 + 1e-5), 3)]
    dry = tt.dynamic_rows(series(range(6), [0] * 6), ["2024-07-31T05:00"])
    assert dry["burst_ratio"] == [0.0]


# ---------------------------------------------------------------- labels

def test_reports_count_only_for_points_near_the_reported_hotspot():
    pins = {"H1": (28.4360, 77.0103)}
    near, far = pt("near", 28.4370, 77.0103), pt("far", 28.4500, 77.0103)     # ~110 m and ~1.6 km
    links = tt.link_reports([near, far], pins, 300)
    assert links == {"near": ["H1"], "far": []}
    yes = {"H1": {"2024-07-31", "2023-07-09"}}
    flood, hist = tt.labels_for("2024-07-31", [near, far], links, yes)
    assert flood == {"near": 1, "far": None}                  # far: no report covers it -> blank, not 0
    assert hist == {"near": 1, "far": None}                   # only the earlier date counts
    flood, _ = tt.labels_for("2024-08-11", [near, far], links, yes)
    assert flood["near"] == 0                                 # covered, no report that day


def test_published_file_has_the_20_spec_columns_and_honest_labels():
    t = json.loads(tt.OUT.read_text())
    assert [c["key"] for c in t["columns"]] == [c[0] for c in tt.COLUMNS]
    assert len(t["columns"]) == 20
    latest = next(s for s in t["steps"] if s["kind"] == "latest")
    assert all(v is None for v in latest["flood_reported"].values())      # not known yet
    ids = {h["hotspot_id"] for h in t["hotspots"]}
    for s in t["steps"]:
        assert set(s["cell_of"]) == ids and set(s["cell_of"].values()) <= set(s["cells"])
        for h in t["hotspots"]:
            if not h["linked_agrim_hotspots"]:
                assert s["flood_reported"][h["hotspot_id"]] is None
    skipped = {x["id"] for x in t["meta"]["skipped"]}
    assert skipped == {"MCG-078", "MCG-079"}                                # no place name or GPS in the source
    assert not skipped & ids
    by_id = {h["hotspot_id"]: h for h in t["hotspots"]}
    for pid, printed in [("MCG-005", "88.5157057,77.072096"), ("MCG-122", "289.4646027, 77.0221146")]:
        assert by_id[pid]["gps_status"] == "corrected" and by_id[pid]["source_gps"] == printed   # printed value kept
    assert "MCG-X2" not in ids                                              # merged into MCG-096
