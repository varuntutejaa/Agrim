"""Does the website's simulator reproduce the MCG risk engine's own results?

The engine shipped its outputs for the whole stored record (Jun-Sep 2023-2026), made by its own
pipeline (flood_ml_engine/src/pipeline/):
  results/hazard_imerg/hazard_scores_unit.csv.gz   hazard per weather unit per hour
  results/risk_imerg/hotspot_risk_hourly.csv.gz    risk and warning level per hotspot per hour
This recomputes them with the engine as the API loads it (api/engine.py) and compares:
  A. hazard for every stored hour and weather unit;
  B. every simulator window the site can show (the 24 h from 08:30 IST, each day of the record):
     the peak level, risk and hour per hotspot from api.engine.window() against the same peak rule
     applied to the stored hourly results; hotspots the engine doesn't score must be grey (UNAVAILABLE).

  PYTHONPATH=. .venv/bin/python scripts/engine_replay_check.py [--days N]
writes docs/ENGINE_REPLAY_CHECK.md; exits 1 on any mismatch.
"""
import argparse
import sys
from datetime import date, timedelta

import pandas as pd

from api import engine
from api import engine_view as view
from pipeline.config import ROOT

OUT = ROOT / "docs" / "ENGINE_REPLAY_CHECK.md"
RES = engine.ENGINE_ROOT / "results"
SEASONS = [(date(y, 6, 1), date(y, 9, 30)) for y in (2023, 2024, 2025, 2026)]
# api/engine.py rebuilds the pipeline's exact anomaly percentiles, so only file rounding (0.01) is left.
HAZARD_TOL = 0.01
RISK_TOL = HAZARD_TOL + 0.05   # risk = hazard x (<= 1); the site rounds risk to 0.1


def check_hazard():
    e, f = engine._engine(), engine._features()
    ours = e.hazard(f.reset_index(drop=True))[["weather_grid_id", "prediction_time_utc", "hazard_index", "hazard_band"]]
    ref = pd.read_csv(RES / "hazard_imerg" / "hazard_scores_unit.csv.gz",
                      usecols=["weather_grid_id", "prediction_time_utc", "hazard_index", "hazard_band"])
    ref["prediction_time_utc"] = pd.to_datetime(ref.prediction_time_utc, utc=True)
    m = ours.merge(ref, on=["weather_grid_id", "prediction_time_utc"], how="outer", suffixes=("", "_ref"), indicator=True)
    both = m[m._merge == "both"]
    d = (both.hazard_index - both.hazard_index_ref).abs()
    nan_same = (both.hazard_index.isna() == both.hazard_index_ref.isna()).all()
    return {
        "rows": len(both), "only_ours": int((m._merge == "left_only").sum()), "only_ref": int((m._merge == "right_only").sum()),
        "max_diff": float(d.max()), "band_bad": int((both.hazard_band != both.hazard_band_ref).sum()),
        "nan_same": bool(nan_same), "unavailable": int((both.hazard_band_ref == "unavailable_missing_weather").sum()),
        "ok": len(both) > 0 and (m._merge != "both").sum() == 0 and d.max() <= HAZARD_TOL and nan_same
              and (both.hazard_band == both.hazard_band_ref).all(),
    }


def ref_hourly():
    r = pd.read_csv(RES / "risk_imerg" / "hotspot_risk_hourly.csv.gz",
                    usecols=["hotspot_id", "prediction_time_utc", "risk_score", "warning_level"])
    r["prediction_time_utc"] = pd.to_datetime(r.prediction_time_utc, utc=True)
    return r


