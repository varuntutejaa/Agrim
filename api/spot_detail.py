"""Point-level evidence from the same weather and vulnerability rows used by the map."""
import json
from datetime import date
from functools import lru_cache
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException

from api import engine, engine_live, engine_view, risk

router = APIRouter(prefix="/engine")

VULNERABILITY_INPUTS = ("elevation_m", "mean_elev_250m", "relative_elev_m", "slope_deg", "builtup_pct_250m")
VULNERABILITY_EXTRA = ("geo_coord_status", "geo_extraction_status", "geo_feature_source", "cluster_assignment_basis",
                       "cause_component_status", "index_lower_if_cause_unknown", "index_upper_if_cause_unknown")
HAZARD_OUTPUTS = ("c_intensity", "c_accumulation", "c_anomaly_wet", "c_wetness",
                  "anomaly_pct_vs_2023_25", "hazard_index", "hazard_band")
RISK_OUTPUTS = ("warning_level", "warning_level_upper", "risk_score", "risk_score_lo", "risk_score_hi", "uncertainty_flags")


@lru_cache(maxsize=1)
def point_index():
    return {p["id"]: p for p in risk.points()}


@lru_cache(maxsize=1)
def hotspot_by_point():
    return {point_id: hotspot_id for hotspot_id, ids in engine.mcg_links().items() for point_id in ids}


@lru_cache(maxsize=1)
def vulnerability_config():
    return json.loads((engine.ENGINE_ROOT / "config/static_vulnerability_config.json").read_text())


@lru_cache(maxsize=1)
def vulnerability_rows():
    return engine._engine().vuln.set_index("hotspot_id")


@lru_cache(maxsize=4)
def mapping(name: str):
    return pd.read_csv(engine.ENGINE_ROOT / "data/mappings" / f"{name}.csv").set_index("hotspot_id")


