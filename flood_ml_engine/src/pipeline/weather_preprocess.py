#!/usr/bin/env python3
"""
weather_preprocess.py: Phase 4 preprocessing of ERA5-Land exports from gee_weather_extract.js

Input  (folder downloaded from Google Drive):
    era5land_hourly_*.csv         weather_grid_id, timestamp_utc, time_ms, rainfall_mm, soil_moisture
    hotspot_grid_mapping*.csv     hotspot_id, weather_grid_id, hotspot_lat, hotspot_lon, grid_lat, grid_lon
    era5land_daily_check_*.csv    (optional) weather_grid_id, date_utc, daily_rainfall_mm
Static features:
    hotspots_enriched_final.csv

Output (--out-dir, default data/weather/era5):
    weather_grid_hourly_clean.csv        validated hourly series per grid cell, incl. inserted missing hours (NaN)
    weather_features_grid.csv            leakage-safe rolling features per grid cell and prediction time
    weather_features_hotspot.csv.gz      the same features expanded to every eligible hotspot + all static features
    weather_qc_report.md                 validation report
    weather_qc_issues.csv                every flagged observation

Timing convention (leakage control)
-----------------------------------
ERA5-Land precipitation is an accumulation over one hour. To avoid any dependence on how
Earth Engine labels that hour, each hourly value stamped T is treated as covering
[T, T+1h) and becomes AVAILABLE only at T+1h. A feature row for prediction time t uses only
observations with available_at <= t. If the true convention is "hour ending at T" this
costs one hour of lag but can never leak future rain. Soil moisture is instantaneous at T
and is used on the same row (state at t - 1h). The daily cross-check reports which
convention the data actually follows.

Missing data
------------
Missing hours are inserted as NaN and flagged. They are never filled. A rolling feature is
NaN unless EVERY hour in its window is present (strict), and a *_valid_hours column says
how many hours were available. Use --min-coverage < 1 to relax this explicitly.

No waterlogging target labels are created by this script.
"""
import argparse, glob, os, sys
import numpy as np
import pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


WINDOWS = {"rain_3h_mm": 3, "rain_6h_mm": 6, "rain_24h_mm": 24, "rain_48h_mm": 48, "rain_7d_mm": 168}
SEASON = ("06-01", "10-01")         # UTC, end exclusive
LOOKBACK_DAYS = 7
TINY_NEG_MM = -0.01                  # numerical noise from de-accumulation
EXTREME_MM_H = 100.0                 # flag (not remove) hourly totals above this
SM_RANGE = (0.0, 0.8)                # m3/m3, physically possible range for ERA5-Land layer 1
STUCK_HOURS = 12                     # identical non-zero rainfall repeated this long = suspicious
DAILY_TOL = (0.5, 0.05)              # abs mm, relative


def log(msg, rep):
    print(msg); rep.append(msg)


# ---------------------------------------------------------------- loading
def load_hourly(folder, rep, issues):
    files = sorted(glob.glob(os.path.join(folder, "era5land_hourly_*.csv")))
    if not files:
        sys.exit(f"No era5land_hourly_*.csv files in {folder}")
    parts = []
    for f in files:
        x = pd.read_csv(f)
        need = {"weather_grid_id", "timestamp_utc", "rainfall_mm", "soil_moisture"}
        if not need <= set(x.columns):
            sys.exit(f"{f}: missing columns {need - set(x.columns)}")
        x["source_file"] = os.path.basename(f)
        parts.append(x)
    w = pd.concat(parts, ignore_index=True)
    log(f"- Loaded {len(files)} hourly files, {len(w):,} rows, "
        f"{w.weather_grid_id.nunique()} grid cells", rep)

    # timestamps
    ts = pd.to_datetime(w.timestamp_utc, format="%Y-%m-%dT%H:%M:%SZ", utc=True, errors="coerce")
    bad = ts.isna()
    if bad.any():
        for _, r in w[bad].iterrows():
            issues.append((r.weather_grid_id, r.timestamp_utc, "unparseable_timestamp", ""))
    if "time_ms" in w:
        tm = pd.to_datetime(w.time_ms, unit="ms", utc=True)
        mism = ~bad & (tm != ts)
        log(f"- timestamp_utc vs time_ms mismatches: {int(mism.sum())}", rep)
        for _, r in w[mism].iterrows():
            issues.append((r.weather_grid_id, r.timestamp_utc, "timestamp_mismatch_time_ms", r.time_ms))
    offhour = ~bad & ((ts.dt.minute != 0) | (ts.dt.second != 0))
    log(f"- Unparseable timestamps: {int(bad.sum())}; not on the hour: {int(offhour.sum())}", rep)
    w["timestamp_utc"] = ts
    w = w[~bad & ~offhour].copy()

    # duplicates
    key = ["weather_grid_id", "timestamp_utc"]
    dup = w.duplicated(key, keep=False)
    if dup.any():
        g = w[dup].groupby(key)
        conflict = g[["rainfall_mm", "soil_moisture"]].nunique(dropna=False).max(axis=1) > 1
        for k in conflict[conflict].index:
            issues.append((k[0], k[1], "conflicting_duplicate_dropped", ""))
        conflicting_keys = set(conflict[conflict].index)
        w = w[~w.set_index(key).index.isin(conflicting_keys)]
        log(f"- Duplicate (grid, hour) rows: {int(dup.sum())}; conflicting keys removed: {len(conflicting_keys)}", rep)
    w = w.drop_duplicates(key).sort_values(key).reset_index(drop=True)
    return w


