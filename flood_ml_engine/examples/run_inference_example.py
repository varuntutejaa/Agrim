#!/usr/bin/env python3
"""
run_inference_example.py: end-to-end inference on REAL stored data (no retraining, no synthetic values).

  python3 examples/run_inference_example.py            # from the package root, or any directory

Steps
  1. load the trained IMERG engine (models/ + config/)
  2. live-style path: rebuild features from raw hourly IMERG rainfall + ERA5 soil moisture for the
     9 Jul 2025 storm and score hazard and risk for every hotspot at 21:30 IST
  3. check that the rebuilt features equal the stored pipeline features (proves the live path matches training)
  4. replay a documented flood day (7 Aug 2026) and a dry hour, and show one hotspot's score breakdown
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd
from flood_engine import FloodRiskEngine

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)

eng = FloodRiskEngine("imerg", root=ROOT)
print(f"Loaded IMERG engine: {len(eng.features)} IF features, thresholds {{{', '.join(f'{k}: {v:.2f}' for k, v in eng.T.items())}}}")

# ---------------------------------------------------------------- 2. live-style scoring
t_pred = pd.Timestamp("2025-07-09 21:30", tz="Asia/Kolkata").tz_convert("UTC")   # 9 Jul 2025 storm; prediction hours fall on the UTC hour (= HH:30 IST)
start = t_pred - pd.Timedelta(hours=8 * 24)                                      # >= 168 h of history needed
rain = pd.read_csv(ROOT / "data/weather/imerg/imerg_hourly_cell.csv.gz", parse_dates=["hour"]).rename(columns={"hour": "timestamp_utc"})
rain = rain[(rain.timestamp_utc >= start) & (rain.timestamp_utc < t_pred)]
soil = pd.read_csv(ROOT / "data/weather/era5/weather_grid_hourly_clean.csv.gz", parse_dates=["timestamp_utc"]) \
    .rename(columns={"weather_grid_id": "era5_cell_id"})[["era5_cell_id", "timestamp_utc", "soil_moisture"]]
soil = soil[(soil.timestamp_utc >= start) & (soil.timestamp_utc < t_pred)]

hourly = eng.unit_hourly(rain[["imerg_cell_id", "timestamp_utc", "rain_1h_mm", "max_30min_rate_mm_h"]], soil)
feats = eng.build_features(hourly)
now = feats[feats.prediction_time_utc == t_pred].reset_index(drop=True)
hz = eng.hazard(now)
risk = eng.risk(hz)

print(f"\n[live-style] prediction time {t_pred.tz_convert('Asia/Kolkata'):%d %b %Y %H:%M} IST: unit hazard")
print(hz[["weather_grid_id", "rain_3h_mm", "rain_24h_mm", "peak_30min_rate_3h_mm_h", "soil_moisture",
          "anomaly_pct_vs_2023_25", "hazard_index", "hazard_band"]].round(2).to_string(index=False))
print("\nwarning counts over the 131 scored hotspots:", risk.warning_level.value_counts().to_dict())
print(risk.sort_values("risk_score", ascending=False).head(8)[
    ["hotspot_id", "hotspot_name_clean", "hazard_index", "V", "risk_score", "warning_level", "uncertainty_flags"]].to_string(index=False))
print(f"\nnot assessable (unverified coordinates): {len(eng.unscored_hotspots())} hotspots, e.g. #150 Sheetla Mandir Road")

# ---------------------------------------------------------------- 3. live path == stored pipeline features
stored = eng.stored_features()
s = stored[stored.prediction_time_utc == t_pred].set_index("weather_grid_id")
n = now.set_index("weather_grid_id")
cols = [c for c in eng.features]
diff = (n[cols] - s.loc[n.index, cols]).abs().to_numpy().max()
print(f"\n[consistency] max |rebuilt - stored| over {len(cols)} features x {len(n)} units: {diff:.2e}")
assert diff < 1e-6, "live feature builder disagrees with the stored pipeline"

# ---------------------------------------------------------------- 4. historical replay + dry hour
hourly_r, peak = eng.replay("2026-08-07")
print("\n[replay] 7 Aug 2026 (documented flood date; 2026 IMERG is provisional): peak warning per hotspot")
print(peak.warning_level.value_counts().to_dict())

dry_t = stored[(stored.rain_24h_mm == 0) & (stored.rain_7d_mm == 0)].prediction_time_utc.min()
dry = eng.risk(eng.hazard(stored[stored.prediction_time_utc == dry_t].reset_index(drop=True)))
print(f"\n[dry hour] {dry_t.tz_convert('Asia/Kolkata'):%d %b %Y %H:%M} IST, 0 mm in 7 days: "
      f"max hazard {dry.hazard_index.max():.2f}, warnings {dry.warning_level.value_counts().to_dict()}")
assert (dry.warning_level == "GREEN").all()

one = risk[risk.hotspot_id == 126].iloc[0]
c = hz.set_index("weather_grid_id").loc[one.weather_grid_id]
print(f"\n[one hotspot] #126 {one.hotspot_name_clean}: hazard {one.hazard_index:.1f} "
      f"(intensity {c.c_intensity:.2f}, accumulation {c.c_accumulation:.2f}, wet anomaly {c.c_anomaly_wet:.2f}, wetness {c.c_wetness:.2f}) "
      f"x vulnerability factor (0.4 + 0.6 x {one.V:.1f}/100) = risk {one.risk_score:.1f} -> {one.warning_level}")
print("\nAll scores are relative severity, not probabilities of waterlogging.")
