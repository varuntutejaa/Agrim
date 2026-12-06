#!/usr/bin/env python3
"""
risk_engine.py: Part D. Combined hotspot risk = static vulnerability x dynamic rainfall hazard

Inputs : hotspot_vulnerability.csv (static, 155 rows), results/hazard_era5/hazard_scores_grid.csv.gz (5 cells x hours),
         data/mappings/era5_hotspot_grid_mapping.csv, historical_flood_events.csv (descriptive comparison only)
Outputs: risk_out/hotspot_risk_hourly.csv.gz, risk_out/hotspot_risk_rankings.csv (all 155 hotspots),
         risk_out/event_day_risk.csv, risk_out/event_day_warning_summary.csv, risk_out/risk_run_summary.json

Design (all documented assumptions; see HAZARD_RISK_METHODOLOGY.md)
  * risk_score = H x (VULN_FLOOR + (1 - VULN_FLOOR) x V/100). With no rain (H = 0) risk is 0, whatever V is.
  * Warning level from a matrix of hazard band x vulnerability tier. Hazard band 'none' is always GREEN.
  * Uncertainty is propagated, not hidden: cause-unknown hotspots get a risk RANGE from the vulnerability
    bounds and a precautionary upper warning; unverified-coordinate hotspots get no score; cell-edge,
    weather-QC and rank-stability flags are carried on every row.
  * risk_score is a relative severity scale, NOT a probability; no labels or accuracy figures are produced.
"""
import argparse, json, os
import numpy as np
import pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


VULN_FLOOR = 0.4
LEVELS = ["GREEN", "YELLOW", "ORANGE", "RED"]
MATRIX = {  # hazard band -> {vulnerability tier -> warning}
    "none":     {"Q1": "GREEN",  "Q2": "GREEN",  "Q3": "GREEN",  "Q4": "GREEN"},
    "low":      {"Q1": "GREEN",  "Q2": "GREEN",  "Q3": "GREEN",  "Q4": "YELLOW"},
    "moderate": {"Q1": "YELLOW", "Q2": "YELLOW", "Q3": "ORANGE", "Q4": "ORANGE"},
    "high":     {"Q1": "ORANGE", "Q2": "ORANGE", "Q3": "RED",    "Q4": "RED"},
    "severe":   {"Q1": "RED",    "Q2": "RED",    "Q3": "RED",    "Q4": "RED"},
}
OPERATIONAL_ACTIONS = {
    "GREEN":  "Routine operations; no rainfall-driven action.",
    "YELLOW": "Watch: confirm pump and crew availability; check drain inlets/grates at the hotspot; monitor rain updates.",
    "ORANGE": "Prepare: pre-position dewatering pump and crew at the hotspot; clear inlets; alert Traffic Police for diversions; ward JE/AE on call.",
    "RED":    "Respond: pumps running at the hotspot; field team on site; coordinate traffic diversion and GMDA trunk-drain status; public advisory for the ward.",
}
STRUCTURAL = [  # (condition column, action) - pre-monsoon, from MCG cause analysis and the vulnerability drivers
    ("cause_silted_drain", "De-silt connected storm drains before 1 June and again mid-season."),
    ("cause_drain_blockage", "Remove blockages (debris, crossing telecom cables) from the drain line; schedule inspection."),
    ("cause_no_drainage", "Capital works: build storm-water drain / outlet connection (no drainage present)."),
    ("cause_gmda_drain_overflow", "Coordinate with GMDA on trunk-drain capacity; consider backflow prevention at the outfall."),
    ("cause_external_runoff", "Intercept upslope runoff (interceptor drain / kerb inlets) before it reaches the hotspot."),
    ("cause_low_lying", "Low-lying point: install sump/permanent pump or raise road level where feasible."),
]


def tier_of(v, q):
    return np.select([v < q[0], v < q[1], v < q[2]], ["Q1", "Q2", "Q3"], "Q4")


