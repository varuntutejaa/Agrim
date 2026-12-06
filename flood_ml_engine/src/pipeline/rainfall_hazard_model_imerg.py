#!/usr/bin/env python3
"""
rainfall_hazard_model_imerg.py: IMERG-based Isolation Forest + recalibrated hazard index.
The ERA5-only model (rainfall_hazard_model.py -> results/hazard_era5/) is left untouched for comparison.

Input : imerg_features/imerg_features_unit.csv (from imerg_preprocess.py)
Output: hazard_out_imerg/  (hazard_scores_unit.csv, models/, sensitivity, event comparison incl. ERA5 model)

Same STRUCTURE as the ERA5 model (so differences come from the rainfall source, not the formula):
  H = 100 x (0.45 I + 0.35 A + 0.20 N) x (0.6 + 0.4 W)
but every rainfall THRESHOLD is re-derived from 2023-25 IMERG unit-hours (none copied from ERA5):
  intensity I    : rain_3h  ramp P80 -> P99.7 of training hours
  accumulation A : rain_24h ramp P80 -> P99.7
  wetness W      : ERA5 soil moisture ramp P25 -> P99 (training unit-hours)
  wet anomaly N  : IF percentile 0.90 -> 1.00, gated by rain_24h ramp P50 -> P90
Scores are relative severity, NOT probabilities; no labels are created; undocumented dates = unknown.
"""
import argparse, json, os
import numpy as np
import pandas as pd
import joblib
from scipy.stats import spearmanr
from sklearn.ensemble import IsolationForest
from rainfall_hazard_model import ramp, ECDF, band, BANDS, RAIN_WEIGHTS, WETNESS_FLOOR, event_dates
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


IF_FEATURES = ["rain_1h_mm", "rain_3h_mm", "rain_6h_mm", "rain_24h_mm", "rain_48h_mm", "rain_7d_mm",
               "rain_max_1h_24h_mm", "peak_30min_rate_3h_mm_h", "soil_moisture"]
LOG = [f for f in IF_FEATURES if f != "soil_moisture"]
IF_BASE = dict(n_estimators=300, max_samples=512, max_features=1.0, contamination="auto", random_state=42)
TRAIN_YEARS, TEST_YEAR = (2023, 2024, 2025), 2026
Q = {"int_lo": 0.80, "int_hi": 0.997, "acc_lo": 0.80, "acc_hi": 0.997, "wet_lo": 0.25, "wet_hi": 0.99,
     "gate_lo": 0.50, "gate_hi": 0.90}


def X_of(df):
    X = df[IF_FEATURES].copy()
    for f in LOG: X[f] = np.log1p(X[f].clip(lower=0))
    return X


def components(df, anom_pct, T):
    c = pd.DataFrame(index=df.index)
    c["c_intensity"] = ramp(df.rain_3h_mm, T["int_lo"], T["int_hi"])
    c["c_accumulation"] = ramp(df.rain_24h_mm, T["acc_lo"], T["acc_hi"])
    c["c_wetness"] = ramp(df.soil_moisture, T["wet_lo"], T["wet_hi"])
    c["c_anomaly_wet"] = ramp(anom_pct, 0.90, 1.0) * ramp(df.rain_24h_mm, T["gate_lo"], T["gate_hi"])
    return c


def H_of(c, w=RAIN_WEIGHTS, floor=WETNESS_FLOOR):
    return 100 * (w["intensity"] * c.c_intensity + w["accumulation"] * c.c_accumulation + w["anomaly"] * c.c_anomaly_wet) \
        * (floor + (1 - floor) * c.c_wetness)


