"""Authenticated collection of real municipal ground truth."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from api import auth
from api.collection_sheet import FIELDS, MAX_BYTES, csv_bytes, excel_bytes, parse_sheet
from api.collection_store import CollectionStore, Conflict, store, utc
from api.collection_weather import STATIC, catalog, collect, context
from api.field import process_photo
from api.field_store import NotConfigured

IST = ZoneInfo("Asia/Kolkata")
PERMISSION = "collection:inspect"


def collection_user(user=Depends(auth.optional_user)):
    if user and user.get("demo"):
        if not user.get("demo_workspace"):
            raise HTTPException(401, "Sign in again to open your demo workspace.")
        return auth.check(user, "collection:demo")
    return auth.check(user, PERMISSION)


def database(user=Depends(collection_user)):
    try:
        db = store()
        return db.for_demo(user["demo_workspace"]) if user.get("demo") else db
    except NotConfigured as error:
        raise HTTPException(503, str(error)) from error


router = APIRouter(prefix="/field-collection", dependencies=[Depends(collection_user)])
DB = Annotated[CollectionStore, Depends(database)]
Officer = Annotated[dict, Depends(collection_user)]
Status = Literal["flooded", "not_flooded", "not_inspected"]


class Inspection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    hotspot_id: int
    status: Status
    observed_at: AwareDatetime
    physically_inspected: bool
    depth_cm: float | None = Field(None, ge=0, le=10000)
    flooded_area_m2: float | None = Field(None, ge=0, le=1e8)
    waterlogging_start: AwareDatetime | None = None
    waterlogging_end: AwareDatetime | None = None
    road_access: Literal["clear", "partially_blocked", "completely_blocked"] | None = None
    drainage_condition: Literal["clear", "silted", "blocked", "overflowing", "no_drainage", "not_inspected"] | None = None
    pumps_deployed: int | None = Field(None, ge=0, le=10000)
    pumping_start: AwareDatetime | None = None
    pumping_end: AwareDatetime | None = None
    remarks: str | None = Field(None, max_length=3000)
    photo_b64: str | None = Field(None, max_length=11_200_000)

    @model_validator(mode="after")
    def check_values(self):
        if self.hotspot_id not in catalog():
            raise ValueError("Unknown municipal hotspot ID.")
        future = datetime.now(timezone.utc)
        if self.observed_at > future:
            raise ValueError("The observation time must have already occurred.")
        if (self.status != "not_inspected") != self.physically_inspected:
            raise ValueError("Flooded or Not flooded requires a verified physical inspection. Choose No for Not inspected.")
        if self.status != "flooded" and any(v is not None for v in (self.depth_cm, self.flooded_area_m2, self.waterlogging_start, self.waterlogging_end)):
            raise ValueError("Enter waterlogging measurements only for a flooded observation.")
        for start, end in ((self.waterlogging_start, self.waterlogging_end), (self.pumping_start, self.pumping_end)):
            if (start and start > future) or (end and end > future):
                raise ValueError("Waterlogging and pumping times must have already occurred.")
            if start and end and start > end:
                raise ValueError("End times must be after their corresponding start times.")
        if self.waterlogging_start and self.waterlogging_start > self.observed_at:
            raise ValueError("Waterlogging start cannot be after the observation.")
        if self.waterlogging_end and self.waterlogging_end < self.observed_at:
            raise ValueError("Waterlogging end cannot precede an observation recorded as flooded.")
        if self.remarks:
            self.remarks = self.remarks.strip() or None
        return self

    def record(self):
        data = self.model_dump(exclude={"photo_b64"})
        for key, value in data.items():
            if isinstance(value, datetime):
                data[key] = utc(value)
        photo = process_photo(self.photo_b64) if self.photo_b64 else None
        return data, photo


def as_datetime(value):
    return datetime.fromisoformat(value)


def day_window(day):
    start = datetime.combine(day, time.min, IST)
    return start, start + timedelta(days=1)


def reference_time(day):
    _, end = day_window(day)
    return min(end - timedelta(seconds=1), datetime.now(timezone.utc))


def grouped(db, day):
    start, end = day_window(day)
    out = defaultdict(list)
    for row in db.observations(utc(start), utc(end)):
        out[row["hotspot_id"]].append(row)
    return out


def target(record):
    if record["physically_inspected"]:
        return {"flooded": 1, "not_flooded": 0}.get(record["status"])
    return None


def recorded_rain(evidence):
    gauge = evidence["gauge"]
    if gauge and gauge["mm"] is not None:
        return {"mm": gauge["mm"], "source": gauge["source"], "valid_at": gauge["end"]}
    for key in ("imerg", "era5", "era5_atmosphere"):
        src = evidence["weather"][key]
        if src["rain"]["rain_24h_mm"] is not None:
            return {"mm": src["rain"]["rain_24h_mm"], "source": src["source"], "valid_at": src["valid_at"]}
    return None


def flat_evidence(evidence, include_forecast=False):
    out = {"reference_valid_at": evidence["valid_at"], **{f"imd_{k}": v for k, v in (evidence["gauge"] or {}).items()}}
    for kind, src in evidence["weather"].items():
        out.update({f"{kind}_{key}": value for key, value in src["rain"].items()})
        out.update({f"{kind}_{key}": src[key] for key in ("source", "cell", "valid_at", "status", "soil_moisture", "fetched_at", "peak_30min_rate_mm_h")})
        out[f"{kind}_quality"] = ", ".join(src["quality"])
    forecast = evidence["advance_forecast"]
    for key in ("source", "issued_at", "upstream_issued_at", "valid_at"):
        out[f"advance_{key}"] = forecast.get(key) if forecast else None
    if include_forecast:
        out["advance_previous_warning"] = forecast.get("previous_warning") if forecast else None
        replay = evidence["retrospective_score"] or {}
        for key in ("source", "valid_at", "anomaly_pct_vs_2023_25", "hazard_index", "risk_score", "calculated_band"):
            out[f"replay_{key}"] = replay.get(key)
    from api.engine_live import MODELS
    for name in MODELS:
        values = forecast["models"].get(name, {}) if forecast else {}
        keys = ["forecast_rain_1h_mm", "forecast_soil_moisture"]
        if include_forecast:
            keys.extend(("rainfall_mm", "rain_3h_mm", "rain_6h_mm", "rain_24h_mm", "rain_48h_mm", "rain_7d_mm",
                         "soil_moisture", "anomaly_pct_vs_2023_25", "hazard_index", "risk_score", "warning_level"))
        out.update({f"advance_{name}_{metric}": values.get(metric) for metric in keys})
    return out


def filtered_hotspots(ward=None, zone=None):
    return [h for h in catalog().values() if (ward is None or str(h["ward"]) == ward) and (zone is None or str(h["zone"]) == zone)]


def with_target(row):
    return {**row, "training_target": target(row)}


@router.get("/hotspots")
def hotspots():
    return {"hotspots": list(catalog().values())}


@router.get("/evidence/{hotspot_id}")
def evidence(hotspot_id: int, observed_at: AwareDatetime, db: DB):
    if hotspot_id not in catalog():
        raise HTTPException(404, "Municipal hotspot not found.")
    if observed_at > datetime.now(timezone.utc):
        raise HTTPException(422, "Use an observation time that has already occurred.")
    return collect(hotspot_id, context(db, observed_at))


@router.post("/observations", status_code=201)
def create_observation(item: Inspection, db: DB, user: Officer):
    try:
        row = db.save([item.record()], user["username"])[0]
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    return with_target(row)


@router.put("/observations/{identifier}")
def edit_observation(identifier: str, version: int, item: Inspection, db: DB, user: Officer):
    try:
        row = db.save([item.record()], user["username"], (identifier, version))[0]
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    return with_target(row)


@router.get("/observations/{identifier}/evidence")
def observation_evidence(identifier: str, db: DB):
    revisions = db.audit(identifier)
    if not revisions:
        raise HTTPException(404, "Observation not found.")
    row = revisions[-1]["snapshot"]
    onset = as_datetime(row["waterlogging_start"]) if row["waterlogging_start"] else None
    return collect(row["hotspot_id"], context(db, as_datetime(row["observed_at"]), onset, reveal=True))


@router.get("/observations/{identifier}/audit")
def audit(identifier: str, db: DB):
    rows = db.audit(identifier)
    if not rows:
        raise HTTPException(404, "Observation not found.")
    return {"revisions": rows}


@router.get("/photos/{identifier}")
def photo(identifier: str, db: DB):
    data = db.photo(identifier)
    if not data:
        raise HTTPException(404, "Inspection photo not found.")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/register")
def register(day: date, db: DB, ward: str | None = None, zone: str | None = None,
             completion: Literal["inspected", "pending"] | None = None):
    observations = grouped(db, day)
    locations = filtered_hotspots(ward, zone)
    @lru_cache(maxsize=48)
    def for_time(valid):
        return context(db, valid, include_archive=False)

    stats = {"total": len(locations), "inspected": 0, "flooded": 0, "verified_non_flooded": 0, "pending": 0}
    rows = []
    ref = reference_time(day)
    for entry in locations:
        reports = observations[entry["hotspot_id"]]
        labels = {target(record) for record in reports}
        inspected = bool(labels.intersection({0, 1}))
        stats["inspected" if inspected else "pending"] += 1
        stats["flooded"] += int(1 in labels)
        stats["verified_non_flooded"] += int(0 in labels)
        if completion and (completion == "inspected") != inspected:
            continue
        last = next((report for report in reversed(reports) if report["physically_inspected"]), None)
        valid = as_datetime(last["observed_at"]) if last else ref
        evidence = collect(entry["hotspot_id"], for_time(valid.replace(minute=0, second=0, microsecond=0)))
        rows.append({"hotspot_id": entry["hotspot_id"], "rainfall": recorded_rain(evidence),
                     "inspected": inspected, "reports": reports, "last_inspection_at": last["observed_at"] if last else None})
    return {"day": day, "summary": stats, "rows": rows}


def attachment(content, filename, media_type):
    return Response(content, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store",
    })


@router.get("/sheet")
def sheet(day: date, db: DB, format: Literal["csv", "xlsx"] = "xlsx"):
    if day > datetime.now(IST).date():
        raise HTTPException(422, "Choose today or a historical date.")
    ctx = context(db, reference_time(day), reveal=True)
    rows = []
    for entry in catalog().values():
        evidence = collect(entry["hotspot_id"], ctx)
        rows.append({**{key: entry[key] for key in ("hotspot_id", "name", "ward", "zone", "lat", "lon")},
                     **dict.fromkeys(FIELDS), **({"is_demo": True} if db.demo else {}), **entry["static"], "terrain_source": entry["terrain_source"],
                     "static_model_source": entry["model_source"], "documented_causes_source": entry["cause_source"],
                     **flat_evidence(evidence, include_forecast=True)})
    columns = list(rows[0])
    filename = f"agrim-{'demo-' if db.demo else ''}monitoring-{day}"
    if format == "csv":
        return attachment(csv_bytes(rows, columns), f"{filename}.csv", "text/csv")
    return attachment(excel_bytes(rows, columns, day, demo=db.demo), f"{filename}.xlsx",
                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/sheet", status_code=201)
async def upload(request: Request, format: Literal["csv", "xlsx"], db: DB, user: Officer):
    from starlette.concurrency import run_in_threadpool
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Upload a monitoring sheet smaller than 2.5 MB.")
    return await run_in_threadpool(import_sheet, bytes(data), format, db, user["username"])


def import_sheet(data, format, db, actor):
    import csv
    import zipfile
    from xml.etree.ElementTree import ParseError
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        rows = parse_sheet(data, format, allow_demo=db.demo)
    except (ValueError, csv.Error, zipfile.BadZipFile, ParseError, InvalidFileException, KeyError, OSError, IndexError) as error:
        raise HTTPException(422, str(error) if isinstance(error, ValueError) else "The monitoring sheet could not be read.") from error
    entries, errors, duplicates = [], [], set()
    for line, row in rows:
        try:
            for key in ("observed_at", "waterlogging_start", "waterlogging_end", "pumping_start", "pumping_end"):
                if key in row:
                    raw = str(row[key])
                    if "T" not in raw and " " not in raw:
                        raise ValueError("Enter both a date and a time.")
                    value = as_datetime(raw.replace("Z", "+00:00"))
                    row[key] = value if value.tzinfo else value.replace(tzinfo=IST)
            for key in ("status", "road_access", "drainage_condition"):
                if key in row and isinstance(row[key], str):
                    row[key] = row[key].lower().replace(" ", "_")
            item = Inspection.model_validate(row)
            pair = item.hotspot_id, utc(item.observed_at)
            if pair in duplicates:
                raise ValueError("Duplicate hotspot and observation time in this sheet.")
            duplicates.add(pair)
            entries.append(item.record())
        except (ValidationError, ValueError) as error:
            detail = "; ".join(f"{'.'.join(map(str, e['loc']))} {e['msg']}".strip() for e in error.errors()) if isinstance(error, ValidationError) else str(error)
            errors.append(f"{line}: {detail}")
    if errors:
        raise HTTPException(422, {"message": "Fix the listed rows and upload again.", "errors": errors[:30]})
    if not entries:
        raise HTTPException(422, "There are no completed inspection rows to import.")
    try:
        saved = db.save(entries, actor)
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    return {"imported": len(saved)}


def observation_context(db, observations, include_replay=True):
    @lru_cache(maxsize=96)
    def fetch(at, cutoff):
        return context(db, at, cutoff, reveal=True)
    for record in observations:
        cutoff = as_datetime(record["waterlogging_start"]) if record["waterlogging_start"] else None
        at = as_datetime(record["observed_at"])
        yield record, collect(record["hotspot_id"], fetch(at, cutoff), include_replay=include_replay)


@router.get("/training")
def training(db: DB):
    rows = []
    for record, evidence in observation_context(db, db.observations()):
        entry = evidence["hotspot"]
        rows.append({"observation_id": record["id"], "hotspot_id": entry["hotspot_id"], "hotspot_name": entry["name"],
                     **({"is_demo": True} if db.demo else {}),
                     "observed_at": record["observed_at"], "submitted_at": record["submitted_at"], "revision": record["version"],
                     "target": target(record), **{f"outcome_{key}": record[key] for key in FIELDS if key != "observed_at"},
                     **{f"context_static_{key}": value for key, value in entry["static"].items()},
                     **{key if key.startswith("advance_") else f"retrospective_{key}": value
                        for key, value in flat_evidence(evidence, include_forecast=True).items()}})
    columns = ["observation_id", "hotspot_id", "observed_at", "target"]
    if db.demo:
        columns.append("is_demo")
    return attachment(csv_bytes(rows, None if rows else columns),
                      f"agrim-{'demo-' if db.demo else ''}labelled-inspections.csv", "text/csv")


@router.get("/readiness")
def readiness(db: DB):
    positives = negatives = static_complete = weather_complete = advance_complete = 0
    hotspots, wet_hours = set(), set()
    for record, evidence in observation_context(db, db.observations(), include_replay=False):
        label = target(record)
        if label is None:
            continue
        hotspots.add(record["hotspot_id"])
        positives += label == 1
        negatives += label == 0
        static_complete += all(v is not None for v in evidence["hotspot"]["static"].values())
        weather_complete += any(src["status"] == "available" for src in evidence["weather"].values())
        forecast = evidence["advance_forecast"]
        advance_complete += bool(forecast and any(m.get("risk_score") is not None for m in forecast["models"].values()))
        available = [src["rain"]["rain_1h_mm"] for src in evidence["weather"].values()]
        measured = next((value for value in available if value is not None), None)
        if measured is not None and measured > 0:
            wet_hours.add(as_datetime(evidence["valid_at"]))
    times = sorted(wet_hours)
    events = int(bool(times)) + sum((b - a) >= timedelta(hours=24) for a, b in zip(times, times[1:]))
    return {"verified": positives + negatives, "positive": positives, "negative": negatives, "events": events,
            "hotspots": len(hotspots), "hotspots_total": len(catalog()), "static_complete": static_complete, "weather_complete": weather_complete,
            "advance_complete": advance_complete,
            "readiness": "Needs sample-size review and independent evaluation" if positives and negatives and events >= 2
            else "Collecting verified labels across more rainfall events"}