def warn(band, tier):
    return np.array([MATRIX[b][t] if b in MATRIX else "UNAVAILABLE" for b, t in zip(band, tier)], dtype=object)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vuln", default=str(ROOT / "data/hotspots/hotspot_vulnerability.csv"))
    ap.add_argument("--hazard", default=str(ROOT / "results/hazard_imerg/hazard_scores_unit.csv.gz"))
    ap.add_argument("--mapping", default=str(ROOT / "data/mappings/weather_unit_mapping.csv"))
    ap.add_argument("--events", default=str(ROOT / "data/events/historical_flood_events.csv"))
    ap.add_argument("--out-dir", default=str(ROOT / "results/risk_imerg"))
    a = ap.parse_args(); os.makedirs(a.out_dir, exist_ok=True)

    V = pd.read_csv(a.vuln)
    H = pd.read_csv(a.hazard, parse_dates=["prediction_time_utc"])
    M = pd.read_csv(a.mapping)
    M["dlat"] = 0.05 - (M.hotspot_lat - M.grid_lat).abs()
    M["dlon"] = 0.05 - (M.hotspot_lon - M.grid_lon).abs()
    M["near_cell_edge"] = (np.minimum(M.dlat * 111.32, M.dlon * 111.32 * np.cos(np.radians(M.hotspot_lat))) < 0.5)

    # vulnerability tier thresholds = quartiles of the 118 documented-cause hotspots (as in Part 1)
    doc = V.vulnerability_status.eq("scored")
    q = V.loc[doc, "static_vulnerability_index"].quantile([.25, .5, .75]).to_numpy()
    v = V[["hotspot_id", "hotspot_name_clean", "ward", "zone", "static_vulnerability_index", "index_lower_if_cause_unknown",
           "index_upper_if_cause_unknown", "vulnerability_status", "rank_stability", "relative_vulnerability_tier",
           "top_driver", "cluster_id", "cause_unknown"] + [c for c, _ in STRUCTURAL]].copy()
    v["V"] = v.static_vulnerability_index
    v["V_lo"] = np.where(v.cause_unknown == 1, v.index_lower_if_cause_unknown, v.V)
    v["V_hi"] = np.where(v.cause_unknown == 1, v.index_upper_if_cause_unknown, v.V)

    scored = v[v.V.notna()].merge(M[["hotspot_id", "weather_grid_id", "near_cell_edge"]], on="hotspot_id", how="left")
    assert scored.weather_grid_id.notna().all(), "every scored hotspot must have a weather cell"

    # ------------------------------------------------ hourly hotspot risk (vectorised join on cell)
    hz = H[["weather_grid_id", "prediction_time_utc", "split", "hazard_index", "hazard_band", "hazard_data_flag",
            "rain_3h_mm", "rain_24h_mm", "soil_moisture", "anomaly_pct_vs_2023_25"]]
    R = scored[["hotspot_id", "weather_grid_id", "V", "V_lo", "V_hi", "vulnerability_status", "rank_stability",
                "near_cell_edge"]].merge(hz, on="weather_grid_id", how="inner")
    fac = lambda x: VULN_FLOOR + (1 - VULN_FLOOR) * x / 100
    R["risk_score"] = (R.hazard_index * fac(R.V)).round(2)
    R["risk_score_lo"] = (R.hazard_index * fac(R.V_lo)).round(2)
    R["risk_score_hi"] = (R.hazard_index * fac(R.V_hi)).round(2)
    R["warning_level"] = warn(R.hazard_band, tier_of(R.V, q))
    R["warning_level_upper"] = warn(R.hazard_band, tier_of(R.V_hi, q))   # precautionary, differs only if cause unknown
    flags = []
    for col, txt in [("near_cell_edge", "near_weather_cell_edge")]:
        flags.append(np.where(R[col], txt, ""))
    flags.append(np.where(R.vulnerability_status.eq("scored_cause_unknown"), "vulnerability_cause_unknown_range", ""))
    flags.append(np.where(R.rank_stability.eq("unstable"), "vulnerability_rank_unstable", ""))
    flags.append(np.where(R.hazard_data_flag.ne("ok"), "weather_qc:" + R.hazard_data_flag.astype(str), ""))
    R["uncertainty_flags"] = pd.Series([";".join([x for x in t if x]) for t in zip(*flags)], index=R.index)
    R["hazard_source"] = "ERA5-Land reanalysis (underestimates short convective peaks)"
    assert R.loc[R.hazard_band.eq("none"), "warning_level"].eq("GREEN").all(), "dry/none hazard must be GREEN"
    out_cols = ["hotspot_id", "weather_grid_id", "prediction_time_utc", "split", "hazard_index", "hazard_band", "V",
                "risk_score", "risk_score_lo", "risk_score_hi", "warning_level", "warning_level_upper",
                "uncertainty_flags", "hazard_data_flag"]
    R[out_cols].to_csv(os.path.join(a.out_dir, "hotspot_risk_hourly.csv.gz"), index=False, compression="gzip")

    # ------------------------------------------------ per-hotspot rankings (all 155 rows)
    R["year"] = R.prediction_time_utc.dt.year
    def agg(df):
        return pd.Series({
            "mean_risk": df.risk_score.mean(), "p99_risk": df.risk_score.quantile(.99), "max_risk": df.risk_score.max(),
            "hours_orange_plus": int(df.warning_level.isin(["ORANGE", "RED"]).sum()),
            "hours_red": int(df.warning_level.eq("RED").sum()),
            "hours_orange_plus_upper": int(df.warning_level_upper.isin(["ORANGE", "RED"]).sum())})
    all4 = R.groupby("hotspot_id").apply(agg).add_suffix("_2023_26")
    y26 = R[R.year == 2026].groupby("hotspot_id").apply(agg).add_suffix("_2026")
    rk = v.merge(all4, left_on="hotspot_id", right_index=True, how="left").merge(y26, left_on="hotspot_id", right_index=True, how="left")
    rk = rk.merge(M[["hotspot_id", "weather_grid_id", "near_cell_edge"]], on="hotspot_id", how="left")
    ranked = rk.mean_risk_2023_26.notna() & rk.vulnerability_status.eq("scored")
    rk["risk_rank_2023_26"] = rk.loc[ranked, "mean_risk_2023_26"].rank(ascending=False, method="min")
    rk["risk_rank_status"] = np.select(
        [ranked, rk.vulnerability_status.eq("scored_cause_unknown"), rk.vulnerability_status.str.startswith("not_scored")],
        ["ranked", "provisional_cause_unknown (see range columns)", "not_assessable_unverified_coordinates"], "")
    rk["mean_risk_range_if_cause_unknown"] = ""
    for hid in rk.loc[rk.vulnerability_status.eq("scored_cause_unknown"), "hotspot_id"]:
        sub = R[R.hotspot_id == hid]
        rk.loc[rk.hotspot_id == hid, "mean_risk_range_if_cause_unknown"] = f"{sub.risk_score_lo.mean():.2f}-{sub.risk_score_hi.mean():.2f}"

    def actions(r):
        acts = []
        if r.vulnerability_status.startswith("not_scored"):
            return "Verify GPS coordinates in the field (needed before any risk scoring); then rerun the pipeline."
        if r.cause_unknown == 1:
            acts.append("Field survey to record the waterlogging cause (MCG list gives only a severity label).")
        for c, txt in STRUCTURAL:
            if r.get(c, 0) == 1: acts.append(txt)
        if r.top_driver == "imperviousness": acts.append("Dense impervious catchment: add kerb inlets / on-site detention in redevelopment.")
        if r.near_cell_edge: acts.append("Weather-cell edge: check rainfall in the neighbouring cell when issuing warnings.")
        return " | ".join(dict.fromkeys(acts))
    rk["recommended_pre_monsoon_actions"] = rk.apply(actions, axis=1)
    rk["operational_actions_by_warning"] = "; ".join(f"{k}: {v_}" for k, v_ in OPERATIONAL_ACTIONS.items())
    rk["priority"] = np.select([rk.risk_rank_2023_26 <= 20, rk.risk_rank_2023_26 <= 59,
                                rk.risk_rank_status.str.startswith("provisional"), rk.risk_rank_status.str.startswith("not_assessable")],
                               ["P1 (top 20)", "P2", "P2-provisional (cause unknown)", "data-fix first"], "P3")
    rk = rk.sort_values(["risk_rank_2023_26", "hotspot_id"], na_position="last")
    keep = ["hotspot_id", "hotspot_name_clean", "ward", "zone", "weather_grid_id", "risk_rank_2023_26", "risk_rank_status", "priority",
            "mean_risk_2023_26", "p99_risk_2023_26", "max_risk_2023_26", "hours_orange_plus_2023_26", "hours_red_2023_26",
            "hours_orange_plus_upper_2023_26", "mean_risk_2026", "hours_orange_plus_2026", "hours_red_2026",
            "mean_risk_range_if_cause_unknown", "static_vulnerability_index", "relative_vulnerability_tier", "vulnerability_status",
            "rank_stability", "top_driver", "cluster_id", "near_cell_edge", "recommended_pre_monsoon_actions", "operational_actions_by_warning"]
    rk[keep].round(3).to_csv(os.path.join(a.out_dir, "hotspot_risk_rankings.csv"), index=False)

    # ------------------------------------------------ documented event days (descriptive)
    ev = pd.read_csv(a.events)
    city = ev[ev.location_match_confidence == "city_level"].drop_duplicates("rain_event_id")[["rain_event_id", "event_date"]]
    R["date_ist"] = R.prediction_time_utc.dt.tz_convert("Asia/Kolkata").dt.date.astype(str)
    lvl = {k: i for i, k in enumerate(LEVELS)}
    E = R[R.date_ist.isin(city.event_date)].copy()
    E["lvl"] = E.warning_level.map(lvl)
    day = E.groupby(["date_ist", "hotspot_id"]).agg(peak_risk=("risk_score", "max"), peak_hazard=("hazard_index", "max"),
                                                    peak_level=("lvl", "max")).reset_index()
    day["peak_warning"] = day.peak_level.map(dict(enumerate(LEVELS)))
    lab = ev[ev.hotspot_id.notna()][["rain_event_id", "event_date", "hotspot_id", "label_class", "location_match_confidence"]]
    lab = lab[lab.label_class.isin(["verified_positive", "probable_positive_needs_verification"])].drop_duplicates(["event_date", "hotspot_id"])
    lab["hotspot_id"] = lab.hotspot_id.astype(int)
    day = day.merge(lab.rename(columns={"event_date": "date_ist"}), on=["date_ist", "hotspot_id"], how="left")
    day["documented_at_this_hotspot"] = day.label_class.fillna("not documented (unknown, NOT negative)")
    day = city.rename(columns={"event_date": "date_ist"}).merge(day.drop(columns="rain_event_id"), on="date_ist")
    day.round(2).to_csv(os.path.join(a.out_dir, "event_day_risk.csv"), index=False)
    ws = day.pivot_table(index=["rain_event_id", "date_ist"], columns="peak_warning", values="hotspot_id", aggfunc="count", fill_value=0)
    ws = ws.reindex(columns=LEVELS, fill_value=0)
    ws["max_hazard"] = day.groupby(["rain_event_id", "date_ist"]).peak_hazard.max()
    ws.to_csv(os.path.join(a.out_dir, "event_day_warning_summary.csv"))
    doc_hits = day[day.label_class.notna()][["rain_event_id", "date_ist", "hotspot_id", "label_class", "peak_hazard", "peak_risk", "peak_warning"]]

    summ = dict(
        hotspots_scored=int(scored.hotspot_id.nunique()), hotspots_not_assessable=int((~v.V.notna()).sum()),
        hourly_rows=int(len(R)), vuln_tier_thresholds=q.round(2).tolist(), vuln_floor=VULN_FLOOR,
        warning_hour_share_2026=R[R.year == 2026].warning_level.value_counts(normalize=True).round(4).to_dict(),
        green_when_hazard_none=bool(R.loc[R.hazard_band.eq("none"), "warning_level"].eq("GREEN").all()),
        max_risk_when_rain24h_lt_1mm=float(R.loc[R.rain_24h_mm < 1, "risk_score"].max()),
        documented_hotspot_event_days_seen=doc_hits.to_dict("records"))
    json.dump(summ, open(os.path.join(a.out_dir, "risk_run_summary.json"), "w"), indent=1, default=str)
    print(json.dumps({k: v_ for k, v_ in summ.items() if k != "documented_hotspot_event_days_seen"}, indent=1, default=str))
    print(doc_hits.to_string(index=False))
    print(ws.to_string())
    print(rk[keep[:14]].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
