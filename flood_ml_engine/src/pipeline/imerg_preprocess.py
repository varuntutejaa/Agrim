#!/usr/bin/env python3
"""
imerg_preprocess.py: validate the full IMERG V07 export, build leakage-safe rolling rainfall features,
and merge them with ERA5-Land soil moisture by timestamp and hotspot mappings.

Inputs
  --imerg-dir     folder with imerg_halfhourly_YYYY_{00_lookback,06,07,08,09}.csv (gee_imerg_full_extract.js)
  --imerg-map     imerg_hotspot_cell_mapping.csv        (validated, 131 hotspots -> 5 IMERG cells)
  --era5-map      data/mappings/era5_hotspot_grid_mapping.csv       (131 hotspots -> 5 ERA5-Land cells)
  --era5-hourly   data/weather/era5/weather_grid_hourly_clean.csv.gz (soil moisture source)
Outputs (--out-dir imerg_features)
  imerg_halfhourly_clean.csv    validated half-hours incl. inserted missing slots (NaN, flagged)
  imerg_hourly_cell.csv         hourly IMERG per cell
  imerg_features_unit.csv       one row per weather UNIT x prediction hour (season rows only)
  weather_unit_mapping.csv      hotspot -> unit (unit = IMERG rainfall cell x ERA5 soil-moisture cell)
  imerg_preprocess_report.md

Time conventions (verified on the event export: time_end - time_start = 30 min, starts at :00/:30)
  * a half-hour stamped T covers [T, T+30 min) and is AVAILABLE at T+30 min
  * hourly rain for [H, H+1) = half-hours H:00 + H:30, available at H+1 -> prediction_time_utc = H+1
  * rolling windows end at the prediction time and look back only; soil moisture = ERA5 state at H (t - 1 h)
Missing data: never filled. A missing half-hour makes that hour NaN; a rolling feature is NaN unless every
hour in its window is present (strict). Provisional IMERG is flagged on every row whose 168-h window uses it.
"""
import argparse, glob, os, sys
import numpy as np
import pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


WIN = {"rain_3h_mm": 3, "rain_6h_mm": 6, "rain_24h_mm": 24, "rain_48h_mm": 48, "rain_7d_mm": 168}
EXPECTED_ROWS = {"00_lookback": 1680, "06": 7200, "07": 7440, "08": 7440, "09": 7200}
SEASON = ("06-01", "10-01"); LOOKBACK_DAYS = 7
RATE_MAX = 250.0


def log(m, rep): print(m); rep.append(m)


def expected_halfhours(years):
    out = []
    for y in years:
        s = pd.Timestamp(f"{y}-{SEASON[0]}", tz="UTC") - pd.Timedelta(days=LOOKBACK_DAYS)
        out.append(pd.date_range(s, pd.Timestamp(f"{y}-{SEASON[1]}", tz="UTC"), freq="30min", inclusive="left"))
    return out[0].append(out[1:])


def load(imerg_dir, rep):
    files = sorted(glob.glob(os.path.join(imerg_dir, "imerg_halfhourly_*.csv")))
    if not files: sys.exit(f"no imerg_halfhourly_*.csv in {imerg_dir}")
    parts = []
    for f in files:
        d = pd.read_csv(f); key = os.path.basename(f).replace("imerg_halfhourly_", "").replace(".csv", "")
        k = key.split("_", 1)[1] if "_" in key else key
        exp = EXPECTED_ROWS.get(k)
        nn = int(d.precip_rate_mm_h.notna().sum())
        log(f"- {os.path.basename(f):42s} rows {len(d):5d}/{exp}  cells {d.imerg_cell_id.nunique()}  non-null {nn:5d}  "
            f"status {d.image_status.value_counts().to_dict()}{'' if len(d) == exp else '  <-- ROW COUNT DIFFERS'}", rep)
        parts.append(d.assign(source_file=os.path.basename(f)))
    d = pd.concat(parts, ignore_index=True)
    log(f"- total rows {len(d):,} (expected {sum(EXPECTED_ROWS.values()) * 4:,} for 4 full years)", rep)
    if d.precip_rate_mm_h.notna().sum() == 0:
        log("STOPPED: all precipitation values empty (check reducer output names).", rep); return None
    d["start"] = pd.to_datetime(d.start_utc, utc=True); d["end"] = pd.to_datetime(d.end_utc, utc=True)
    bad_len = ((d.end - d.start) != pd.Timedelta(minutes=30)).sum()
    bad_min = (~d.start.dt.minute.isin([0, 30]) | (d.start.dt.second != 0)).sum()
    tm = (pd.to_datetime(d.time_ms, unit="ms", utc=True) != d.start).sum()
    log(f"- interval != 30 min: {bad_len}; start not on :00/:30: {bad_min}; time_ms mismatches: {tm}", rep)
    dup = d.duplicated(["imerg_cell_id", "start"], keep=False)
    if dup.any():
        conf = d[dup].groupby(["imerg_cell_id", "start"]).precip_rate_mm_h.nunique(dropna=False) > 1
        log(f"- duplicate cell/half-hour rows: {int(dup.sum())}; conflicting: {int(conf.sum())} (conflicts dropped)", rep)
        d = d[~d.set_index(["imerg_cell_id", "start"]).index.isin(conf[conf].index)]
    d = d.drop_duplicates(["imerg_cell_id", "start"])
    diff = (d.precip_mm_30min - 0.5 * d.precip_rate_mm_h).abs().max()
    log(f"- mm_30min == 0.5 x rate: max abs diff {diff:.2e}", rep)
    return d


