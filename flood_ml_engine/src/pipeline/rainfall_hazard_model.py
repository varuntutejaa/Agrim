#!/usr/bin/env python3
"""
rainfall_hazard_model.py: Parts A + B of the hybrid flood-risk system (Gurugram)

A. Isolation Forest rainfall-anomaly model on UNIQUE ERA5-Land grid-hours
   (5 cells x hourly; never the 131x-repeated hotspot-hour table).
   Train: prediction hours in Jun-Sep 2023-2025. Chronological hold-out: 2026.
B. Interpretable dynamic hazard index (0-100) from intensity, accumulation, antecedent
   wetness and a wet-side anomaly term.

What the outputs are NOT
  * Anomaly scores are measures of how unusual an hour's weather is relative to 2023-25.
  * The hazard index is a documented, assumption-based severity scale.
  * Neither is a probability of waterlogging; no flood labels are created or used for fitting.
  * Documented flood dates are used only descriptively. Undocumented dates are "unknown",
    never "no flood", so no accuracy, precision or recall is computed.

Usage: python3 rainfall_hazard_model.py [--weather data/weather/era5/weather_features_grid.csv.gz]
                                        [--events historical_flood_events.csv] [--out-dir results/hazard_era5]
"""
import argparse, json, os
import numpy as np
import pandas as pd
import joblib
from scipy.stats import spearmanr
from sklearn.ensemble import IsolationForest
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


# ======================================================================= assumptions
IF_FEATURES = ["rainfall_mm", "rain_3h_mm", "rain_6h_mm", "rain_24h_mm", "rain_48h_mm",
               "rain_7d_mm", "rain_max_1h_24h_mm", "soil_moisture"]
LOG_FEATURES = [f for f in IF_FEATURES if f != "soil_moisture"]   # log1p: rainfall is heavily skewed
IF_BASE = dict(n_estimators=300, max_samples=512, max_features=1.0, contamination="auto", random_state=42)
TRAIN_YEARS, TEST_YEAR = (2023, 2024, 2025), 2026

# Hazard components: one feature per physical concept (see correlation table in the docs).
# Thresholds are in ERA5-Land units (which under-represent convective peaks; see Part C).
HAZARD = {
    "intensity":    {"feature": "rain_3h_mm",  "lo": 0.5,  "hi": 15.0,
                     "why": "0.5 mm/3h = trace; 15 mm/3h ~ 99.7th pct of 2023-25 ERA5 hours (5 mm/h sustained)"},
    "accumulation": {"feature": "rain_24h_mm", "lo": 2.5,  "hi": 64.5,
                     "why": "IMD 'light rain' floor (2.5 mm/day) to IMD 'heavy rain' threshold (64.5 mm/day)"},
    "wetness":      {"feature": "soil_moisture", "lo": 0.25, "hi": 0.439,
                     "why": "0.25 ~ dry-season level; 0.439 m3/m3 = ERA5-Land layer-1 saturation for this soil"},
    "anomaly":      {"lo_pct": 0.90, "hi_pct": 1.00, "wet_lo": 1.0, "wet_hi": 10.0,
                     "why": "only the most unusual 10% of hours contribute, and only when >=1-10 mm fell in 24 h"},
}
RAIN_WEIGHTS = {"intensity": 0.45, "accumulation": 0.35, "anomaly": 0.20}   # sum = 1
WETNESS_FLOOR = 0.60          # H = 100 * R * (WETNESS_FLOOR + (1-WETNESS_FLOOR) * W)
BANDS = [(0, 10, "none"), (10, 25, "low"), (25, 50, "moderate"), (50, 75, "high"), (75, 101, "severe")]


def ramp(x, lo, hi):
    return np.clip((np.asarray(x, float) - lo) / (hi - lo), 0, 1)


def transform(df):
    X = df[IF_FEATURES].copy()
    for f in LOG_FEATURES:
        X[f] = np.log1p(X[f].clip(lower=0))
    return X


class ECDF:
    """Share of reference values strictly below x (so 0 mm rain -> 0th percentile)."""
    def __init__(self, ref):
        self.ref = np.sort(np.asarray(ref, float))
    def __call__(self, x):
        return np.searchsorted(self.ref, np.asarray(x, float), side="left") / len(self.ref)


def band(h):
    out = np.empty(len(h), dtype=object)
    for lo, hi, name in BANDS:
        out[(h >= lo) & (h < hi)] = name
    return out


