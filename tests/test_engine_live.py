"""The MCG risk engine on live forecasts (api/engine_live.py). No network: Open-Meteo is replaced."""
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from api import engine_live as L

NOW = datetime(2026, 8, 23, 4, 20, tzinfo=timezone.utc)
ISSUED = pd.Timestamp("2026-08-23T04:00:00Z")


def om_rows(rain_at: dict | None = None, soil=0.4, drop: set | None = None) -> pd.DataFrame:
    """Open-Meteo-style hourly rows for the 5 cells: 8 past days + 4 forecast days, stamped at hour end."""
    t = pd.date_range("2026-08-15T00:00Z", "2026-08-26T23:00Z", freq="h")
    out = []
    for c in L.cells():
        p = pd.Series(0.0, index=t)
        for k, v in (rain_at or {}).items():
            p[pd.Timestamp(k)] = v
        for k in drop or ():
            p[pd.Timestamp(k)] = np.nan
        out.append(pd.DataFrame({"weather_grid_id": c["id"], "time": t, "precip": p.to_numpy(), "soil": soil}))
    return pd.concat(out, ignore_index=True)


def fake(rain_at=None, drop=None):
    hours = L.to_engine_hours(om_rows(rain_at, drop=drop))
    return lambda: ({m: hours for m in L.MODELS}, "test")


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    L._cache.clear()
    yield
    L._cache.clear()


def test_open_meteo_rain_is_moved_to_the_engines_hour():
    """Open-Meteo stamps rain at the END of its hour; the engine wants rain in [H, H+1) at H."""
    h = L.to_engine_hours(om_rows({"2026-08-23T10:00Z": 7.0}))
    one = h[h.weather_grid_id == L.cells()[0]["id"]].set_index("timestamp_utc")
    assert one.loc[pd.Timestamp("2026-08-23T09:00Z"), "rain_1h_mm"] == 7.0
    assert one.loc[pd.Timestamp("2026-08-23T10:00Z"), "rain_1h_mm"] == 0.0
    assert one.loc[pd.Timestamp("2026-08-23T10:00Z"), "soil_moisture"] == 0.4      # soil: the state at the hour


def test_consensus_is_the_level_most_models_reach():
    assert L._consensus(["GREEN", "ORANGE", "RED"]) == "ORANGE"
    assert L._consensus(["RED", "RED", "GREEN"]) == "RED"
    assert L._consensus(["GREEN", "RED"]) == "GREEN"          # two models: both must reach it
    assert L._consensus(["YELLOW"]) == "YELLOW" and L._consensus([]) == "UNAVAILABLE"


def test_calibration_keeps_dry_hours_dry_and_missing_hours_missing():
    cal = L.calibration()
    assert cal and set(cal["rain"]) == set(L.MODELS) and cal["soil"]
    x = np.array([0.0, np.nan, 0.5, 2.0, 10.0, 80.0])
    y = L._qmap(x, cal["rain"]["ecmwf_ifs"], rain=True)
    assert y[0] == 0 and np.isnan(y[1]) and np.all(np.diff(y[2:]) >= 0) and y[-1] > 0
    s = L._qmap(np.array([0.2, 0.3, 0.4]), cal["soil"], rain=False)
    assert np.all(np.diff(s) > 0)


def test_dry_forecast_is_all_green_with_history_and_flags(monkeypatch):
    monkeypatch.setattr(L, "fetch_forecast", fake())
    r = L.live(NOW)
    assert r["kind"] == "forecast" and r["issued_at"] == "2026-08-23T09:30:00+05:30"
    nxt, d2 = r["windows"]["next_24h"], r["windows"]["day_2"]
    assert (nxt["start"], nxt["end"], d2["end"]) == ("2026-08-23T10:30:00+05:30", "2026-08-24T10:30:00+05:30", "2026-08-25T10:30:00+05:30")
    assert nxt["counts"]["GREEN"] == d2["counts"]["GREEN"] == 131
    assert all(m["history_hours"] >= 168 for m in r["inputs"].values())
    h = nxt["hotspots"][0]
    assert set(h["models"]) == set(L.MODELS) and "weather_qc:forecast" in h["flags"]
    assert any("not been validated" in c for c in r["caveats"]) and "not a probability" in r["disclaimer"]
    assert len(r["not_assessable"]) == 24


