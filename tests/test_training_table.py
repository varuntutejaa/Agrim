"""Training table (pipeline/training_table.py): rolling rain sums, burst ratio, labels
and the published file. Series below are SYNTHETIC test values; no network calls."""
import json

from pipeline import training_table as tt


def series(hours, rain, soil=None):
    times = [f"2024-07-31T{h:02d}:00" for h in hours]
    return {"time": times, "precipitation": rain, "soil": soil or [0.3] * len(rain)}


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


def test_published_file_has_the_20_spec_columns_and_honest_labels():
    t = json.loads(tt.OUT.read_text())
    assert [c["key"] for c in t["columns"]] == [c[0] for c in tt.COLUMNS]
    assert len(t["columns"]) == 20
    latest = next(s for s in t["steps"] if s["kind"] == "latest")
    assert all(v is None for v in latest["flood_reported"].values())      # not known yet
    reports = {(r["date"], r["id"]) for r in tt.load_reports() if r["flooded"] == "yes"}
    for s in t["steps"]:
        if s["kind"] != "report_day":
            continue
        for hid, v in s["flood_reported"].items():
            assert v == (1 if (s["date"], hid) in reports else 0)
        # history counts only reports BEFORE the day (no leakage)
        for hid, n in s["hist_report_count"].items():
            assert n == sum(1 for d, j in reports if j == hid and d < s["date"])
    assert {x["id"] for x in t["meta"]["skipped"]} == {"H001", "H011"}   # no coordinates