def hazard_components(df, anomaly_pct):
    c = pd.DataFrame(index=df.index)
    c["c_intensity"] = ramp(df[HAZARD["intensity"]["feature"]], HAZARD["intensity"]["lo"], HAZARD["intensity"]["hi"])
    c["c_accumulation"] = ramp(df[HAZARD["accumulation"]["feature"]], HAZARD["accumulation"]["lo"], HAZARD["accumulation"]["hi"])
    c["c_wetness"] = ramp(df[HAZARD["wetness"]["feature"]], HAZARD["wetness"]["lo"], HAZARD["wetness"]["hi"])
    a = HAZARD["anomaly"]
    c["c_anomaly_wet"] = ramp(anomaly_pct, a["lo_pct"], a["hi_pct"]) * ramp(df.rain_24h_mm, a["wet_lo"], a["wet_hi"])
    return c


def hazard_index(c, w=RAIN_WEIGHTS, floor=WETNESS_FLOOR):
    R = w["intensity"] * c.c_intensity + w["accumulation"] * c.c_accumulation + w["anomaly"] * c.c_anomaly_wet
    return 100 * R * (floor + (1 - floor) * c.c_wetness)


def event_dates(path):
    ev = pd.read_csv(path)
    ev = ev[ev.location_match_confidence == "city_level"][["rain_event_id", "event_date", "city_rainfall_reported"]]
    return ev.drop_duplicates("rain_event_id").reset_index(drop=True)


