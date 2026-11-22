"""The rain layer must stay valid JSON even when a forecast is old (no hours ahead)."""
import json

import pandas as pd


def test_old_forecast_gives_null_peak_not_nan(tmp_path, monkeypatch):
    from api import data
    csv, meta = tmp_path / "latest.csv", tmp_path / "latest_meta.json"
    # A forecast whose hours all lie in the past (fetched days ago): the past windows
    # have rain, but the "next 24 h" window is empty, so its peak has no value.
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    end = datetime.now(ZoneInfo("Asia/Kolkata")).replace(tzinfo=None, minute=0, second=0, microsecond=0) - timedelta(hours=2)
    times = pd.date_range(end=end, periods=48, freq="h")
    pd.DataFrame({"point_id": "P1", "lat": 28.45, "lon": 77.03, "model": "ecmwf_ifs",
                  "time": times, "precip_mm": 1.0}).to_csv(csv, index=False)
    meta.write_text(json.dumps({"fetched_at": "2020-07-01T00:00:00+05:30", "models": ["ecmwf_ifs"]}))
    monkeypatch.setattr(data, "FORECAST_CSV", csv)
    monkeypatch.setattr(data, "FORECAST_META", meta)
    out = data.rain_latest_geojson()
    json.dumps(out, allow_nan=False)                       # raises on NaN
    p = out["features"][0]["properties"]
    flat = json.dumps(p)
    assert "NaN" not in flat and "null" in flat            # the empty peak is null
