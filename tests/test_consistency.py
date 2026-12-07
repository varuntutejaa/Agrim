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
    """docs/SENSORS.md shows the same figures as web/src/costs.json (the financial
    model's Base case), and every sourced row carries its citation."""
    costs = json.loads((ROOT / "web/src/costs.json").read_text())
    doc = (ROOT / "docs/SENSORS.md").read_text().split("## 6.")[1]
    L = lambda n: f"{n / 1e5:.1f}"
    hardware = sum(c["unit_inr"] * c["qty"] for c in costs["capital"])
    installation = hardware * costs["installation"]["pct_of_hardware"] / 100
    capital = hardware + installation + costs["software"]["inr"]
    amounts = {}
    for r in costs["running"]:
        if "pct_of_hardware" in r:
            amounts[r["id"]] = hardware * r["pct_of_hardware"] / 100
        elif "red_hotspots" in r:
            amounts[r["id"]] = (r["flood_days"] + r["false_alarm_days"]) * r["red_hotspots"] * r["inr_per_hotspot_day"]
        elif "messages" in r:
            amounts[r["id"]] = r["messages"] * r["inr_per_sms"]
        else:
            amounts[r["id"]] = r["inr"]
    running = sum(amounts.values())
    # The financial model's Base case, in ₹ lakh.
    assert (L(hardware), L(installation), L(capital), L(running)) == ("150.8", "15.1", "200.8", "60.6")
    for c in costs["capital"]:
        assert f"| {c['item']} | {c['qty']} × " in doc and f"| {L(c['unit_inr'] * c['qty'])} |" in doc, c["id"]
    for r in costs["running"]:
        assert f"| {r['item']} |" in doc and f"| {L(amounts[r['id']])} |" in doc, r["id"]
    for c in costs["capital"] + costs["running"]:
        assert c["basis"] in ("sourced", "assumption")
        if c["basis"] == "sourced":
            assert c.get("cite") and c["cite"] in doc and c.get("url") and c["url"] in doc, f"{c.get('id')}: needs its citation"
    assert "**200.8**" in doc and "**60.6**" in doc and costs["financial_case"].split(":")[1].strip()[:40] in doc


def test_hotspot_counts_match_the_list():
    import csv
    rows = list(csv.DictReader(open(ROOT / "data/hotspots.csv")))
    on_map = sum(r["geocode_status"] == "found" for r in rows)
    assert (len(rows), on_map) == (21, 19), "update the '21 listed, 19 on the map' wording"


def test_method_page_shows_the_engines_own_settings():
    """web/src/components/about/engineMethod.json is copied from flood_ml_engine/config and api/engine_view.py."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("method", ROOT / "scripts" / "engine_method_json.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    shown = json.loads(m.OUT.read_text())
    assert shown == m.build(), "run: python scripts/engine_method_json.py"
    assert shown["vuln_floor"] == 0.4 and shown["tier_thresholds"] == [50.345, 59.3, 70.15]
    assert shown["matrix"]["moderate"] == {"Q1": "YELLOW", "Q2": "YELLOW", "Q3": "ORANGE", "Q4": "ORANGE"}


def test_one_source_of_risk():
    """The MCG risk engine is the only risk on the site: the earlier rules, ML model, backtest and
    overrides are gone (kept in Git history), and nothing serves a stored live forecast."""
    from api import main
    paths = set(main.app.openapi()["paths"])
    assert {"/engine/live", "/engine/at", "/routes/check", "/orders/{zone}", "/alerts/draft", "/sathi/chat"} <= paths
    for gone in ("/forecast/latest", "/forecast/at", "/backtest", "/model/status", "/hotspots", "/rain/latest",
                 "/network/critical", "/overrides", "/feedback", "/scorecard"):
        assert gone not in paths, gone
    assert not (ROOT / "model").exists() and not (ROOT / "api" / "snapshot.py").exists()
    stored = {p.name for p in (ROOT / "web" / "public" / "snapshot").glob("*.json")}
    assert stored <= {"engine_sim.json", "imd_sim.json", "meta.json"}               # no stored live forecast
    sim = json.loads((ROOT / "web" / "public" / "snapshot" / "engine_sim.json").read_text())
    assert sim["mode"] == "replay" and sim["date"] == "2026-08-23"


def test_pages_never_call_a_level_a_probability():
    words = ("probability of flooding", "chance of flooding", "% chance", "confidence:")
    for f in list((ROOT / "web" / "src").rglob("*.tsx")) + list((ROOT / "web" / "src").rglob("*.ts")):
        text = f.read_text().lower()
        for w in words:
            assert w not in text, f"{f.relative_to(ROOT)} says {w!r}"
