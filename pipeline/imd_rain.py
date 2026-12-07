"""IMD rain-gauge rainfall for the simulator: a small table the API can serve.

Source: India Meteorological Department, 0.25 deg gridded daily rainfall, built
from IMD's rain-gauge network (Pai et al. 2014), via the `imdlib` package.
  final:     yearly files, 2018 to the latest released year
  realtime:  daily files for recent days, provisional until the final release
Day D = the 24 h ending 08:30 IST on D (IMD's rain day).

Run from the repo root (build-only; the API reads the JSON, not imdlib):
    pip install imdlib
    python -m pipeline.imd_rain                       # downloads into data/rain/imd
    python -m pipeline.imd_rain --final-dir DIR --realtime-dir DIR   # files you already have

Writes data/model/imd_rain.json (small, committed):
  cells        the grid cells around Gurugram district ([lat, lon] centres)
  ranges       the days covered, each with its source (final / realtime)
  days         rain in mm per cell, for every day in the ranges with rain somewhere
               (a covered day that is not listed had no rain in any cell)
  climatology  per cell, from the final monsoon days (Jun to Sep): quantiles of
               the daily total and of 3-day totals (context only; nothing scores with them)

The API serves it as weather information for the simulator's day (GET /rain/imd, grid() below).
Agrim's risk levels come only from the MCG flood-risk engine (api/engine.py, api/engine_live.py).
"""
import argparse
import json
from datetime import date, timedelta
from functools import lru_cache

import numpy as np

from pipeline.config import DATA_DIR, RAIN_DIR

OUT = DATA_DIR / "model" / "imd_rain.json"
LATS = [28.0, 28.25, 28.5, 28.75]             # cells covering the district (28.20-28.54 N)
LONS = [76.5, 76.75, 77.0, 77.25, 77.5]       # and (76.65-77.24 E), with a cell of margin
FIRST_YEAR = 2018
MONSOON = ("06", "07", "08", "09")
QUANTILES = [0.5, 0.75, 0.9, 0.95, 0.99, 0.995, 0.999, 1.0]


# ---- reading (the API) ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def table() -> dict:
    return json.loads(OUT.read_text())


def covered(day: str) -> str | None:
    """The source of IMD's figure for that rain day (final / realtime), or None if not covered."""
    return next((r["source"] for r in table()["ranges"] if r["first"] <= day <= r["last"]), None)


def rain(day: str) -> list:
    """Rain per cell (mm) for IMD rain day `day` (the 24 h ending 08:30 IST on it)."""
    t = table()
    return t["days"].get(day) or [0.0] * len(t["cells"])


def grid(day: str) -> dict:
    """IMD gauge rain around Gurugram for the simulator's day: the 24 h windows from 08:30 IST on
    day - 1, day, day + 1 and day + 2, per 0.25 deg cell (for the map and the weather panels)."""
    d = date.fromisoformat(day)
    starts = [(d + timedelta(days=k)).isoformat() for k in (-1, 0, 1, 2)]
    rain_days = [(d + timedelta(days=k)).isoformat() for k in (0, 1, 2, 3)]
    if any(covered(x) is None for x in rain_days):
        raise ValueError("No IMD gauge rain on record for those days")
    t = table()
    return {
        "date": day, "source": t["source"], "day": t["day"], "cells": t["cells"], "cell_deg": 0.25,
        "provisional": any(covered(x) != "final" for x in rain_days),
        "windows": [{"from": f"{s}T08:30:00+05:30", "to": f"{r}T08:30:00+05:30", "imd_day": r, "mm": rain(r)}
                    for s, r in zip(starts, rain_days)],
    }


# ---- building (needs imdlib) ----------------------------------------------------------------------


def _grid(ds) -> dict[str, list]:
    """Day -> rain per cell (row-major over LATS x LONS), None where IMD has no value."""
    da = ds["rain"] if "rain" in ds else ds[list(ds.data_vars)[0]]
    da = da.where(da > -900)                   # IMD marks missing as -999
    sub = da.sel(lat=LATS, lon=LONS, method="nearest")
    if not (np.allclose(sub.lat, LATS) and np.allclose(sub.lon, LONS)):
        raise SystemExit("IMD grid does not have the expected 0.25 deg cell centres")
    out = {}
    for t, v in zip(sub.time.values, sub.values):
        vals = [None if np.isnan(x) else round(float(x), 1) for x in v.ravel()]
        out[str(t)[:10]] = vals
    return out


def _climatology(days: dict[str, list]) -> list[dict]:
    """Per cell: quantiles of monsoon daily totals and 3-day totals (final data only)."""
    keys = sorted(d for d in days if d[5:7] in MONSOON)
    out = []
    for c in range(len(LATS) * len(LONS)):
        day = [days[d][c] for d in keys if days[d][c] is not None]
        three = []
        for d in keys:
            prev = [(date.fromisoformat(d) - timedelta(days=k)).isoformat() for k in (0, 1, 2)]
            vals = [days[p][c] for p in prev if p in days]
            if len(vals) == 3 and None not in vals:
                three.append(sum(vals))
        q = lambda xs, name: {f"{name}_q{p:g}": round(float(np.quantile(xs, p)), 2) for p in QUANTILES}
        out.append({"n_days": len(day), **q(day, "rain_24h"), **q(three, "rain_72h")})
    return out


def build(final_dir: str, realtime_dir: str, last_final: int, rt_start: str, rt_end: str) -> dict:
    import imdlib as imd
    final = _grid(imd.get_data("rain", FIRST_YEAR, last_final, fn_format="yearwise", file_dir=final_dir).get_xarray())
    rt = _grid(imd.get_real_data("rain", rt_start, rt_end, file_dir=realtime_dir).get_xarray())
    rt = {d: v for d, v in rt.items() if d not in final}
    if not final or not rt:
        raise SystemExit("No IMD data read")
    every = {**final, **rt}
    wet = {d: v for d, v in sorted(every.items()) if any((x or 0) > 0 for x in v) or None in v}
    return {
        "source": "India Meteorological Department, 0.25 deg gridded daily rainfall from rain gauges (imdlib)",
        "day": "Day D = the 24 h ending 08:30 IST on D",
        "cells": [[la, lo] for la in LATS for lo in LONS],
        "ranges": [{"first": min(final), "last": max(final), "source": "final"},
                   {"first": min(rt), "last": max(rt), "source": "realtime (provisional)"}],
        "days": wet,
        "climatology": _climatology(final),
        "climatology_years": f"{FIRST_YEAR}-{last_final}, June to September",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--final-dir", default=str(RAIN_DIR / "imd" / "final"))
    p.add_argument("--realtime-dir", default=str(RAIN_DIR / "imd" / "realtime"))
    p.add_argument("--last-final", type=int, default=2025, help="last year IMD has released as final")
    p.add_argument("--realtime-start", default="2026-05-30")
    p.add_argument("--realtime-end", default="2026-10-01")
    a = p.parse_args()
    data = build(a.final_dir, a.realtime_dir, a.last_final, a.realtime_start, a.realtime_end)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB): {len(data['days'])} days with rain, "
          f"ranges {[(r['first'], r['last']) for r in data['ranges']]}")


if __name__ == "__main__":
    main()