def test_a_forecast_storm_raises_levels_in_its_window_only(monkeypatch):
    storm = {f"2026-08-24T{h:02d}:00Z": 25.0 for h in range(12, 17)}         # 125 mm on day 2 (prediction times)
    monkeypatch.setattr(L, "fetch_forecast", fake(storm))
    r = L.live(NOW)
    assert r["windows"]["next_24h"]["counts"]["GREEN"] == 131
    d2 = r["windows"]["day_2"]["counts"]
    assert d2["RED"] + d2["ORANGE"] > 0
    worst = max(r["windows"]["day_2"]["hotspots"], key=lambda h: L.ORDER.index(h["level"]))
    assert worst["level"] == worst["level_max"]                             # three identical models agree
    assert all(v["peak_at"].startswith("2026-08-24") for v in worst["models"].values())


def test_missing_hours_are_not_filled(monkeypatch):
    """A missing hour leaves every 7-day total that spans it unknown: those hours aren't scored."""
    monkeypatch.setattr(L, "fetch_forecast", fake(drop={f"2026-08-20T{h:02d}:00Z" for h in range(0, 6)}))
    r = L.live(NOW)
    assert r["windows"]["next_24h"]["counts"]["UNAVAILABLE"] == r["windows"]["day_2"]["counts"]["UNAVAILABLE"] == 131
    L._cache.clear()
    monkeypatch.setattr(L, "fetch_forecast", fake(drop={"2026-08-23T12:00Z"}))     # one hour inside the window
    h = L.live(NOW)["windows"]["next_24h"]["hotspots"][0]
    assert h["models"]["ecmwf_ifs"]["hours"] == 7 and "hours_missing" in h["flags"]


def test_a_failed_refresh_serves_the_last_result_marked_stale(monkeypatch):
    monkeypatch.setattr(L, "fetch_forecast", fake())
    L.live(NOW)

    def down():
        raise RuntimeError("Open-Meteo didn't answer")
    monkeypatch.setattr(L, "fetch_forecast", down)
    r = L.live(NOW.replace(hour=6))
    assert r["stale"] is True and r["issued_at"] == "2026-08-23T09:30:00+05:30"
    L._cache.clear()
    with pytest.raises(RuntimeError):
        L.live(NOW)


def test_sathi_gets_the_live_engine_only_once_it_has_run(monkeypatch):
    from api import sathi
    assert sathi.live_engine_sheet() == []                                  # never waits for a forecast fetch
    monkeypatch.setattr(L, "fetch_forecast", fake())
    L.live(NOW)
    lines = sathi.live_engine_sheet()
    assert lines[0].startswith("MCG RISK ENGINE, FORECAST") and "unvalidated" in lines[0]
    assert lines[1].startswith("- next 24 h: RED 0, ORANGE 0, YELLOW 0, GREEN 131")


def raw_answer(rain_at=None) -> list:
    """Open-Meteo's JSON for the 5 cells, as fetch_raw() returns it."""
    rows = om_rows(rain_at)
    out = []
    for c in L.cells():
        g = rows[rows.weather_grid_id == c["id"]]
        h = {"time": g.time.dt.strftime("%Y-%m-%dT%H:%M").tolist(), f"{L.SOIL_VAR}_{L.SOIL_MODEL}": g.soil.tolist()}
        for m in L.MODELS:
            h[f"precipitation_{m}"] = g.precip.tolist()
        out.append({"hourly": h})
    return out


def test_when_open_meteo_refuses_the_server_scores_the_scheduled_jobs_copy(monkeypatch):
    def refused():
        raise RuntimeError("Open-Meteo didn't answer (HTTPError)")
    monkeypatch.setattr(L, "fetch_forecast", refused)
    storm = {f"2026-08-24T{h:02d}:00Z": 25.0 for h in range(12, 17)}
    saved = {"fetched_at": "2026-08-22T23:40:00+00:00", "host": "api.open-meteo.com", "data": raw_answer(storm)}
    monkeypatch.setattr(L, "stored", lambda: saved)
    r = L.live(NOW)                                                          # 4.5 h after the job's fetch
    assert "scheduled job" in r["source"] and "23 Aug 05:10" in r["source"]
    assert r["windows"]["next_24h"]["start"] == "2026-08-23T10:30:00+05:30"   # windows from now, not from the fetch
    assert r["windows"]["day_2"]["counts"]["ORANGE"] + r["windows"]["day_2"]["counts"]["RED"] > 0
    L._cache.clear()
    monkeypatch.setattr(L, "stored", lambda: {**saved, "fetched_at": "2026-08-22T04:00:00+00:00"})   # 24 h old: too old
    with pytest.raises(RuntimeError):
        L.live(NOW)
    L._cache.clear()
    monkeypatch.setattr(L, "stored", lambda: None)
    with pytest.raises(RuntimeError):
        L.live(NOW)
