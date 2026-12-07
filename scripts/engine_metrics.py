"""The MCG risk engine's historical event-alignment figures, recomputed from its stored results.

Shown on About > How risk is worked out. Read from the engine's own outputs, not from its write-up:
  results/risk_imerg/event_day_risk.csv, results/risk_era5/event_day_risk.csv
      peak warning per hotspot on documented storm days, IMERG model and the earlier ERA5 model
  results/hazard_imerg/hazard_model_comparison_16_dates.csv
      16 documented storm dates: hazard band and day rank within that year's Jun-Sep, both models

These are alignment with documented events on RECORDED rain (replays), not prediction accuracy:
no false-alarm rate (days without reports are not labelled), a small sample, and labels from news
reports that are not verified on the ground.

  PYTHONPATH=. .venv/bin/python scripts/engine_metrics.py
writes web/src/components/about/engineMetrics.json.
"""
import json

import pandas as pd

from pipeline.config import ROOT

RES = ROOT / "flood_ml_engine" / "results"
OUT = ROOT / "web" / "src" / "components" / "about" / "engineMetrics.json"
PROBABLE = "probable_positive_needs_verification"


def compute() -> dict:
    out = {}
    for src in ("imerg", "era5"):
        r = pd.read_csv(RES / f"risk_{src}" / "event_day_risk.csv")
        p = r[r.label_class == PROBABLE].drop_duplicates(["hotspot_id", "date_ist"])
        out[src] = {"probable_n": int(len(p)), "orange_or_red": int(p.peak_warning.isin(["ORANGE", "RED"]).sum()),
                    "yellow_or_above": int(p.peak_warning.isin(["YELLOW", "ORANGE", "RED"]).sum()),
                    "dates": int(p.date_ist.nunique())}
    d = pd.read_csv(RES / "hazard_imerg" / "hazard_model_comparison_16_dates.csv")
    oos = d[d.evaluation_split.str.startswith("out-of-sample")]
    biggest_date = (pd.read_csv(RES / "risk_imerg" / "event_day_risk.csv").query("label_class == @PROBABLE")
                    .groupby("date_ist").size().sort_values().tail(1))
    return {
        "probable": {
            "n": out["imerg"]["probable_n"], "dates": out["imerg"]["dates"],
            "imerg": out["imerg"]["orange_or_red"], "era5": out["era5"]["orange_or_red"],
            "imerg_pct": round(100 * out["imerg"]["orange_or_red"] / out["imerg"]["probable_n"], 1),
            "era5_pct": round(100 * out["era5"]["orange_or_red"] / out["era5"]["probable_n"], 1),
            "era5_yellow_or_above": out["era5"]["yellow_or_above"],
            "largest_date": biggest_date.index[0], "largest_date_n": int(biggest_date.iloc[0]),
        },
        "top10_2026": {"n": int(len(oos)), "imerg": int((oos.imerg_hazard_day_rank_pct >= 0.9).sum()),
                       "era5": int((oos.era5_hazard_day_rank_pct >= 0.9).sum()),
                       "provisional": bool(oos.any_provisional.all())},
        "high_severe": {"n": int(len(d)), "imerg": int(d.imerg_band.isin(["high", "severe"]).sum()),
                        "era5": int(d.era5_band.isin(["high", "severe"]).sum()),
                        "in_sample": int(d.evaluation_split.str.startswith("in-sample").sum())},
        "sources": ["flood_ml_engine/results/risk_imerg/event_day_risk.csv", "flood_ml_engine/results/risk_era5/event_day_risk.csv",
                    "flood_ml_engine/results/hazard_imerg/hazard_model_comparison_16_dates.csv"],
    }


if __name__ == "__main__":
    m = compute()
    OUT.write_text(json.dumps(m, indent=1) + "\n")
    print(json.dumps(m, indent=1))
