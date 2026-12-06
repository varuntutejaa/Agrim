#!/usr/bin/env python3
"""
imerg_compare.py: Part C. Validate the IMERG V07 event export and compare it with ERA5-Land
and with reported rainfall for the 16 documented flood dates.

Inputs
  --imerg        imerg_event_halfhourly.csv      (from gee_imerg_event_extract.js)
  --imerg-map    imerg_hotspot_cell_mapping.csv  (from gee_imerg_event_extract.js)
  --era5         data/weather/era5/weather_grid_hourly_clean.csv.gz
  --era5-map     data/mappings/era5_hotspot_grid_mapping.csv
  --events       historical_flood_events.csv
Outputs (--out-dir imerg_out)
  imerg_validation_report.md, imerg_vs_era5_event_cells.csv, imerg_vs_era5_event_summary.csv,
  imerg_era5_lag_correlation.csv

Conventions checked, not assumed
  * IMERG 'precipitation' is a RATE (mm/h) for a 30-min interval: depth = rate x 0.5 h.
  * IMERG system:time_start is the START of the 30-min interval (verified from end_utc - start_utc = 30 min).
  * An hourly IMERG depth for [H:00, H+1:00) UTC = half-hours starting H:00 + H:30, which matches ERA5-Land
    values stamped H under the "[T, T+1h)" reading. Because that ERA5 convention could not be verified
    (empty DAILY_AGGR export), a lag scan (-3..+3 h) reports which alignment fits best.
This script computes comparisons only. It does not create labels, accuracy figures or probabilities.
"""
import argparse, os, re
import numpy as np
import pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