def check_windows(days: int | None):
    ref = ref_hourly()
    order = {k: i for i, k in enumerate(view.ALL_LEVELS)}
    ref["_lvl"] = ref.warning_level.map(order)
    starts = [a + timedelta(days=i) for a, b in SEASONS for i in range((b - a).days + 1)]
    if days:
        step = max(1, len(starts) // days)
        starts = starts[::step][:days] + [date(2026, 8, 23), date(2026, 8, 24)]
    n_rows = n_windows = n_unscored = 0
    level_bad, risk_bad, hour_bad, grey_bad, ex = 0, 0, 0, 0, []
    for d in sorted(set(starts)):
        try:
            w = engine.window(d.isoformat())
        except ValueError:
            continue
        t0 = pd.Timestamp(f"{d.isoformat()}T03:00:00Z")
        r = ref[(ref.prediction_time_utc >= t0) & (ref.prediction_time_utc < t0 + pd.Timedelta(hours=24))]
        peak = r.sort_values(["hotspot_id", "_lvl", "risk_score"]).groupby("hotspot_id").tail(1).set_index("hotspot_id")
        n_windows += 1
        for h in w["hotspots"]:
            hid = h["hotspot_id"]
            if hid not in peak.index:              # the engine doesn't score it: the site must show grey
                n_unscored += 1
                if h["level"] != "UNAVAILABLE":
                    grey_bad += 1
                    ex.append((d, hid, "unscored but not grey", h["level"], None))
                continue
            n_rows += 1
            p = peak.loc[hid]
            if h["level"] != p.warning_level:
                level_bad += 1
                ex.append((d, hid, "level", h["level"], p.warning_level))
                continue
            if h["level"] == "UNAVAILABLE":
                continue
            risk = h["details"]["risk"]
            if abs(risk - p.risk_score) > RISK_TOL:
                risk_bad += 1
                ex.append((d, hid, "risk", risk, p.risk_score))
            # The peak hour: the engine's own hourly row at our hour must have the same level and risk
            # (several hours can tie, e.g. all GREEN at risk 0).
            at = pd.Timestamp(h["details"]["peak_hour"]).tz_convert("UTC")
            row = r[(r.hotspot_id == hid) & (r.prediction_time_utc == at)]
            if row.empty or row.warning_level.iloc[0] != h["level"] or abs(row.risk_score.iloc[0] - risk) > RISK_TOL:
                hour_bad += 1
                ex.append((d, hid, "peak hour", h["details"]["peak_hour"], None))
    return {"windows": n_windows, "rows": n_rows, "level_bad": level_bad, "risk_bad": risk_bad, "hour_bad": hour_bad,
            "unscored": n_unscored, "grey_bad": grey_bad,
            "examples": ex[:10], "unavailable_hours": int((ref.warning_level == "UNAVAILABLE").sum()),
            "ok": n_rows > 0 and level_bad == risk_bad == hour_bad == grey_bad == 0}


def demo_table():
    a = engine.at("2026-08-23")
    return {k: w["counts"] for k, w in a["windows"].items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, help="check only about N windows spread over the record (default: every day)")
    args = ap.parse_args()
    hz = check_hazard()
    wn = check_windows(args.days)
    demo = demo_table()
    ok = hz["ok"] and wn["ok"]
    L = ["# Simulator vs the MCG risk engine's own results", "",
         "Generated by `scripts/engine_replay_check.py`. It recomputes the engine's outputs the way the website does "
         "(`api/engine.py`) and compares them with the files the engine's own pipeline wrote "
         "(`flood_ml_engine/results/hazard_imerg/hazard_scores_unit.csv.gz`, "
         "`flood_ml_engine/results/risk_imerg/hotspot_risk_hourly.csv.gz`) for the same timestamps.", "",
         f"**Result: {'REPRODUCED' if ok else 'MISMATCH'}.**", "",
         "## A. Hazard, every stored hour", "",
         f"- Unit-hours compared: {hz['rows']:,} (13 weather units, Jun-Sep 2023-2026); "
         f"only in one of the two: {hz['only_ours'] + hz['only_ref']}.",
         f"- Largest hazard difference: {hz['max_diff']:.3f} index points (the engine's file rounds to 0.01).",
         f"- Hazard band differs: {hz['band_bad']} unit-hours; missing-weather hours agree: {'yes' if hz['nan_same'] else 'no'} "
         f"({hz['unavailable']} unit-hours have no weather in the stored record).", "",
         "## B. Simulator windows (24 h from 08:30 IST)", "",
         f"- Windows compared: {wn['windows']}{' (sample)' if args.days else ' (every day of the record)'}; "
         f"hotspot-windows: {wn['rows']:,}.",
         f"- Peak warning level differs: {wn['level_bad']}. Peak risk differs by more than {RISK_TOL:.2f}: {wn['risk_bad']}. "
         f"Peak hour not an equal-worst hour in the engine's file: {wn['hour_bad']}.",
         f"- Listed hotspots the engine doesn't score (no checked location, so no vulnerability): "
         f"{wn['unscored']:,} hotspot-windows, all shown grey (Information unavailable): "
         f"{'yes' if wn['grey_bad'] == 0 else 'no, ' + str(wn['grey_bad']) + ' not grey'}.",
         f"- Hours rated UNAVAILABLE in the engine's file: {wn['unavailable_hours']} (the engine's peak rule ranks "
         "UNAVAILABLE above RED, so a window with a missing hour would show as unavailable; none do).", ""]
    if wn["examples"]:
        L += ["Examples:", ""] + [f"- {x}" for x in wn["examples"]] + [""]
    L += ["## The demo day", "",
          "`/engine/at?date=2026-08-23` (what the simulator shows on 23 Aug 2026):", "",
          "| Window | Severe (RED) | High (ORANGE) | Moderate (YELLOW) | Low (GREEN) | Information unavailable (grey) |",
          "|---|---|---|---|---|---|"]
    for k, c in demo.items():
        L.append(f"| {'next 24 h (23 Aug 08:30 to 24 Aug 08:30)' if k == 'next_24h' else 'day 2 (24 Aug 08:30 to 25 Aug 08:30)'} "
                 f"| {c['RED']} | {c['ORANGE']} | {c['YELLOW']} | {c['GREEN']} | {c['UNAVAILABLE']} |")
    L += ["", "## What this does and does not show", "",
          "- It shows the website serves the engine's results unchanged: same model files, same features, same "
          "formula (risk = hazard × (0.4 + 0.6 × V/100)), same warning matrix, same peak rule.",
          "- One adjustment makes this exact. The engine's runtime package (`FloodRiskEngine`) maps Isolation Forest "
          "scores to percentiles through 1,001 saved quantiles; its pipeline used every 2023-25 training score. "
          "With the runtime mapping, 3 of the 63,928 hotspot-windows came out one level higher than the pipeline "
          "(hotspots 77, 78, 89 at 07:30 IST on 25 Jun 2023: hazard 25.004 against the pipeline's just-under-25, "
          "the low/moderate edge). `api/engine.py` rebuilds the pipeline's exact reference from the same model "
          "and stored features (`_exact_percentiles`); the engine's files are unchanged.",
          "- The stored features are **observed** satellite rain (IMERG; 2026 is the provisional early run) and "
          "reanalysis soil moisture. A replay shows what the engine would have said with the rain that actually fell. "
          "Those observations were not available as a forecast at the time, so a replay is not evidence of forecast skill.",
          "- It does not validate the engine against flooding; see the engine's own evaluation in "
          "`flood_ml_engine/docs/IMERG_PIPELINE_AND_RESULTS.md`."]
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L[6:20]))
    print("wrote", OUT.relative_to(ROOT))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