ERA5_X0, ERA5_Y0, ERA5_RES = -180.05, 90.05, 0.1   # ERA5-Land native grid (cell edges)


def decode_grid_id(gid):
    """'G_615.50_2570.50' (grid indices y_x of the cell centre) -> (lat, lon) of the centre."""
    y, x = map(float, gid[2:].split("_"))
    if abs(y) > 90 or abs(x) > 180:                  # index-style id
        return round(ERA5_Y0 - ERA5_RES * y, 4), round(ERA5_X0 + ERA5_RES * x, 4)
    return y, x                                       # already degrees


def load_mapping(folder, static, rep, path=None):
    files = [path] if path else sorted(glob.glob(os.path.join(folder, "hotspot_grid_mapping*.csv")))
    if not files or not os.path.exists(files[0]):
        sys.exit("hotspot_grid_mapping*.csv not found: export it from gee_weather_extract.js or pass --mapping")
    m = pd.read_csv(files[0])
    if m.grid_lat.abs().max() > 90 or m.grid_lon.abs().max() > 180:
        dec = m.weather_grid_id.map(decode_grid_id)
        m["grid_lat"], m["grid_lon"] = dec.str[0], dec.str[1]
        log("- Mapping grid_lat/grid_lon were grid indices; decoded to degrees from the ERA5-Land grid", rep)
    log(f"- Mapping file: {os.path.basename(files[0])}", rep)
    eligible = set(static.loc[static.geo_extraction_eligible.astype(str).str.lower() == "true", "hotspot_id"])
    log(f"- Mapping: {len(m)} hotspots -> {m.weather_grid_id.nunique()} cells; "
        f"duplicate hotspot_id: {int(m.hotspot_id.duplicated().sum())}; "
        f"eligible not mapped: {sorted(eligible - set(m.hotspot_id))}; "
        f"mapped but not eligible: {sorted(set(m.hotspot_id) - eligible)}", rep)
    # distance from hotspot to cell edge (boundary sensitivity, 0.1 deg grid)
    dlat = 0.05 - (m.hotspot_lat - m.grid_lat).abs()
    dlon = 0.05 - (m.hotspot_lon - m.grid_lon).abs()
    m["dist_to_cell_edge_km"] = np.minimum(dlat * 111.32, dlon * 111.32 * np.cos(np.radians(m.hotspot_lat))).round(2)
    m["near_cell_edge"] = m.dist_to_cell_edge_km < 0.5
    log(f"- Hotspots within 500 m of a cell edge: {int(m.near_cell_edge.sum())}", rep)
    return m


# ---------------------------------------------------------------- validation
def expected_index(years):
    idx = []
    for y in years:
        s = pd.Timestamp(f"{y}-{SEASON[0]}", tz="UTC") - pd.Timedelta(days=LOOKBACK_DAYS)
        e = pd.Timestamp(f"{y}-{SEASON[1]}", tz="UTC")
        idx.append(pd.date_range(s, e, freq="h", inclusive="left"))
    return idx[0].append(idx[1:]) if len(idx) > 1 else idx[0]