def daily(df, col):
    d = df.assign(date_ist=df.prediction_time_utc.dt.tz_convert("Asia/Kolkata").dt.date.astype(str))
    return d.groupby("date_ist")[col].max()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default=str(ROOT / "data/weather/imerg/imerg_features_unit.csv.gz"))
    ap.add_argument("--events", default=str(ROOT / "data/events/historical_flood_events.csv"))
    ap.add_argument("--era5-daily", default=str(ROOT / "results/hazard_era5/daily_hazard_citywide.csv"))
    ap.add_argument("--out-dir", default=str(ROOT / "results/hazard_imerg"))
    a = ap.parse_args(); os.makedirs(os.path.join(a.out_dir, "models"), exist_ok=True)

    f = pd.read_csv(a.features, parse_dates=["prediction_time_utc", "timestamp_utc"])
    assert not f.duplicated(["weather_unit_id", "prediction_time_utc"]).any()
    ok = f[IF_FEATURES].notna().all(axis=1)
    yr = f.timestamp_utc.dt.year
    train, test = ok & yr.isin(TRAIN_YEARS), ok & (yr == TEST_YEAR)
    # unique observations: units that share an IMERG cell AND identical soil moisture are de-duplicated for fitting
    Xall = X_of(f)
    fit_idx = Xall[train].drop_duplicates().index
    print(f"unit-hours {len(f):,} | complete {ok.sum():,} | train {train.sum():,} (unique {len(fit_idx):,}) | test {test.sum():,}")

    # ---------------- thresholds from TRAINING IMERG distribution
    tr = f[train]
    T = {"int_lo": max(float(tr.rain_3h_mm.quantile(Q["int_lo"])), 0.1), "int_hi": float(tr.rain_3h_mm.quantile(Q["int_hi"])),
         "acc_lo": max(float(tr.rain_24h_mm.quantile(Q["acc_lo"])), 0.5), "acc_hi": float(tr.rain_24h_mm.quantile(Q["acc_hi"])),
         "wet_lo": float(tr.soil_moisture.quantile(Q["wet_lo"])), "wet_hi": float(tr.soil_moisture.quantile(Q["wet_hi"])),
         "gate_lo": max(float(tr.rain_24h_mm.quantile(Q["gate_lo"])), 0.5), "gate_hi": float(tr.rain_24h_mm.quantile(Q["gate_hi"]))}
    for lo, hi in [("int_lo", "int_hi"), ("acc_lo", "acc_hi"), ("wet_lo", "wet_hi"), ("gate_lo", "gate_hi")]:
        assert T[hi] > T[lo], f"degenerate threshold {lo}/{hi}: {T}"
    print("thresholds:", {k: round(v, 3) for k, v in T.items()})

    # ---------------- Isolation Forest
    model = IsolationForest(**IF_BASE).fit(Xall.loc[fit_idx])
    raw = pd.Series(np.nan, index=f.index); raw[ok] = -model.score_samples(Xall[ok])
    ecdf = ECDF(raw[train])
    f["anomaly_score_raw"] = raw.round(5)
    f["anomaly_pct_vs_2023_25"] = np.where(ok, ecdf(raw), np.nan).round(5)
    for col in ["rain_1h_mm", "rain_3h_mm", "rain_24h_mm", "rain_7d_mm", "soil_moisture", "peak_30min_rate_3h_mm_h"]:
        f[f"pct_{col}"] = ECDF(tr[col])(f[col]).round(5)
    top1 = f[test & (f.anomaly_pct_vs_2023_25 >= 0.99)]
    dry_share = float((top1.rain_24h_mm < T["gate_lo"]).mean()) if len(top1) else np.nan

    ev = event_dates(a.events)
    sens = []
    base_t = raw[test]
    for ne in (100, 300, 600):
        for ms in (256, 512, 2048):
            for mf in (0.5, 1.0):
                m = IsolationForest(n_estimators=ne, max_samples=ms, max_features=mf, random_state=42).fit(Xall.loc[fit_idx])
                s = pd.Series(-m.score_samples(Xall[test]), index=f.index[test])
                k = max(1, int(0.01 * len(s)))
                tb, ts = set(base_t.nlargest(k).index), set(s.nlargest(k).index)
                dd = daily(f.loc[test].assign(sc=s), "sc").rank(pct=True)
                evd = [d for d in ev.event_date if d in dd.index]
                sens.append(dict(n_estimators=ne, max_samples=ms, max_features=mf,
                                 spearman_vs_base_2026=round(spearmanr(base_t, s).correlation, 4),
                                 top1pct_jaccard=round(len(tb & ts) / len(tb | ts), 3),
                                 median_event_day_pct_2026=round(float(np.median(dd[evd])), 3) if evd else np.nan))
    pd.DataFrame(sens).to_csv(os.path.join(a.out_dir, "isolation_forest_sensitivity.csv"), index=False)

    # ---------------- hazard
    c = components(f, f.anomaly_pct_vs_2023_25.fillna(0), T)
    for col in c: f[col] = c[col].round(4)
    H = H_of(c)
    missing = ~ok
    f["hazard_index"] = np.where(missing, np.nan, H.round(2))
    f["hazard_band"] = np.where(missing, "unavailable_missing_weather", band(H.fillna(0)))
    f["hazard_data_flag"] = f.data_flag
    f["split"] = np.where(yr.isin(TRAIN_YEARS), "train_2023_25", np.where(yr == TEST_YEAR, "test_2026", "other"))
    f["hazard_source"] = "IMERG V07 rainfall + ERA5-Land soil moisture"

    probe = pd.DataFrame({"rain_3h_mm": [0, 0, T["int_lo"] * 0.5, T["int_lo"], (T["int_lo"] + T["int_hi"]) / 2, T["int_hi"], 2 * T["int_hi"]],
                          "rain_24h_mm": [0, 0, T["acc_lo"] * 0.5, T["acc_lo"], (T["acc_lo"] + T["acc_hi"]) / 2, T["acc_hi"], 2 * T["acc_hi"]],
                          "soil_moisture": [T["wet_lo"], T["wet_hi"], T["wet_hi"], T["wet_hi"], T["wet_hi"], T["wet_hi"], T["wet_hi"]]})
    probe["hazard"] = H_of(components(probe, np.array([0.5, 0.99, 0.95, 0.95, 0.99, 1, 1]), T)).round(1)
    assert probe.hazard.iloc[0] == 0 and probe.hazard.iloc[1] == 0, "dry must be zero"
    assert probe.hazard.is_monotonic_increasing, "hazard must rise with rain"
    probe.to_csv(os.path.join(a.out_dir, "hazard_response_checks.csv"), index=False)

    # ---------------- documented dates: IMERG model vs ERA5-only model
    season = f[f.timestamp_utc.dt.month.between(6, 9)]
    di = pd.DataFrame({"imerg_hazard_max": daily(season, "hazard_index"), "imerg_rain_24h_max": daily(season, "rain_24h_mm"),
                       "imerg_peak_30min_rate_max": daily(season, "peak_30min_rate_3h_mm_h"),
                       "imerg_anomaly_pct_max": daily(season, "anomaly_pct_vs_2023_25"),
                       "any_provisional": season.assign(p=season.data_flag.eq("imerg_provisional"), date_ist=season.prediction_time_utc.dt.tz_convert("Asia/Kolkata").dt.date.astype(str)).groupby("date_ist").p.any()})
    di["year"] = di.index.str[:4].astype(int)
    di["imerg_hazard_day_rank_pct"] = di.groupby("year").imerg_hazard_max.rank(pct=True).round(3)
    di["imerg_band"] = band(di.imerg_hazard_max.fillna(0))
    e5 = pd.read_csv(a.era5_daily, index_col="date_ist")[["hazard_index", "hazard_index_day_rank_pct_in_year", "max_band", "rain_24h_mm"]] \
        .rename(columns={"hazard_index": "era5_hazard_max", "hazard_index_day_rank_pct_in_year": "era5_hazard_day_rank_pct",
                         "max_band": "era5_band", "rain_24h_mm": "era5_rain_24h_max"})
    cmp_ = ev.merge(di.join(e5, how="left").reset_index().rename(columns={"date_ist": "event_date"}), on="event_date", how="left")
    cmp_["evaluation_split"] = np.where(cmp_.event_date.str[:4] == str(TEST_YEAR), "out-of-sample 2026", "in-sample 2023-25")
    cmp_["note"] = "descriptive only: rainfall/hazard on documented dates; not flood-prediction accuracy"
    cmp_.round(3).to_csv(os.path.join(a.out_dir, "hazard_model_comparison_16_dates.csv"), index=False)
    di.join(e5, how="left").round(3).to_csv(os.path.join(a.out_dir, "daily_hazard_citywide_imerg_vs_era5.csv"))

    # ---------------- save
    keep = ["weather_unit_id", "imerg_cell_id", "era5_cell_id", "prediction_time_utc", "timestamp_utc", "split",
            "rain_1h_mm", "rain_3h_mm", "rain_6h_mm", "rain_24h_mm", "rain_48h_mm", "rain_7d_mm", "rain_max_1h_24h_mm",
            "max_30min_rate_mm_h", "peak_30min_rate_3h_mm_h", "soil_moisture", "anomaly_score_raw", "anomaly_pct_vs_2023_25",
            "pct_rain_1h_mm", "pct_rain_3h_mm", "pct_rain_24h_mm", "pct_rain_7d_mm", "pct_soil_moisture", "pct_peak_30min_rate_3h_mm_h",
            "c_intensity", "c_accumulation", "c_wetness", "c_anomaly_wet", "hazard_index", "hazard_band", "hazard_data_flag",
            "missing_hours_168h", "provisional_in_168h", "hazard_source"]
    out = f[keep].rename(columns={"weather_unit_id": "weather_grid_id"})   # risk_engine schema
    out.to_csv(os.path.join(a.out_dir, "hazard_scores_unit.csv"), index=False)
    joblib.dump(model, os.path.join(a.out_dir, "models", "isolation_forest_imerg.joblib"))
    json.dump(dict(if_features=IF_FEATURES, log1p=LOG, if_params=IF_BASE, train_years=TRAIN_YEARS, test_year=TEST_YEAR,
                   n_train_unique=len(fit_idx), threshold_quantiles=Q, thresholds=T, rain_weights=RAIN_WEIGHTS,
                   wetness_floor=WETNESS_FLOOR, bands=BANDS,
                   anomaly_reference_quantiles=np.quantile(raw[train], np.linspace(0, 1, 1001)).round(6).tolist(),
                   note="relative severity, not probability of waterlogging"),
              open(os.path.join(a.out_dir, "models", "hazard_model_imerg_config.json"), "w"), indent=1)
    summ = dict(n_unit_hours=len(f), n_train=int(train.sum()), n_train_unique=len(fit_idx), n_test=int(test.sum()),
                thresholds={k: round(v, 3) for k, v in T.items()}, dry_share_top1pct_2026=dry_share,
                band_share_2026=pd.Series(band(H[test].fillna(0))).value_counts(normalize=True).round(4).to_dict(),
                max_hazard_dry_hours=float(H[ok & (f.rain_24h_mm < T["gate_lo"]) & (f.rain_3h_mm < T["int_lo"])].max()),
                data_flags=f.data_flag.value_counts().to_dict())
    json.dump(summ, open(os.path.join(a.out_dir, "hazard_run_summary.json"), "w"), indent=1, default=str)
    print(json.dumps(summ, indent=1, default=str)); print(probe.to_string())
    print(cmp_[["rain_event_id", "evaluation_split", "imerg_rain_24h_max", "era5_rain_24h_max", "imerg_hazard_max", "era5_hazard_max",
                "imerg_band", "era5_band", "imerg_hazard_day_rank_pct", "era5_hazard_day_rank_pct", "any_provisional"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