def daily_table(df, cols):
    """City-wide daily maxima over the 5 cells, IST calendar day."""
    d = df.assign(date_ist=df.prediction_time_utc.dt.tz_convert("Asia/Kolkata").dt.date.astype(str))
    return d.groupby("date_ist")[cols].max()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weather", default=str(ROOT / "data/weather/era5/weather_features_grid.csv.gz"))
    ap.add_argument("--events", default=str(ROOT / "data/events/historical_flood_events.csv"))
    ap.add_argument("--out-dir", default=str(ROOT / "results/hazard_era5"))
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out_dir, "models"), exist_ok=True)

    f = pd.read_csv(a.weather, parse_dates=["prediction_time_utc", "timestamp_utc"])
    f = f.sort_values(["weather_grid_id", "prediction_time_utc"]).reset_index(drop=True)
    assert not f.duplicated(["weather_grid_id", "prediction_time_utc"]).any(), "grid-hours must be unique"
    complete = f[IF_FEATURES].notna().all(axis=1)
    yr = f.timestamp_utc.dt.year
    train = complete & yr.isin(TRAIN_YEARS)
    test = complete & (yr == TEST_YEAR)
    print(f"grid-hours: {len(f):,} | complete: {complete.sum():,} | train 2023-25: {train.sum():,} | test 2026: {test.sum():,}")

    # ------------------------------------------------------------ A. Isolation Forest
    X = transform(f)
    model = IsolationForest(**IF_BASE).fit(X[train])
    raw = pd.Series(np.nan, index=f.index)
    raw[complete] = -model.score_samples(X[complete])          # higher = more anomalous
    ecdf_score = ECDF(raw[train])
    f["anomaly_score_raw"] = raw.round(5)
    f["anomaly_pct_vs_2023_25"] = np.where(complete, ecdf_score(raw), np.nan).round(5)
    f["if_flag_auto"] = np.where(complete, model.predict(X.where(complete, 0)) == -1, False)

    # historical percentiles of each driver vs 2023-25
    pct_cols = {}
    for col in ["rainfall_mm", "rain_3h_mm", "rain_24h_mm", "rain_7d_mm", "soil_moisture"]:
        e = ECDF(f.loc[train, col])
        f[f"pct_{col}"] = e(f[col]).round(5)
        pct_cols[col] = np.quantile(f.loc[train, col], np.linspace(0, 1, 1001)).round(5).tolist()

    # dry-side share of the most anomalous hours (IF is not directional)
    top1 = f[test & (f.anomaly_pct_vs_2023_25 >= 0.99)]
    dry_share = float((top1.rain_24h_mm < 1).mean()) if len(top1) else np.nan

    # ------------------------------------------------------------ A. hyperparameter sensitivity
    grid = []
    for ne in (100, 300, 600):
        for ms in (256, 512, 2048):
            for mf in (0.5, 1.0):
                grid.append(dict(n_estimators=ne, max_samples=ms, max_features=mf, random_state=42))
    grid += [dict(IF_BASE, random_state=s) for s in range(5)]
    base_test = raw[test]
    ev = event_dates(a.events)
    rows = []
    for p in grid:
        p = {k: v for k, v in p.items() if k != "contamination"}
        m = IsolationForest(contamination="auto", **p).fit(X[train])
        s = pd.Series(-m.score_samples(X[test]), index=f.index[test])
        rho = spearmanr(base_test, s).correlation
        k = int(0.01 * len(s))
        top_b, top_s = set(base_test.nlargest(k).index), set(s.nlargest(k).index)
        dd = daily_table(f.loc[test].assign(sc=s), ["sc"])
        dpct = dd.sc.rank(pct=True)
        evd = [d for d in ev.event_date if d in dpct.index]
        rows.append(dict(**p, spearman_vs_base_2026=round(rho, 4), top1pct_jaccard=round(len(top_b & top_s) / len(top_b | top_s), 3),
                         event_days_2026=len(evd), median_event_day_pct=round(float(np.median(dpct[evd])), 3) if evd else np.nan,
                         event_days_in_top10pct=int((dpct[evd] >= 0.9).sum()) if evd else 0))
    sens = pd.DataFrame(rows)
    sens.to_csv(os.path.join(a.out_dir, "isolation_forest_sensitivity.csv"), index=False)

    # ------------------------------------------------------------ B. hazard index
    comp = hazard_components(f, f.anomaly_pct_vs_2023_25.fillna(0))
    for col in comp: f[col] = comp[col].round(4)
    H = hazard_index(comp)
    missing = ~complete
    f["hazard_index"] = np.where(missing, np.nan, H.round(2))
    f["hazard_band"] = np.where(missing, "unavailable_missing_weather", band(H.fillna(0)))
    f["hazard_data_flag"] = np.where(missing, "weather_missing", np.where(f.qc_flag.fillna("") != "", f.qc_flag, "ok"))
    f["split"] = np.where(yr.isin(TRAIN_YEARS), "train_2023_25", np.where(yr == TEST_YEAR, "test_2026", "other"))

    # response checks on constructed inputs (unit tests of the formula, not data)
    probe = pd.DataFrame({
        "rain_3h_mm":   [0, 0, 0.2, 2, 8, 15, 30, 15],
        "rain_24h_mm":  [0, 0, 0.5, 10, 40, 64.5, 120, 64.5],
        "soil_moisture": [0.15, 0.439, 0.439, 0.35, 0.40, 0.439, 0.439, 0.20],
    })
    pc = hazard_components(probe, np.array([0.5, 0.99, 0.999, 0.95, 0.99, 1.0, 1.0, 1.0]))
    probe["hazard"] = hazard_index(pc).round(1)
    assert probe.hazard.iloc[0] == 0 and probe.hazard.iloc[1] == 0, "dry hours must give zero hazard"
    assert probe.hazard.iloc[2] < 5, "trace rain must stay negligible"
    assert probe.hazard.iloc[3] < probe.hazard.iloc[4] < probe.hazard.iloc[5] <= probe.hazard.iloc[6], "must rise with rain"
    probe.to_csv(os.path.join(a.out_dir, "hazard_response_checks.csv"), index=False)

    # sensitivity of the hazard index to its own weights / thresholds (2026 hours)
    hs = []
    base_h = H[test]
    for name, w, fl in [("intensity 0.35 / accum 0.45", {"intensity": .35, "accumulation": .45, "anomaly": .20}, WETNESS_FLOOR),
                        ("no anomaly term", {"intensity": .55, "accumulation": .45, "anomaly": 0}, WETNESS_FLOOR),
                        ("anomaly 0.35", {"intensity": .38, "accumulation": .27, "anomaly": .35}, WETNESS_FLOOR),
                        ("wetness floor 0.4", RAIN_WEIGHTS, 0.4), ("wetness floor 0.8", RAIN_WEIGHTS, 0.8),
                        ("no wetness modifier", RAIN_WEIGHTS, 1.0)]:
        h2 = hazard_index(comp, w, fl)[test]
        hs.append(dict(scenario=name, spearman_vs_base=round(spearmanr(base_h, h2).correlation, 4),
                       share_hours_moderate_plus=round(float((h2 >= 25).mean()), 4),
                       base_share_moderate_plus=round(float((base_h >= 25).mean()), 4)))
    for name, key, lo, hi in [("intensity hi 10 mm", "intensity", 0.5, 10.0), ("intensity hi 25 mm", "intensity", 0.5, 25.0),
                              ("accum hi 40 mm", "accumulation", 2.5, 40.0), ("accum hi 115.5 mm (IMD v.heavy)", "accumulation", 2.5, 115.5)]:
        c2 = comp.copy()
        c2[f"c_{key}"] = ramp(f[HAZARD[key]["feature"]], lo, hi)
        h2 = hazard_index(c2)[test]
        hs.append(dict(scenario=name, spearman_vs_base=round(spearmanr(base_h, h2).correlation, 4),
                       share_hours_moderate_plus=round(float((h2 >= 25).mean()), 4),
                       base_share_moderate_plus=round(float((base_h >= 25).mean()), 4)))
    pd.DataFrame(hs).to_csv(os.path.join(a.out_dir, "hazard_weight_sensitivity.csv"), index=False)

    # ------------------------------------------------------------ documented-event comparison
    season = f[f.timestamp_utc.dt.month.between(6, 9)]
    dly = daily_table(season, ["anomaly_pct_vs_2023_25", "hazard_index", "rain_24h_mm", "rain_3h_mm", "soil_moisture"])
    dly["year"] = dly.index.str[:4].astype(int)
    for col in ["anomaly_pct_vs_2023_25", "hazard_index"]:
        dly[f"{col}_day_rank_pct_in_year"] = dly.groupby("year")[col].rank(pct=True).round(3)
    dly["documented_flood_date"] = dly.index.isin(ev.event_date)
    dly["max_band"] = band(dly.hazard_index.fillna(0))
    cmp_ = ev.merge(dly.reset_index().rename(columns={"date_ist": "event_date"}), on="event_date", how="left")
    cmp_["evaluation_split"] = np.where(cmp_.event_date.str[:4] == str(TEST_YEAR), "out-of-sample 2026", "in-sample 2023-25")
    cmp_.round(3).to_csv(os.path.join(a.out_dir, "flood_event_hazard_comparison.csv"), index=False)
    dly.round(3).to_csv(os.path.join(a.out_dir, "daily_hazard_citywide.csv"))
    top26 = dly[dly.year == TEST_YEAR].sort_values("hazard_index", ascending=False).head(20)
    top26.round(3).to_csv(os.path.join(a.out_dir, "top_hazard_days_2026.csv"))

    # ------------------------------------------------------------ save
    keep = ["weather_grid_id", "prediction_time_utc", "prediction_time_ist", "timestamp_utc", "split",
            "rainfall_mm", "rain_3h_mm", "rain_6h_mm", "rain_24h_mm", "rain_48h_mm", "rain_7d_mm", "rain_max_1h_24h_mm",
            "soil_moisture", "anomaly_score_raw", "anomaly_pct_vs_2023_25", "if_flag_auto",
            "pct_rainfall_mm", "pct_rain_3h_mm", "pct_rain_24h_mm", "pct_rain_7d_mm", "pct_soil_moisture",
            "c_intensity", "c_accumulation", "c_wetness", "c_anomaly_wet", "hazard_index", "hazard_band", "hazard_data_flag",
            "obs_missing", "qc_flag"]
    f[keep].to_csv(os.path.join(a.out_dir, "hazard_scores_grid.csv"), index=False)
    joblib.dump(model, os.path.join(a.out_dir, "models", "isolation_forest.joblib"))
    cfg = dict(if_features=IF_FEATURES, log1p_features=LOG_FEATURES, if_params=IF_BASE,
               train_years=TRAIN_YEARS, test_year=TEST_YEAR, n_train=int(train.sum()),
               anomaly_score_reference_quantiles=np.quantile(raw[train], np.linspace(0, 1, 1001)).round(6).tolist(),
               feature_reference_quantiles=pct_cols, hazard=HAZARD, rain_weights=RAIN_WEIGHTS,
               wetness_floor=WETNESS_FLOOR, bands=BANDS,
               note="anomaly percentiles and hazard index are NOT probabilities of waterlogging")
    json.dump(cfg, open(os.path.join(a.out_dir, "models", "hazard_model_config.json"), "w"), indent=1, default=str)

    summ = dict(
        n_grid_hours=len(f), n_train=int(train.sum()), n_test=int(test.sum()),
        dry_share_of_top1pct_anomalies_2026=round(dry_share, 3),
        hazard_band_share_2026=pd.Series(band(base_h.fillna(0))).value_counts(normalize=True).round(4).to_dict(),
        hazard_band_share_train=pd.Series(band(H[train].fillna(0))).value_counts(normalize=True).round(4).to_dict(),
        dry_hours_hazard_max=float(H[(f.rain_24h_mm < 1) & complete].max()),
        if_sensitivity_min_spearman=float(sens.spearman_vs_base_2026.min()),
        if_sensitivity_min_jaccard=float(sens.top1pct_jaccard.min()))
    json.dump(summ, open(os.path.join(a.out_dir, "hazard_run_summary.json"), "w"), indent=1, default=str)
    print(json.dumps(summ, indent=1, default=str))
    print(probe.to_string())
    print(sens.describe().round(3).to_string())
    print(cmp_[["rain_event_id", "evaluation_split", "city_rainfall_reported", "rain_24h_mm", "rain_3h_mm",
                "anomaly_pct_vs_2023_25", "anomaly_pct_vs_2023_25_day_rank_pct_in_year", "hazard_index",
                "hazard_index_day_rank_pct_in_year", "max_band"]].round(3).to_string(index=False))
    print(top26[["rain_24h_mm", "rain_3h_mm", "hazard_index", "max_band", "documented_flood_date"]].round(2).to_string())


if __name__ == "__main__":
    main()