def validate(w, years, rep, issues):
    exp = expected_index(years)
    out = []
    for gid, g in w.groupby("weather_grid_id"):
        g = g.set_index("timestamp_utc")
        outside = g.index.difference(exp)
        for t in outside:
            issues.append((gid, t, "timestamp_outside_expected_window", ""))
        g = g.reindex(exp)
        g["weather_grid_id"] = gid
        g["obs_missing"] = g.rainfall_mm.isna() & g.soil_moisture.isna()
        out.append(g.rename_axis("timestamp_utc").reset_index())
    h = pd.concat(out, ignore_index=True)
    h["qc_flag"] = ""

    def flag(mask, name, col=None):
        h.loc[mask, "qc_flag"] = np.where(h.loc[mask, "qc_flag"] == "", name, h.loc[mask, "qc_flag"] + ";" + name)
        for _, r in h[mask].iterrows():
            issues.append((r.weather_grid_id, r.timestamp_utc, name, "" if col is None else r[col]))

    flag(h.obs_missing, "missing_hour")
    flag(~h.obs_missing & h.rainfall_mm.isna(), "missing_rainfall")
    flag(~h.obs_missing & h.soil_moisture.isna(), "missing_soil_moisture")
    tiny = h.rainfall_mm.between(TINY_NEG_MM, 0, inclusive="left")
    flag(tiny, "tiny_negative_rain_set_0", "rainfall_mm")
    h.loc[tiny, "rainfall_mm"] = 0.0           # documented numerical correction, not imputation
    neg = h.rainfall_mm < TINY_NEG_MM
    flag(neg, "negative_rain_set_nan", "rainfall_mm")
    h.loc[neg, "rainfall_mm"] = np.nan
    flag(h.rainfall_mm > EXTREME_MM_H, "extreme_hourly_rain_kept", "rainfall_mm")
    smbad = (h.soil_moisture < SM_RANGE[0]) | (h.soil_moisture > SM_RANGE[1])
    flag(smbad, "soil_moisture_out_of_range_set_nan", "soil_moisture")
    h.loc[smbad, "soil_moisture"] = np.nan

    # stuck sensor-like runs (identical non-zero rainfall for many hours)
    for gid, g in h.groupby("weather_grid_id"):
        r = g.rainfall_mm
        run = (r != r.shift()).cumsum()
        lens = r.groupby(run).transform("size")
        stuck = (r > 0) & (lens >= STUCK_HOURS)
        flag(h.index.isin(g.index[stuck]), "repeated_identical_rain")

    # statistical outliers per grid (robust z on wet hours); flagged only
    wet = h[h.rainfall_mm > 0.1]
    if len(wet):
        med = wet.groupby("weather_grid_id").rainfall_mm.transform("median")
        mad = wet.groupby("weather_grid_id").rainfall_mm.transform(lambda s: (s - s.median()).abs().median())
        z = 0.6745 * (wet.rainfall_mm - med) / mad.replace(0, np.nan)
        flag(h.index.isin(wet.index[z > 15]), "rain_robust_z_gt_15")

    # summary
    log("\n### Completeness per grid cell and season (hours present / expected)", rep)
    h["year"] = h.timestamp_utc.dt.year
    comp = h.groupby(["weather_grid_id", "year"]).agg(expected=("obs_missing", "size"),
                                                      missing=("obs_missing", "sum"))
    comp["present_pct"] = (100 * (1 - comp.missing / comp.expected)).round(2)
    log(comp.to_string(), rep)
    last = h[~h.obs_missing].timestamp_utc.max()
    log(f"\n- Last hour present in the export: {last}", rep)
    counts = pd.Series([i[2] for i in issues]).value_counts() if issues else pd.Series(dtype=int)
    log("- QC flag counts:\n" + (counts.to_string() if len(counts) else "  none"), rep)
    return h.drop(columns="year")


