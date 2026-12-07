"""Checks for the offline drainage data: critical points and the proposed sensors.

Neither is a risk prediction. Risk comes only from the MCG risk engine (api/engine*.py).
"""
import json

from pipeline import critical_nodes
from pipeline.config import NETWORK_DIR, SYNTHETIC_DIR


def test_critical_points_rank_by_hotspots_served():
    nodes = json.loads((NETWORK_DIR / "network.json").read_text())["nodes"]["features"]
    out = critical_nodes.build(nodes)
    top = out["features"][0]["properties"]
    assert top["n_hotspots"] == max(f["properties"]["n_hotspots"] for f in out["features"])
    s = out["summary"]
    assert s["priority_covers"] >= 0.8 * s["n_hotspots"]
    assert [c["hotspots"] for c in s["curve"]] == sorted(c["hotspots"] for c in s["curve"])


def test_proposed_sensors_are_flagged_illustrative():
    fc = json.loads((SYNTHETIC_DIR / "proposed_sensors.geojson").read_text())
    assert fc["meta"]["is_synthetic"] is True
    assert fc["meta"]["counts"] == {"rain_gauge": 25, "drain_sensor": 43, "underpass_monitor": 8}
    assert all(f["properties"]["status"] == "proposed" for f in fc["features"])
