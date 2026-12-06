"""Calibrate live forecast inputs to what the MCG risk engine's ERA5 model was built on.

The engine's ERA5 model (flood_ml_engine, used live by api/engine_live.py) was fitted on ERA5-Land
reanalysis: hourly rain and 0-7 cm soil moisture at 5 cells of 0.1 deg, Jun-Sep 2023-25. Live, its
inputs come from weather forecasts (ECMWF IFS, GFS, ICON via Open-Meteo), whose rain and soil
moisture are distributed differently. This script:

  1. fetches each model's archived forecasts (Open-Meteo historical-forecast API: the first hours of
     each run, stitched) at the 5 cells for Jun-Sep 2023-26;
  2. compares them with the engine's stored ERA5 inputs, hour by hour (forecast rain is the sum over
     the PRECEDING hour, so it is shifted back 1 h to the engine's [H, H+1));
  3. builds quantile maps on 2023-25 (the engine's training years): each model's hourly rain to ERA5
     rain, and ECMWF IFS 0-7 cm soil moisture to ERA5-Land's (GFS and ICON have other soil layers);
  4. checks on 2026 (held out): daily peak hazard per cell from forecast inputs, raw and mapped,
     against the hazard from ERA5 inputs.

  PYTHONPATH=. .venv/bin/python scripts/engine_live_calibration.py
writes data/model/engine_live_calibration.json and docs/ENGINE_LIVE_CALIBRATION.md.
This is input calibration only. It says nothing about how well the engine predicts waterlogging.
"""
import json
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

from api import engine_live
from pipeline.config import ROOT, USER_AGENT

OUT = ROOT / "data" / "model" / "engine_live_calibration.json"
DOC = ROOT / "docs" / "ENGINE_LIVE_CALIBRATION.md"
ARCHIVE = "https://historical-forecast-api.open-meteo.com/v1/forecast"
FIT_YEARS, TEST_YEAR = (2023, 2024, 2025), 2026
LEVELS = np.linspace(0, 1, 1001)


def fetch(model: str, year: int) -> pd.DataFrame:
    cells = engine_live.cells()
    hourly = "precipitation" + (",soil_moisture_0_to_7cm" if model == engine_live.SOIL_MODEL else "")
    params = {"latitude": ",".join(f"{c['lat']}" for c in cells), "longitude": ",".join(f"{c['lon']}" for c in cells),
              "hourly": hourly, "models": model, "start_date": f"{year}-06-01", "end_date": f"{year}-10-01", "timezone": "UTC"}
    for attempt in range(4):
        try:
            r = requests.get(ARCHIVE, params=params, timeout=120, headers={"User-Agent": USER_AGENT})
            r.raise_for_status()
            break
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    out = []
    for c, d in zip(cells, r.json()):
        h = d["hourly"]
        f = pd.DataFrame({"weather_grid_id": c["id"], "time": pd.to_datetime(h["time"], utc=True),
                          "precip": pd.to_numeric(pd.Series(h["precipitation"]), errors="coerce")})
        if "soil_moisture_0_to_7cm" in h:
            f["soil"] = pd.to_numeric(pd.Series(h["soil_moisture_0_to_7cm"]), errors="coerce")
        out.append(f)
    return engine_live.to_engine_hours(pd.concat(out, ignore_index=True))


def era5() -> pd.DataFrame:
    f = engine_live._engine().stored_features()
    return f[["weather_grid_id", "timestamp_utc", "rainfall_mm", "soil_moisture"]].rename(
        columns={"rainfall_mm": "era5_rain", "soil_moisture": "era5_soil"})


def qmap(src: np.ndarray, ref: np.ndarray) -> dict:
    src, ref = src[np.isfinite(src)], ref[np.isfinite(ref)]
    return {"src": np.round(np.quantile(src, LEVELS), 4).tolist(), "ref": np.round(np.quantile(ref, LEVELS), 4).tolist(),
            "n": int(min(len(src), len(ref)))}


