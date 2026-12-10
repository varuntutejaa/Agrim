"""Add IMD gauge-based daily rainfall to flood_dataset.csv.

Source: India Meteorological Department 0.25 deg gridded daily rainfall (built from
rain-gauge observations), downloaded with the `imdlib` package from IMD Pune.
  final data:      2018 - latest released year
  real-time data:  recent days not yet in the final release (provisional)

New columns:
  imd_rain_day_mm          IMD daily total for the row's date
  imd_rain_prev_day_mm     IMD daily total for the day before
  imd_rain_source          final / realtime(provisional) / missing
The script first prints IMD totals around three storms with official rain
figures, so the day convention can be checked before the columns are used.

    pip install imdlib
    python add_imd_rain.py
"""
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd
import imdlib as imd

FINAL_DIR, RT_DIR = "imd_final", "imd_realtime"
d = pd.read_csv("flood_dataset.csv")
d["date"] = pd.to_datetime(d.timestamp.str[:10])
first_year, last_year = d.date.dt.year.min(), d.date.dt.year.max()


def series_from(ds, source):
    da = ds["rain"] if "rain" in ds else ds[list(ds.data_vars)[0]]
    da = da.where(da > -900)            # IMD uses -999 for missing
    return da, source


frames = []
# 1) final yearly files, newest year first so we learn where final data stops
final_last = None
for y in range(first_year, last_year + 1):
    try:
        data = imd.get_data("rain", y, y, fn_format="yearwise", file_dir=FINAL_DIR)
        frames.append(series_from(data.get_xarray(), "final"))
        final_last = y
        print(f"IMD final {y}: ok")
    except Exception as e:  # year not released yet
        print(f"IMD final {y}: not available ({type(e).__name__})")

# 2) real-time (provisional) for monsoon days after the last final year
for y in range(first_year, last_year + 1):
    if final_last is not None and y <= final_last:
        continue
    start, end = f"{y}-05-30", f"{y}-10-01"
    try:
        rt = imd.get_real_data("rain", start, end, file_dir=RT_DIR)
        frames.append(series_from(rt.get_xarray(), "realtime(provisional)"))
        print(f"IMD real-time {y}: ok")
    except Exception as e:
        print(f"IMD real-time {y}: not available ({type(e).__name__}: {e})")

# nearest IMD cell for each location
locs = d.drop_duplicates("location_id")[["location_id", "lat", "lon"]]
recs = []
for da, src in frames:
    for _, r in locs.iterrows():
        s = da.sel(lat=r.lat, lon=r.lon, method="nearest").to_series()
        s.index = pd.to_datetime(s.index).normalize()
        recs.append(pd.DataFrame({"location_id": r.location_id, "date": s.index,
                                  "imd_mm": s.values, "imd_src": src}))
imd_df = pd.concat(recs).dropna(subset=["imd_mm"]).drop_duplicates(["location_id", "date"], keep="first")

# convention check on storms with official figures (Gurugram centre cell)
print("\nIMD totals around storms with official figures (Hero Honda Chowk cell):")
hh = imd_df[imd_df.location_id == "H002"].set_index("date").imd_mm
for day, official in [("2025-07-09", "133 mm overnight 9-10 Jul, by 08:30 10 Jul"),
                      ("2025-09-01", ">100 mm 3-7 pm on 1 Sep"),
                      ("2026-08-07", "~97 mm on Fri 7 Aug (began early morning)")]:
    t = pd.Timestamp(day)
    vals = {str((t + pd.Timedelta(days=k)).date()): hh.get(t + pd.Timedelta(days=k), np.nan) for k in (-1, 0, 1)}
    print(f"  {official}: " + ", ".join(f"{k} {v:.1f}" for k, v in vals.items()))

m = imd_df.rename(columns={"imd_mm": "imd_rain_day_mm", "imd_src": "imd_rain_source"})
d = d.drop(columns=[c for c in d.columns if c.startswith("imd_")], errors="ignore")
d = d.merge(m, on=["location_id", "date"], how="left")
prev = m.assign(date=m.date + pd.Timedelta(days=1)).rename(
    columns={"imd_rain_day_mm": "imd_rain_prev_day_mm"})[["location_id", "date", "imd_rain_prev_day_mm"]]
d = d.merge(prev, on=["location_id", "date"], how="left")
d["imd_rain_source"] = d.imd_rain_source.fillna("missing")
d = d.drop(columns=["date"])
d.to_csv("flood_dataset.csv", index=False)
print("\nfilled:", d.imd_rain_day_mm.notna().mean().round(3), "| by source:", d.imd_rain_source.value_counts().to_dict())