def daily_check(folder, h, rep, issues):
    files = sorted(glob.glob(os.path.join(folder, "era5land_daily_check_*.csv")))
    if not files:
        log("- Daily cross-check: no era5land_daily_check_*.csv found (skipped)", rep); return
    d = pd.concat([pd.read_csv(f) for f in files])
    d["date_utc"] = pd.to_datetime(d.date_utc).dt.date
    log(f"- Daily check files: {len(files)}, {len(d):,} rows, non-null daily totals: {int(d.daily_rainfall_mm.notna().sum()):,}", rep)
    if d.daily_rainfall_mm.notna().sum() == 0 or h.rainfall_mm.notna().sum() == 0:
        log("- Daily cross-check: not possible (no non-null values to compare)", rep); return
    res = {}
    for label, shift in [("value stamped T covers [T, T+1h)", 0), ("value stamped T covers [T-1h, T)", -1)]:
        t = h.timestamp_utc + pd.Timedelta(hours=shift)
        s = h.assign(date_utc=t.dt.date).groupby(["weather_grid_id", "date_utc"]) \
             .rainfall_mm.agg(["sum", "count"]).reset_index()
        s = s[s["count"] == 24]
        j = s.merge(d, on=["weather_grid_id", "date_utc"])
        diff = (j["sum"] - j.daily_rainfall_mm).abs()
        res[label] = (diff.mean(), (diff <= np.maximum(DAILY_TOL[0], DAILY_TOL[1] * j.daily_rainfall_mm)).mean(), j, diff)
    best = min(res, key=lambda k: res[k][0])
    log("\n### Daily cross-check vs ECMWF/ERA5_LAND/DAILY_AGGR", rep)
    for k, (mae, ok, j, _) in res.items():
        log(f"- {k}: mean abs diff {mae:.3f} mm/day, days within tolerance {100*ok:.1f}% (n={len(j)})", rep)
    log(f"- Best-matching convention: {best}. The feature builder always uses the leakage-safe "
        f"assumption (available at T+1h) regardless.", rep)
    _, _, j, diff = res[best]
    bad = diff > np.maximum(DAILY_TOL[0], DAILY_TOL[1] * j.daily_rainfall_mm)
    for _, r in j[bad].iterrows():
        issues.append((r.weather_grid_id, r.date_utc, "daily_total_mismatch",
                       f"hourly_sum={r['sum']:.2f} daily={r.daily_rainfall_mm:.2f}"))


# ---------------------------------------------------------------- features
def build_features(h, min_cov=1.0):
    """h: hourly series for ONE grid cell, contiguous within each season, sorted.
    Returns rows indexed by prediction_time_utc = timestamp_utc + 1h (availability time)."""
    out = []
    for _, g in h.groupby(h.timestamp_utc.dt.year):
        g = g.sort_values("timestamp_utc").reset_index(drop=True)
        f = pd.DataFrame({
            "weather_grid_id": g.weather_grid_id,
            "prediction_time_utc": g.timestamp_utc + pd.Timedelta(hours=1),
            "timestamp_utc": g.timestamp_utc,             # start of most recent completed hour
            "rainfall_mm": g.rainfall_mm,                 # rain in that hour
            "soil_moisture": g.soil_moisture,             # state at timestamp_utc (= t - 1h)
            "obs_missing": g.obs_missing,
            "qc_flag": g.qc_flag,
        })
        r = g.rainfall_mm
        for col, n in WINDOWS.items():
            need = int(np.ceil(min_cov * n))
            f[col] = r.rolling(n, min_periods=need).sum()
            f[col.replace("_mm", "_valid_hours")] = r.notna().rolling(n, min_periods=1).sum().astype(int)
        f["rain_max_1h_24h_mm"] = r.rolling(24, min_periods=int(np.ceil(min_cov * 24))).max()
        # rows inside the season only (lookback is warm-up)
        y = g.timestamp_utc.dt.year.iloc[0]
        s = pd.Timestamp(f"{y}-{SEASON[0]}", tz="UTC")
        f = f[f.timestamp_utc >= s]
        out.append(f)
    return pd.concat(out, ignore_index=True)


