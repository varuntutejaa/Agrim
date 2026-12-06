"""
api_example.py: minimal FastAPI backend around flood_engine.service.

  pip install fastapi uvicorn
  cd flood_ml_engine && PYTHONPATH=src uvicorn api_example:app --app-dir src --port 8000

Endpoints
  GET  /health                     engine status, thresholds, disclaimer
  GET  /hotspots                   static hotspot list with vulnerability
  GET  /hotspots/{hotspot_id}      one hotspot + its historical ranking
  GET  /rankings?limit=20          historical risk ranking (IMERG model)
  POST /risk/score                 current risk from hourly rainfall + soil moisture (see service.score)
  GET  /replay/{date_ist}?source=  replay a stored Jun-Sep 2023-2026 day (YYYY-MM-DD), source=imerg|era5
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from flood_engine import service

app = FastAPI(title="Gurugram hotspot flood-risk engine", version="1.0.0",
              description=service.DISCLAIMER)


class RainRow(BaseModel):
    imerg_cell_id: str
    timestamp_utc: str = Field(description="start of the hour, ISO 8601 UTC")
    rain_1h_mm: float | None
    max_30min_rate_mm_h: float | None


class SoilRow(BaseModel):
    era5_cell_id: str
    timestamp_utc: str
    soil_moisture: float | None


class ScoreRequest(BaseModel):
    rain_by_cell: list[RainRow]
    soil_by_cell: list[SoilRow]
    prediction_time_utc: str | None = None
    data_flag: str | None = Field(default=None, description="e.g. 'forecast' or 'imerg_early' - carried into flags")


@app.get("/health")
def health():
    return service.health()


@app.get("/hotspots")
def hotspots():
    return service.list_hotspots()


@app.get("/hotspots/{hotspot_id}")
def hotspot(hotspot_id: int):
    try:
        return service.get_hotspot(hotspot_id)
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.get("/rankings")
def rankings(limit: int = 155):
    return service.rankings(limit)


@app.post("/risk/score")
def score(req: ScoreRequest):
    try:
        return service.score(req.model_dump())
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/replay/{date_ist}")
def replay(date_ist: str, source: str = "imerg"):
    try:
        return service.replay(date_ist, source)
    except ValueError as e:
        raise HTTPException(404, str(e))
