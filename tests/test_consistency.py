"""Figures written into pages and docs must match the data they come from."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_sensor_counts_match_the_proposed_network():
    counts = json.loads((ROOT / "data/synthetic/proposed_sensors.geojson").read_text())["meta"]["counts"]
    phrase = (f"{counts['rain_gauge']} rain gauges, {counts['drain_sensor']} drain-level sensors, "
              f"{counts['underpass_monitor']} underpass monitors")
    for path in ("web/src/components/DataPage.tsx", "docs/DATA_REQUIREMENTS.md"):
        assert phrase in (ROOT / path).read_text(), f"{path} should say: {phrase}"
    page = (ROOT / "web/src/components/about/SensorsPage.tsx").read_text()
    doc = (ROOT / "docs/SENSORS.md").read_text()
    for kind, label in (("rain_gauge", "Rain gauge station"), ("drain_sensor", "Drain water-level station"),
                        ("underpass_monitor", "Underpass monitor")):
        assert f'["{label}", "{counts[kind]}"' in page, f"SensorsPage count for {label}"
        assert f"| {label} | {counts[kind]} |" in doc, f"docs/SENSORS.md count for {label}"
    assert str(sum(counts.values())) in page and str(sum(counts.values())) in doc


def test_costs_doc_matches_the_cost_data():
    """docs/SENSORS.md shows the same figures as web/src/costs.json, and every
    capital line there is either sourced (with a citation) or marked an assumption."""
    costs = json.loads((ROOT / "web/src/costs.json").read_text())
    doc = (ROOT / "docs/SENSORS.md").read_text().split("## 6.")[1]
    lakh = lambda n: f"₹{n / 1e5:.2f} lakh"
    crore = lambda n: f"₹{n / 1e7:.2f} crore"
    total = {c["id"]: c["unit_inr"] * c["qty"] for c in costs["capital"]}
    equipment = sum(total[i] for i in costs["equipment_ids"])
    installation = equipment * costs["installation_pct_of_equipment"] / 100
    capital = equipment + installation + total["software"]
    maintenance = equipment * costs["yearly"]["maintenance_pct_of_equipment"] / 100
    for c in costs["capital"]:
        assert lakh(c["unit_inr"]) in doc and lakh(total[c["id"]]) in doc, c["id"]
        assert c["basis"] in ("sourced", "assumption")
        if c["basis"] == "sourced":
            assert c.get("cite") and c["cite"] in doc, f"{c['id']}: sourced figures need their citation"
    for figure in (lakh(installation), crore(equipment), crore(capital), lakh(maintenance)):
        assert figure in doc, figure
    assert crore(capital) == "₹2.03 crore"       # the figure in the deck


def test_hotspot_counts_match_the_list():
    import csv
    rows = list(csv.DictReader(open(ROOT / "data/hotspots.csv")))
    on_map = sum(r["geocode_status"] == "found" for r in rows)
    assert (len(rows), on_map) == (21, 19), "update the '21 listed, 19 on the map' wording"