def leakage_test(h, feats, n=200, seed=0):
    """Recompute features with all data available after each test time removed;
    the row at that time must be identical."""
    rng = np.random.default_rng(seed)
    cols = list(WINDOWS) + ["rain_max_1h_24h_mm", "rainfall_mm", "soil_moisture"]
    picks = feats.sample(min(n, len(feats)), random_state=seed)
    for _, row in picks.iterrows():
        gid, t = row.weather_grid_id, row.prediction_time_utc
        hh = h[(h.weather_grid_id == gid) & (h.timestamp_utc + pd.Timedelta(hours=1) <= t)]
        ff = build_features(hh)
        ff = ff[ff.prediction_time_utc == t]
        assert len(ff) == 1, f"leakage test: row missing for {gid} {t}"
        a, b = ff[cols].iloc[0].to_numpy(float), row[cols].to_numpy(float)
        assert np.allclose(a, b, equal_nan=True), f"LEAKAGE: features at {gid} {t} change when future data is removed"
    return len(picks)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weather-dir", required=True)
    ap.add_argument("--static", required=True)
    ap.add_argument("--out-dir", default=str(ROOT / "data/weather/era5"))
    ap.add_argument("--years", default="2023,2024,2025,2026")
    ap.add_argument("--min-coverage", type=float, default=1.0)
    ap.add_argument("--leakage-samples", type=int, default=200)
    ap.add_argument("--mapping", help="path to hotspot_grid_mapping.csv (default: look in --weather-dir)")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    years = [int(x) for x in a.years.split(",")]
    rep, issues = ["# Weather QC report (ERA5-Land hourly)\n"], []

    static = pd.read_csv(a.static, low_memory=False)
    log(f"- Static file: {len(static)} hotspots, {static.shape[1]} columns", rep)
    mapping = load_mapping(a.weather_dir, static, rep, a.mapping)
    w = load_hourly(a.weather_dir, rep, issues)
    unknown = set(w.weather_grid_id) - set(mapping.weather_grid_id)
    if unknown:
        log(f"- WARNING: grid ids in weather but not in mapping: {sorted(unknown)}", rep)
    log("\n### Grid cells", rep)
    for gid in sorted(w.weather_grid_id.unique()):
        lat, lon = decode_grid_id(gid)
        log(f"- {gid}: centre {lat} N, {lon} E; hotspots mapped: {int((mapping.weather_grid_id == gid).sum())}; "
            f"rows: {int((w.weather_grid_id == gid).sum()):,}", rep)
    n_rain, n_sm = int(w.rainfall_mm.notna().sum()), int(w.soil_moisture.notna().sum())
    log(f"\n- Non-null rainfall values: {n_rain:,} of {len(w):,}; non-null soil moisture: {n_sm:,} of {len(w):,}", rep)
    h = validate(w, years, rep, issues)
    daily_check(a.weather_dir, h, rep, issues)
    if n_rain == 0:
        log("\n## STOPPED: the export contains no rainfall observations (all values null).", rep)
        log("No features were computed and no processed dataset was written: an all-missing feature "
            "table would be misleading. Re-export with the corrected gee_weather_extract.js (v2).", rep)
        pd.DataFrame(issues, columns=["weather_grid_id", "time", "issue", "value"]) \
            .to_csv(os.path.join(a.out_dir, "weather_qc_issues.csv"), index=False)
        open(os.path.join(a.out_dir, "weather_qc_report.md"), "w").write("\n".join(rep) + "\n")
        sys.exit(2)
    h.to_csv(os.path.join(a.out_dir, "weather_grid_hourly_clean.csv"), index=False)

    feats = pd.concat([build_features(g, a.min_coverage) for _, g in h.groupby("weather_grid_id")],
                      ignore_index=True)
    feats["prediction_time_ist"] = feats.prediction_time_utc.dt.tz_convert("Asia/Kolkata")
    n = leakage_test(h, feats, a.leakage_samples)
    log(f"\n- Leakage test passed on {n} random (grid, time) rows: features unchanged when all "
        f"later observations are removed.", rep)
    feats.to_csv(os.path.join(a.out_dir, "weather_features_grid.csv"), index=False)

    log("\n### Feature completeness (season rows)", rep)
    fcols = list(WINDOWS) + ["rain_max_1h_24h_mm", "soil_moisture"]
    log(feats[fcols].isna().sum().rename("missing_rows").to_frame()
        .assign(of=len(feats)).to_string(), rep)
    log("\n### Grid-level feature summary", rep)
    log(feats[["rainfall_mm"] + fcols].describe().T.round(3).to_string(), rep)

    # expand to hotspots + preserve ALL static columns
    hot = mapping[["hotspot_id", "weather_grid_id", "dist_to_cell_edge_km", "near_cell_edge"]] \
        .merge(feats, on="weather_grid_id", how="left") \
        .merge(static, on="hotspot_id", how="left", validate="many_to_one")
    lead = ["hotspot_id", "weather_grid_id", "prediction_time_utc", "prediction_time_ist",
            "timestamp_utc", "rainfall_mm", "soil_moisture"]
    hot = hot[lead + [c for c in hot.columns if c not in lead]]
    out = os.path.join(a.out_dir, "weather_features_hotspot.csv.gz")
    hot.to_csv(out, index=False, compression="gzip")
    log(f"\n- Wrote {out}: {len(hot):,} rows = {hot.hotspot_id.nunique()} hotspots x "
        f"{feats.prediction_time_utc.nunique():,} hourly prediction times; {hot.shape[1]} columns "
        f"({static.shape[1] - 1} static columns preserved)", rep)
    log("- No waterlogging target label was created. Join real incident records "
        "(hotspot_id, event time) to prediction_time_utc yourself.", rep)

    pd.DataFrame(issues, columns=["weather_grid_id", "time", "issue", "value"]) \
        .to_csv(os.path.join(a.out_dir, "weather_qc_issues.csv"), index=False)
    open(os.path.join(a.out_dir, "weather_qc_report.md"), "w").write("\n".join(rep) + "\n")


if __name__ == "__main__":
    main()