RATE_SANITY_MAX = 250.0   # mm/h; above this a 30-min rate is flagged as implausible


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--imerg", required=True); ap.add_argument("--imerg-map", required=True)
    ap.add_argument("--era5", default=str(ROOT / "data/weather/era5/weather_grid_hourly_clean.csv.gz"))
    ap.add_argument("--era5-map", default=str(ROOT / "data/mappings/era5_hotspot_grid_mapping.csv"))
    ap.add_argument("--events", default=str(ROOT / "data/events/historical_flood_events.csv"))
    ap.add_argument("--out-dir", default=str(ROOT / "results/imerg_event_check"))
    a = ap.parse_args(); os.makedirs(a.out_dir, exist_ok=True)
    rep = ["# IMERG V07 event-window validation\n"]
    say = lambda s: (print(s), rep.append(s))

    im = pd.read_csv(a.imerg)
    im["start"] = pd.to_datetime(im.start_utc, utc=True); im["end"] = pd.to_datetime(im.end_utc, utc=True)
    say(f"- Rows: {len(im):,}; events: {im.rain_event_id.nunique()}; IMERG cells: {im.imerg_cell_id.nunique()}")
    dur = (im.end - im.start).dt.total_seconds().div(60)
    say(f"- Interval length (min): {sorted(dur.unique().round(1).tolist())} (expect [30.0])")
    say(f"- Start minutes present: {sorted(im.start.dt.minute.unique().tolist())} (expect [0, 30])")
    say(f"- time_ms vs start_utc mismatches: {int((pd.to_datetime(im.time_ms, unit='ms', utc=True) != im.start).sum())}")
    dup = im.duplicated(["rain_event_id", "imerg_cell_id", "start"]).sum(); say(f"- Duplicate rows: {dup}")
    im = im.drop_duplicates(["rain_event_id", "imerg_cell_id", "start"])
    r = im.precip_rate_mm_h
    say(f"- Null rates: {int(r.isna().sum())}; negative: {int((r < 0).sum())}; > {RATE_SANITY_MAX} mm/h: {int((r > RATE_SANITY_MAX).sum())}")
    say(f"- Rate distribution (mm/h): median {r.median():.2f}, 99th pct {r.quantile(.99):.2f}, max {r.max():.2f}")
    cnt = im.groupby(["rain_event_id", "imerg_cell_id"]).size()
    short = cnt[cnt < 144]
    say(f"- Event windows with < 144 half-hours (availability gaps, e.g. Final-run latency): {len(short)} of {len(cnt)}")
    if len(short):
        say("  " + "; ".join(f"{k[0]}/{k[1]}: {v}" for k, v in short.items()))
    if "precip_mm_30min" in im:
        diff = (im.precip_mm_30min - 0.5 * im.precip_rate_mm_h).abs()
        say(f"- precip_mm_30min == 0.5 x rate: max abs diff {diff.max():.2e}")
        im["depth_mm"] = im.precip_mm_30min
    else:
        im["depth_mm"] = im.precip_rate_mm_h * 0.5
    if "image_status" in im:
        say("- Image status counts (provisional vs permanent): " + im.image_status.fillna("missing").value_counts().to_dict().__repr__())
        bad = im.groupby("rain_event_id").image_status.apply(lambda s: ",".join(sorted(s.fillna("missing").astype(str).unique())))
        say("  per event: " + "; ".join(f"{k}: {v}" for k, v in bad.items()))
    if r.notna().sum() == 0:
        say("\n## STOPPED: no non-null IMERG values (check reducer output names / band name). Nothing compared.")
        open(os.path.join(a.out_dir, "imerg_validation_report.md"), "w").write("\n".join(rep) + "\n"); raise SystemExit(2)

    # ---- cell matching via the hotspots each grid cell contains
    m = pd.read_csv(a.imerg_map).merge(pd.read_csv(a.era5_map)[["hotspot_id", "weather_grid_id"]], on="hotspot_id")
    link = m.groupby("imerg_cell_id").weather_grid_id.agg(lambda s: s.value_counts().index[0]).rename("era5_cell")
    share = m.groupby("imerg_cell_id").apply(lambda g: (g.weather_grid_id == link[g.name]).mean()).rename("share_hotspots_in_era5_cell")
    n_hs = m.groupby("imerg_cell_id").size().rename("n_hotspots")
    cells = pd.concat([link, share, n_hs], axis=1)
    say("\n### IMERG cell -> ERA5-Land cell (majority of contained hotspots)\n" + cells.round(2).to_string())

    # ---- hourly IMERG
    im["hour"] = im.start.dt.floor("h")
    hr = im.groupby(["rain_event_id", "imerg_cell_id", "hour"]).agg(imerg_mm=("depth_mm", "sum"), n_half=("depth_mm", "count")).reset_index()
    hr.loc[hr.n_half < 2, "imerg_mm"] = np.nan          # incomplete hour -> missing, never filled
    e5 = pd.read_csv(a.era5, parse_dates=["timestamp_utc"])
    hr["era5_cell"] = hr.imerg_cell_id.map(link)
    hr = hr.merge(e5[["weather_grid_id", "timestamp_utc", "rainfall_mm"]].rename(
        columns={"weather_grid_id": "era5_cell", "timestamp_utc": "hour", "rainfall_mm": "era5_mm"}), on=["era5_cell", "hour"], how="left")

    # ---- lag scan
    lags = []
    for L in range(-3, 4):
        x = hr.copy()
        x["hour_shift"] = x.hour + pd.Timedelta(hours=L)
        y = x[["rain_event_id", "imerg_cell_id", "hour_shift", "imerg_mm"]].merge(
            hr[["rain_event_id", "imerg_cell_id", "hour", "era5_mm"]], left_on=["rain_event_id", "imerg_cell_id", "hour_shift"],
            right_on=["rain_event_id", "imerg_cell_id", "hour"]).dropna()
        lags.append(dict(lag_hours_imerg_shifted=L, n=len(y), pearson=round(y.imerg_mm.corr(y.era5_mm), 3),
                         spearman=round(y.imerg_mm.corr(y.era5_mm, method="spearman"), 3)))
    lags = pd.DataFrame(lags); lags.to_csv(os.path.join(a.out_dir, "imerg_era5_lag_correlation.csv"), index=False)
    say("\n### Hourly IMERG vs ERA5 correlation by lag (positive = IMERG shifted later)\n" + lags.to_string(index=False))

    # ---- per event x cell, on the documented IST day
    hr["date_ist"] = hr.hour.dt.tz_convert("Asia/Kolkata").dt.date.astype(str)
    im["date_ist"] = im.start.dt.tz_convert("Asia/Kolkata").dt.date.astype(str)
    rows = []
    for (ev, cell), g in hr.groupby(["rain_event_id", "imerg_cell_id"]):
        d = g.event_date_ist if "event_date_ist" in g else None
        day = im.loc[(im.rain_event_id == ev) & (im.imerg_cell_id == cell), "event_date_ist"].iloc[0]
        gd = g[g.date_ist == day]; hd = im[(im.rain_event_id == ev) & (im.imerg_cell_id == cell) & (im.date_ist == day)]
        roll3 = g.set_index("hour").imerg_mm.rolling(3).sum()
        roll3e = g.set_index("hour").era5_mm.rolling(3).sum()
        pk = hd.loc[hd.precip_rate_mm_h.idxmax()] if hd.precip_rate_mm_h.notna().any() else None
        pke = gd.loc[gd.era5_mm.idxmax()] if gd.era5_mm.notna().any() else None
        rows.append(dict(rain_event_id=ev, event_date_ist=day, imerg_cell_id=cell, era5_cell=link.get(cell),
            halfhours_on_day=int(hd.precip_rate_mm_h.notna().sum()),
            imerg_day_mm=round(hd.depth_mm.sum(min_count=1), 2), era5_day_mm=round(gd.era5_mm.sum(min_count=1), 2),
            imerg_max_30min_rate_mm_h=round(hd.precip_rate_mm_h.max(), 2),
            imerg_max_1h_mm=round(gd.imerg_mm.max(), 2), era5_max_1h_mm=round(gd.era5_mm.max(), 2),
            imerg_max_3h_mm=round(roll3[roll3.index.tz_convert("Asia/Kolkata").date.astype(str) == day].max(), 2),
            era5_max_3h_mm=round(roll3e[roll3e.index.tz_convert("Asia/Kolkata").date.astype(str) == day].max(), 2),
            imerg_peak_start_ist=pk.start.tz_convert("Asia/Kolkata").strftime("%H:%M") if pk is not None else "",
            era5_peak_hour_ist=pke.hour.tz_convert("Asia/Kolkata").strftime("%H:%M") if pke is not None else ""))
    cellt = pd.DataFrame(rows)
    cellt.to_csv(os.path.join(a.out_dir, "imerg_vs_era5_event_cells.csv"), index=False)

    ev = pd.read_csv(a.events)
    ev = ev[ev.location_match_confidence == "city_level"].drop_duplicates("rain_event_id")[["rain_event_id", "city_rainfall_reported", "event_time_if_available"]]
    summ = cellt.groupby(["rain_event_id", "event_date_ist"]).agg(
        cells=("imerg_cell_id", "size"), complete_cells=("halfhours_on_day", lambda s: int((s == 48).sum())),
        imerg_day_min=("imerg_day_mm", "min"), imerg_day_max=("imerg_day_mm", "max"),
        era5_day_min=("era5_day_mm", "min"), era5_day_max=("era5_day_mm", "max"),
        imerg_max_30min_rate=("imerg_max_30min_rate_mm_h", "max"), imerg_max_1h=("imerg_max_1h_mm", "max"),
        era5_max_1h=("era5_max_1h_mm", "max"), imerg_max_3h=("imerg_max_3h_mm", "max"), era5_max_3h=("era5_max_3h_mm", "max")).reset_index()
    summ["imerg_to_era5_day_ratio"] = (summ.imerg_day_max / summ.era5_day_max.replace(0, np.nan)).round(2)
    summ = summ.merge(ev, on="rain_event_id", how="left")
    num = summ.city_rainfall_reported.map(lambda s: float(re.search(r"(\d+(?:\.\d+)?)\s*mm", str(s)).group(1)) if re.search(r"(\d+(?:\.\d+)?)\s*mm", str(s)) else np.nan)
    summ["reported_first_mm_value"] = num
    summ["note"] = "reported values are point/city figures with varying periods; compare magnitudes only"
    summ.round(2).to_csv(os.path.join(a.out_dir, "imerg_vs_era5_event_summary.csv"), index=False)
    say("\n### Event-day comparison (IST day; range across cells)\n" + summ.drop(columns="note").round(1).to_string(index=False))
    say("\nDecision guide (not automatic): proceed to a full 4-year IMERG extraction only if IMERG is complete for the\n"
        "event windows AND it captures intense short spells that ERA5-Land misses (e.g. 9 Jul 2025, 25 Aug 2026),\n"
        "with plausible timing relative to reports. Otherwise keep ERA5-Land and document the limitation.")
    open(os.path.join(a.out_dir, "imerg_validation_report.md"), "w").write("\n".join(rep) + "\n")


if __name__ == "__main__":
    main()