def clean_halfhours(d, years, rep):
    exp = expected_halfhours(years); out = []
    for cid, g in d.groupby("imerg_cell_id"):
        g = g.set_index("start").reindex(exp)
        g["imerg_cell_id"] = cid
        g["missing"] = g.precip_rate_mm_h.isna()
        out.append(g.rename_axis("start").reset_index())
    h = pd.concat(out, ignore_index=True)
    neg = h.precip_rate_mm_h < 0; big = h.precip_rate_mm_h > RATE_MAX
    h.loc[neg | big, ["precip_rate_mm_h", "precip_mm_30min"]] = np.nan   # implausible -> missing, flagged
    h["qc"] = np.select([neg, big, h.missing], ["negative_set_nan", "implausible_rate_set_nan", "missing_halfhour"], "")
    h["provisional"] = h.image_status.eq("provisional")
    log(f"- half-hours expected {len(h):,}; missing {int(h.missing.sum()):,}; negative {int(neg.sum())}; > {RATE_MAX} mm/h {int(big.sum())}; "
        f"provisional {int(h.provisional.sum()):,}", rep)
    return h


def hourly(h):
    h = h.assign(hour=h.start.dt.floor("h"))
    g = h.groupby(["imerg_cell_id", "hour"])
    hr = g.agg(rain_1h_mm=("precip_mm_30min", lambda s: s.sum() if s.notna().all() and len(s) == 2 else np.nan),
               max_30min_rate_mm_h=("precip_rate_mm_h", lambda s: s.max() if s.notna().all() and len(s) == 2 else np.nan),
               provisional=("provisional", "any"), n_missing=("missing", "sum")).reset_index()
    return hr


def features(hr):
    out = []
    for (cid, yr), g in hr.groupby(["imerg_cell_id", hr.hour.dt.year]):
        g = g.sort_values("hour").reset_index(drop=True)
        r = g.rain_1h_mm
        f = pd.DataFrame({"imerg_cell_id": cid, "timestamp_utc": g.hour, "prediction_time_utc": g.hour + pd.Timedelta(hours=1),
                          "rain_1h_mm": r, "max_30min_rate_mm_h": g.max_30min_rate_mm_h})
        for col, n in WIN.items():
            f[col] = r.rolling(n, min_periods=n).sum()
        f["rain_max_1h_24h_mm"] = r.rolling(24, min_periods=24).max()
        f["peak_30min_rate_3h_mm_h"] = g.max_30min_rate_mm_h.rolling(3, min_periods=3).max()
        f["missing_hours_168h"] = r.isna().astype(int).rolling(168, min_periods=1).sum().astype(int)
        f["provisional_in_168h"] = g.provisional.astype(int).rolling(168, min_periods=1).max().astype(bool)
        f = f[f.timestamp_utc >= pd.Timestamp(f"{yr}-{SEASON[0]}", tz="UTC")]
        out.append(f)
    return pd.concat(out, ignore_index=True)


