#!/usr/bin/env python3
"""smoke_test.py: fast checks that the packaged models load and reproduce stored results (real data only)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src"))
import pandas as pd
from flood_engine import FloodRiskEngine, service

for src, saved in [("imerg", "results/hazard_imerg/hazard_scores_unit.csv.gz"), ("era5", "results/hazard_era5/hazard_scores_grid.csv.gz")]:
    e = FloodRiskEngine(src, root=ROOT)
    f = e.stored_features()
    day = f[f.prediction_time_utc.dt.strftime("%Y-%m") == "2026-08"].reset_index(drop=True)
    hz = e.hazard(day)
    s = pd.read_csv(ROOT / saved, parse_dates=["prediction_time_utc"])
    j = hz.merge(s[["weather_grid_id", "prediction_time_utc", "hazard_index"]], on=["weather_grid_id", "prediction_time_utc"], suffixes=("", "_s"))
    d = (j.hazard_index - j.hazard_index_s).abs().max()
    assert len(j) == len(day) and d < 0.5, (src, d)
    print(f"{src}: Aug 2026 hazard reproduced on {len(j):,} rows (max diff {d:.3f})")
_, peak = FloodRiskEngine("imerg", root=ROOT).replay("2026-08-07")
stored = pd.read_csv(ROOT / "results/risk_imerg/event_day_warning_summary.csv").set_index("date_ist").loc["2026-08-07"]
assert peak.warning_level.value_counts().get("RED", 0) == stored["RED"], "replay mismatch"
print("replay 2026-08-07 matches stored event summary:", peak.warning_level.value_counts().to_dict())
json.dumps(service.health()); print("service.health() OK")
print("SMOKE TEST PASSED")