def clean(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def vulnerability(hotspot_id: int):
    row = vulnerability_rows().loc[hotspot_id]
    config = vulnerability_config()
    components = config["components"]
    weights = {key: c["importance"] * c["reliability"] for key, c in components.items()}
    used = sum(weight for key, weight in weights.items() if pd.notna(row[key]))
    return {
        "inputs": {key: clean(row[key]) for key in VULNERABILITY_INPUTS},
        "metadata": {key: clean(row.get(key)) for key in VULNERABILITY_EXTRA},
        "score": clean(row.static_vulnerability_index), "status": row.vulnerability_status,
        "coordinates": [clean(row.latitude), clean(row.longitude)],
        "cause_text": clean(row.waterlogging_cause_clean),
        "causes": [{"key": key, "points": points, "present": clean(row.get(key))}
                   for key, points in config["cause_points"].items()],
        "components": [{
            "key": key, "description": component["description"], "importance": component["importance"],
            "reliability": component["reliability"], "weight": weights[key] / sum(weights.values()),
            "applied_weight": weights[key] / used if used and pd.notna(row[key]) else None,
            "value": clean(row[key]), "points": clean(row[f"pts_{key}"]),
        } for key, component in components.items()],
    }


def cell_link(hotspot_id: int, replay: bool):
    links = mapping("weather_unit_mapping" if replay else "era5_hotspot_grid_mapping")
    if hotspot_id not in links.index:
        return None
    link = links.loc[hotspot_id]
    out = {"id": link.weather_grid_id, "rain_center": [float(link.grid_lat), float(link.grid_lon)]}
    if replay:
        out.update(rain_cell=link.imerg_cell_id, soil_cell=link.era5_cell_id,
                   soil_center=[float(x) for x in mapping("era5_hotspot_grid_mapping").loc[hotspot_id, ["grid_lat", "grid_lon"]]])
    return out


def records(frame: pd.DataFrame, time_name: str) -> list[dict]:
    return json.loads(frame.rename_axis(time_name).reset_index().to_json(orient="records", date_format="iso", double_precision=15))


def model_hours(trace, cell_id: str, hotspot_id: int, start: pd.Timestamp, end: pd.Timestamp, features: list[str], replay: bool):
    decisions = pd.date_range(start, end, inclusive="left", freq="h")
    f = trace["features"]
    feature_columns = [*features, *HAZARD_OUTPUTS, "data_flag"]
    if replay:
        feature_columns += ["missing_hours_168h", "provisional_in_168h"]
    values = f[f.weather_grid_id == cell_id].set_index("prediction_time_utc").reindex(index=decisions, columns=feature_columns)
    risk_rows = trace["risk"]
    scores = risk_rows[risk_rows.hotspot_id == hotspot_id].set_index("prediction_time_utc").reindex(index=decisions, columns=RISK_OUTPUTS)
    weather_hours = pd.date_range(start - pd.Timedelta(hours=168), end - pd.Timedelta(hours=1), inclusive="left", freq="h")

    def samples(key, columns):
        frame = trace[key]
        return frame[frame.weather_grid_id == cell_id].set_index("timestamp_utc").reindex(index=weather_hours, columns=columns)

    columns = ["rain_1h_mm", "soil_moisture"]
    if replay:
        source_hours = samples("raw", [*columns, "max_30min_rate_mm_h", "data_flag"])
    else:
        source_hours = samples("raw", columns).add_prefix("raw_").join(samples("calibrated", columns).add_prefix("used_"))
    return {
        "hourly": records(values.join(scores), "prediction_time"),
        "source_hours": records(source_hours, "hour_start"),
    }


def explain(point_id: str, window: str, replay_date: date | None):
    point = point_index().get(point_id)
    if point is None:
        raise HTTPException(404, "Waterlogging point not found.")
    replay = replay_date is not None
    if replay:
        view = engine.at(replay_date.isoformat())
        model = engine._engine()
        traces = {}
    else:
        snapshot = engine_live.live_snapshot()
        view, traces = snapshot["body"], snapshot["traces"]
        model = engine_live._engine()

    selected = view["windows"][window]
    row = risk.point_rows(view, window).get(point_id)
    hotspot_id = hotspot_by_point().get(point_id)
    static = vulnerability(hotspot_id) if hotspot_id is not None else None
    link = cell_link(hotspot_id, replay) if hotspot_id is not None else None
    start, end = (pd.Timestamp(selected[key]).tz_convert("UTC") for key in ("start", "end"))

    series = {}
    if link and static and static["score"] is not None:
        if replay:
            _, features, scored = engine.replay_window_frames(selected["start"][:10])
            traces = {"imerg": {"raw": engine._features(), "features": features, "risk": scored}}
        series = {name: model_hours(trace, link["id"], hotspot_id, start, end, model.features, replay)
                  for name, trace in traces.items()}

    return {
        "point": point, "hotspot_id": hotspot_id, "vulnerability": static, "cell": link, "assessment": row,
        "window": {"key": window, "start": selected["start"], "end": selected["end"]},
        **{key: view.get(key) for key in ("mode", "date", "issued_at", "fetched_at", "available", "unavailable_reason",
                                         "source", "calibration", "engine_model", "caveats")},
        "models": {"imerg": "NASA IMERG V07"} if replay else view["models"],
        "calibrated_models": list((engine_live.calibration() or {}).get("rain", {})) if not replay else [],
        "model": {
            "features": model.features, "log1p": model.log1p, "training_years": model.cfg["train_years"],
            "thresholds": model.T, "weights": model.weights, "wetness_floor": model.wet_floor, "bands": model.bands,
            "tier_thresholds": model.risk_cfg["vulnerability_tier_thresholds"],
            "warning_matrix": model.risk_cfg["warning_matrix"], "vulnerability_floor": model.risk_cfg["vuln_floor"],
        },
        "series": series,
    }


@router.get("/point-details/{point_id}")
def point_details(point_id: str, window: Literal["next_24h", "day_2"] = "next_24h", date: date | None = None):
    return engine._or_503(explain, point_id, window, date)
