#!/usr/bin/env python3
"""compare_risk_models.py: ERA5-only vs IMERG-based risk outputs, side by side (descriptive only).
Usage: python3 compare_risk_models.py [--era5 risk_out] [--imerg risk_out_imerg] [--out model_comparison]"""
import argparse, os
import pandas as pd
from scipy.stats import spearmanr
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)

ap = argparse.ArgumentParser(); ap.add_argument("--era5", default=str(ROOT / "results/risk_era5")); ap.add_argument("--imerg", default=str(ROOT / "results/risk_imerg"))
ap.add_argument("--out", default=str(ROOT / "results/model_comparison")); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
L = ["GREEN", "YELLOW", "ORANGE", "RED"]
we = pd.read_csv(os.path.join(a.era5, "event_day_warning_summary.csv"))
wi = pd.read_csv(os.path.join(a.imerg, "event_day_warning_summary.csv"))
w = we.merge(wi, on=["rain_event_id", "date_ist"], suffixes=("_era5", "_imerg"))
w["orange_plus_era5"] = w.ORANGE_era5 + w.RED_era5; w["orange_plus_imerg"] = w.ORANGE_imerg + w.RED_imerg
w = w[["rain_event_id", "date_ist", "max_hazard_era5", "max_hazard_imerg", "orange_plus_era5", "orange_plus_imerg",
       "RED_era5", "RED_imerg", "GREEN_era5", "GREEN_imerg"]]
w.to_csv(os.path.join(a.out, "event_day_warnings_era5_vs_imerg.csv"), index=False)
re_ = pd.read_csv(os.path.join(a.era5, "hotspot_risk_rankings.csv")); ri = pd.read_csv(os.path.join(a.imerg, "hotspot_risk_rankings.csv"))
r = re_[["hotspot_id", "hotspot_name_clean", "mean_risk_2023_26", "risk_rank_2023_26", "hours_orange_plus_2023_26"]].merge(
    ri[["hotspot_id", "mean_risk_2023_26", "risk_rank_2023_26", "hours_orange_plus_2023_26"]], on="hotspot_id", suffixes=("_era5", "_imerg"))
r.to_csv(os.path.join(a.out, "hotspot_rankings_era5_vs_imerg.csv"), index=False)
both = r.dropna(subset=["risk_rank_2023_26_era5", "risk_rank_2023_26_imerg"])
t20e = set(both.nsmallest(20, "risk_rank_2023_26_era5").hotspot_id); t20i = set(both.nsmallest(20, "risk_rank_2023_26_imerg").hotspot_id)
print(w.to_string(index=False))
print(f"\nranking agreement (118 ranked hotspots): Spearman {spearmanr(both.risk_rank_2023_26_era5, both.risk_rank_2023_26_imerg).correlation:.3f}; "
      f"top-20 overlap {len(t20e & t20i)}/20")