def rain_stats(x: pd.Series) -> dict:
    x = x.dropna()
    return {"wet_hour_share": round(float((x > 0.1).mean()), 4), "mean_mm_h": round(float(x.mean()), 4),
            "p99_mm_h": round(float(x.quantile(0.99)), 2), "p999_mm_h": round(float(x.quantile(0.999)), 2), "max_mm_h": round(float(x.max()), 1)}


def daily_peak_hazard(eng, hourly: pd.DataFrame) -> pd.Series:
    feats = eng.build_features(hourly)
    hz = eng.hazard(feats.reset_index(drop=True))
    d = hz.prediction_time_utc.dt.tz_convert("Asia/Kolkata").dt.date
    return hz.assign(day=d).groupby(["weather_grid_id", "day"]).hazard_index.max()


def main():
    e = era5()
    eng = engine_live._engine()
    maps, stats, test = {}, {}, {}
    soil_fit = soil_ref = None
    by_model = {}
    for m in engine_live.MODELS:
        parts = []
        for y in FIT_YEARS + (TEST_YEAR,):
            parts.append(fetch(m, y))
            print(f"fetched {m} {y}")
        fc = pd.concat(parts, ignore_index=True).merge(e, on=["weather_grid_id", "timestamp_utc"], how="inner")
        by_model[m] = fc
        fit = fc[fc.timestamp_utc.dt.year.isin(FIT_YEARS)]
        maps[m] = qmap(fit.rain_1h_mm.to_numpy(float), fit.era5_rain.to_numpy(float))
        stats[m] = {"hours_compared": int(len(fit)), "forecast": rain_stats(fit.rain_1h_mm), "era5": rain_stats(fit.era5_rain),
                    "corr_24h_totals": round(float(fit.groupby("weather_grid_id").apply(
                        lambda g: g.set_index("timestamp_utc").rain_1h_mm.rolling(24).sum().corr(
                            g.set_index("timestamp_utc").era5_rain.rolling(24).sum())).mean()), 3)}
        if m == engine_live.SOIL_MODEL:
            soil = qmap(fit.soil_moisture.to_numpy(float), fit.era5_soil.to_numpy(float))
            soil_fit = {"bias": round(float((fit.soil_moisture - fit.era5_soil).mean()), 4),
                        "corr": round(float(fit.soil_moisture.corr(fit.era5_soil)), 3),
                        "forecast_median": round(float(fit.soil_moisture.median()), 3), "era5_median": round(float(fit.era5_soil.median()), 3)}
            soil_ref = soil
    cal = {"built_at": datetime.now(timezone.utc).isoformat(timespec="minutes"), "fit_years": list(FIT_YEARS),
           "months": "Jun-Sep", "source": ARCHIVE, "rain": maps, "soil": soil_ref, "soil_model": engine_live.SOIL_MODEL,
           "stats": stats, "soil_stats": soil_fit,
           "note": "Quantile maps from each model's archived short-range forecasts to the engine's ERA5 inputs, "
                   "same cells and hours. Input calibration only, not a test of waterlogging prediction."}
    OUT.write_text(json.dumps(cal, separators=(",", ":")))
    engine_live.calibration.cache_clear()

    # 2026 held out: engine hazard from forecast inputs (raw and mapped) vs from ERA5 inputs.
    base = e[e.timestamp_utc.dt.year == TEST_YEAR].rename(columns={"era5_rain": "rain_1h_mm", "era5_soil": "soil_moisture"})
    ref = daily_peak_hazard(eng, base)
    soil26 = by_model[engine_live.SOIL_MODEL]
    soil26 = soil26[soil26.timestamp_utc.dt.year == TEST_YEAR][["weather_grid_id", "timestamp_utc", "soil_moisture"]]
    band = lambda h: pd.cut(h, [-1, 10, 25, 50, 75, 101], right=False, labels=False)
    for m, fc in by_model.items():
        t = fc[fc.timestamp_utc.dt.year == TEST_YEAR][["weather_grid_id", "timestamp_utc", "rain_1h_mm"]].merge(soil26, on=["weather_grid_id", "timestamp_utc"])
        row = {}
        for kind, frame in (("raw", t), ("mapped", engine_live.apply_calibration(t, m))):
            h = daily_peak_hazard(eng, frame)
            j = pd.concat([h.rename("fc"), ref.rename("era5")], axis=1).dropna()
            top = j.era5 >= j.era5.quantile(0.9)
            row[kind] = {"cell_days": int(len(j)), "spearman": round(float(j.fc.corr(j.era5, method="spearman")), 3),
                         "same_band": round(float((band(j.fc) == band(j.era5)).mean()), 3),
                         "mean_diff": round(float((j.fc - j.era5).mean()), 2),
                         "era5_top10pct_days_also_top10pct": round(float((j.fc[top] >= j.fc.quantile(0.9)).mean()), 3)}
        test[m] = row
    cal["test_2026"] = test
    OUT.write_text(json.dumps(cal, separators=(",", ":")))

    L = ["# Live forecast inputs vs the engine's ERA5 inputs", "",
         f"Generated by `scripts/engine_live_calibration.py` on {cal['built_at'][:10]}. Forecasts: Open-Meteo's archive of "
         "past runs (the first hours of each run, stitched), at the engine's 5 ERA5 cells. Fit on Jun-Sep 2023-25, "
         "checked on Jun-Sep 2026.", "",
         "**This is input calibration, not a test of waterlogging prediction.** It shows how far the engine's hazard "
         "moves when its ERA5 reanalysis inputs are replaced by forecast-model inputs, at short lead times; the "
         "error at 24-48 h lead will be larger.", "",
         "## Rain, hourly (2023-25)", "",
         "| Model | Hours | Wet hours (>0.1 mm) | Mean mm/h | 99th pct | 99.9th pct | Max | Corr. of 24 h totals with ERA5 |",
         "|---|---|---|---|---|---|---|---|"]
    for m, s in stats.items():
        f_, r_ = s["forecast"], s["era5"]
        L.append(f"| {m} | {s['hours_compared']:,} | {f_['wet_hour_share']:.1%} (ERA5 {r_['wet_hour_share']:.1%}) | "
                 f"{f_['mean_mm_h']} ({r_['mean_mm_h']}) | {f_['p99_mm_h']} ({r_['p99_mm_h']}) | {f_['p999_mm_h']} ({r_['p999_mm_h']}) | "
                 f"{f_['max_mm_h']} ({r_['max_mm_h']}) | {s['corr_24h_totals']} |")
    L += ["", f"## Soil moisture, 0-7 cm ({engine_live.SOIL_MODEL} vs ERA5-Land, 2023-25)", "",
          f"- Median {soil_fit['forecast_median']} vs {soil_fit['era5_median']} m³/m³; mean bias {soil_fit['bias']:+}; "
          f"correlation {soil_fit['corr']}.",
          "- GFS (0-10 cm) and ICON (0-1 cm) give other soil layers, so every live run takes ECMWF IFS soil moisture, "
          "quantile-mapped to ERA5-Land.", "",
          "## Check on 2026 (held out): daily peak hazard per cell", "",
          "| Model | Inputs | Cell-days | Spearman vs ERA5 hazard | Same hazard band | Mean difference | ERA5's top-10% days also top 10% |",
          "|---|---|---|---|---|---|---|"]
    for m, row in test.items():
        for kind, r in row.items():
            L.append(f"| {m} | {kind} | {r['cell_days']} | {r['spearman']} | {r['same_band']:.0%} | {r['mean_diff']:+} | "
                     f"{r['era5_top10pct_days_also_top10pct']:.0%} |")
    L += ["", "Live, the site uses the mapped inputs and labels every result as uncalibrated against flooding."]
    DOC.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