def leakage_test(hr, feats, n=150, seed=1):
    pick = feats.dropna(subset=["rain_7d_mm"]).sample(min(n, len(feats)), random_state=seed)
    cols = list(WIN) + ["rain_1h_mm", "rain_max_1h_24h_mm", "peak_30min_rate_3h_mm_h"]
    for _, r in pick.iterrows():
        sub = hr[(hr.imerg_cell_id == r.imerg_cell_id) & (hr.hour + pd.Timedelta(hours=1) <= r.prediction_time_utc)]
        f2 = features(sub); f2 = f2[f2.prediction_time_utc == r.prediction_time_utc]
        assert len(f2) == 1 and np.allclose(f2[cols].iloc[0].to_numpy(float), r[cols].to_numpy(float), equal_nan=True), \
            f"LEAKAGE at {r.imerg_cell_id} {r.prediction_time_utc}"
    return len(pick)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--imerg-dir", required=True)
    ap.add_argument("--imerg-map", default=str(ROOT / "data/mappings/imerg_hotspot_cell_mapping.csv"))
    ap.add_argument("--era5-map", default=str(ROOT / "data/mappings/era5_hotspot_grid_mapping.csv"))
    ap.add_argument("--era5-hourly", default=str(ROOT / "data/weather/era5/weather_grid_hourly_clean.csv.gz"))
    ap.add_argument("--years", default="2023,2024,2025,2026")
    ap.add_argument("--out-dir", default=str(ROOT / "data/weather/imerg"))
    a = ap.parse_args(); os.makedirs(a.out_dir, exist_ok=True)
    years = [int(x) for x in a.years.split(",")]
    rep = ["# IMERG preprocessing report\n"]

    d = load(a.imerg_dir, rep)
    if d is None:
        open(os.path.join(a.out_dir, "imerg_preprocess_report.md"), "w").write("\n".join(rep)); sys.exit(2)
    h = clean_halfhours(d, years, rep)
    h.drop(columns=["end"], errors="ignore").to_csv(os.path.join(a.out_dir, "imerg_halfhourly_clean.csv"), index=False)
    hr = hourly(h); hr.to_csv(os.path.join(a.out_dir, "imerg_hourly_cell.csv"), index=False)
    log(f"- hourly cell rows {len(hr):,}; hours with any missing half-hour: {int(hr.rain_1h_mm.isna().sum()):,}", rep)
    log("- completeness by cell/year (% hours complete):\n" +
        hr.assign(y=hr.hour.dt.year).groupby(["imerg_cell_id", "y"]).rain_1h_mm.apply(lambda s: round(100 * s.notna().mean(), 2)).unstack().to_string(), rep)
    log("- provisional share by year: " + hr.assign(y=hr.hour.dt.year).groupby("y").provisional.mean().round(3).to_dict().__repr__(), rep)

    feats = features(hr)
    n = leakage_test(hr, feats)
    log(f"- leakage test passed on {n} random cell-hours (features unchanged when later data are removed)", rep)

    # ---- units = IMERG rainfall cell x ERA5 soil-moisture cell, from the two hotspot mappings
    mi = pd.read_csv(a.imerg_map); me = pd.read_csv(a.era5_map)
    m = mi.merge(me[["hotspot_id", "weather_grid_id"]].rename(columns={"weather_grid_id": "era5_cell_id"}), on="hotspot_id", validate="one_to_one")
    m["weather_unit_id"] = m.imerg_cell_id + "|" + m.era5_cell_id
    log(f"- hotspots {len(m)} -> {m.imerg_cell_id.nunique()} IMERG cells x {m.era5_cell_id.nunique()} ERA5 cells = {m.weather_unit_id.nunique()} weather units", rep)
    um = m.rename(columns={"weather_unit_id": "weather_grid_id", "cell_lat": "grid_lat", "cell_lon": "grid_lon"})   # risk_engine schema
    um[["hotspot_id", "weather_grid_id", "imerg_cell_id", "era5_cell_id", "hotspot_lat", "hotspot_lon", "grid_lat", "grid_lon"]] \
        .to_csv(os.path.join(a.out_dir, "weather_unit_mapping.csv"), index=False)

    e5 = pd.read_csv(a.era5_hourly, parse_dates=["timestamp_utc"])[["weather_grid_id", "timestamp_utc", "soil_moisture"]] \
        .rename(columns={"weather_grid_id": "era5_cell_id"})
    units = m[["weather_unit_id", "imerg_cell_id", "era5_cell_id"]].drop_duplicates()
    U = units.merge(feats, on="imerg_cell_id").merge(e5, on=["era5_cell_id", "timestamp_utc"], how="left")
    U["data_flag"] = np.select(
        [U.rain_7d_mm.isna() | U.rain_1h_mm.isna(), U.soil_moisture.isna(), U.provisional_in_168h],
        ["imerg_missing", "era5_soil_moisture_missing", "imerg_provisional"], "ok")
    U = U.sort_values(["weather_unit_id", "prediction_time_utc"])
    U.to_csv(os.path.join(a.out_dir, "imerg_features_unit.csv"), index=False)
    log(f"- unit-hour rows {len(U):,} (expected {units.shape[0]} units x 2,928 h x {len(years)} years = {units.shape[0] * 2928 * len(years):,})", rep)
    log("- data_flag counts: " + U.data_flag.value_counts().to_dict().__repr__(), rep)
    log("- season rainfall per IMERG cell and year (mm, Jun-Sep):\n" +
        hr[hr.hour.dt.month.between(6, 9)].assign(y=hr.hour.dt.year).groupby(["imerg_cell_id", "y"]).rain_1h_mm.sum(min_count=1).round(0).unstack().to_string(), rep)
    open(os.path.join(a.out_dir, "imerg_preprocess_report.md"), "w").write("\n".join(rep) + "\n")


if __name__ == "__main__":
    main()
