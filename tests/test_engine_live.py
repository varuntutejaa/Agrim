"""The MCG risk engine on live forecasts (api/engine_live.py). No network: Open-Meteo is replaced."""
from datetime import datetime, timedelta, timezone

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


def raw_answer(rain_at=None, drop=None) -> list:
    """Open-Meteo's JSON for the 5 cells, as fetch_raw() returns it."""
    rows = om_rows(rain_at, drop=drop)
    out = []
    for c in L.cells():
        g = rows[rows.weather_grid_id == c["id"]]
        h = {"time": g.time.dt.strftime("%Y-%m-%dT%H:%M").tolist(), f"{L.SOIL_VAR}_{L.SOIL_MODEL}": g.soil.tolist()}
        for m in L.MODELS:
            h[f"precipitation_{m}"] = [None if v != v else v for v in g.precip.tolist()]
        out.append({"hourly": h})
    return out


def serve(monkeypatch, rain_at=None, drop=None, at=NOW):
    """Open-Meteo answers with this forecast, fetched at `at`."""
    data = raw_answer(rain_at, drop)
    monkeypatch.setattr(L, "fetch_raw", lambda: (data, "test-host"))
    monkeypatch.setattr(L, "_utcnow", lambda: at)


def refuse(monkeypatch):
    def down():
        raise RuntimeError("Open-Meteo didn't answer (HTTPError)")
    monkeypatch.setattr(L, "fetch_raw", down)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    L._cache.clear()
    monkeypatch.setattr(L, "stored", lambda: None)          # never the real database
    yield
    L._cache.clear()


def rows(r, k="next_24h"):
    return r["windows"][k]["hotspots"]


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
    serve(monkeypatch)
    r = L.live(NOW)
    assert r["mode"] == "forecast" and r["available"] is True and r["issued_at"] == "2026-08-23T09:30:00+05:30"
    nxt, d2 = r["windows"]["next_24h"], r["windows"]["day_2"]
    assert (nxt["start"], nxt["end"], d2["end"]) == ("2026-08-23T10:30:00+05:30", "2026-08-24T10:30:00+05:30", "2026-08-25T10:30:00+05:30")
    for w in (nxt, d2):
        assert w["counts"]["GREEN"] == 131 and w["counts"]["UNAVAILABLE"] == 24 and len(w["hotspots"]) == 155
    assert all(m["history_hours"] >= 168 for m in r["inputs"].values())
    h = next(x for x in rows(r) if x["level"] == "GREEN")
    assert set(h["details"]["models"]) == set(L.MODELS) and "weather_qc:forecast" in h["details"]["flags"]
    assert h["peak_at"] is None and h["onset_at"] is None                  # times only for Moderate or worse
    grey = [x for x in rows(r) if x["level"] == "UNAVAILABLE"]
    assert {x["details"]["unavailable"] for x in grey} == {"not_scored_unverified_coordinates", "not_scored_missing_coordinates"}
    assert any("not been validated" in c for c in r["caveats"]) and "not a probability" in r["disclaimer"]
    assert r["assessable"] == 131 and r["hotspots_total"] == 155


def test_point_evidence_uses_same_live_run_and_calibrated_inputs(monkeypatch):
    from api import risk, spot_detail

    serve(monkeypatch, rain_at={"2026-08-23T06:00Z": 10.0})
    snapshot = L.live_snapshot(NOW)
    monkeypatch.setattr(L, "live_snapshot", lambda: snapshot)
    data = spot_detail.explain("MCG-001", "next_24h", None)
    assert data["assessment"] == risk.point_rows(snapshot["body"])["MCG-001"]
    assert data["issued_at"] == snapshot["body"]["issued_at"]
    assert set(data["series"]) == set(L.MODELS)
    for model in data["series"].values():
        assert len(model["hourly"]) == 24
        assert len(model["source_hours"]) == 191
        wet = next(hour for hour in model["source_hours"] if hour["raw_rain_1h_mm"] == 10.0)
        scoring = next(hour for hour in model["hourly"] if pd.Timestamp(hour["prediction_time"]) ==
                       pd.Timestamp(wet["hour_start"]) + pd.Timedelta(hours=1))
        assert scoring["rainfall_mm"] == wet["used_rain_1h_mm"]
        assert all(feature in scoring for feature in data["model"]["features"])


def test_a_forecast_storm_raises_levels_in_its_window_only(monkeypatch):
    storm = {f"2026-08-24T{h:02d}:00Z": 25.0 for h in range(12, 17)}         # 125 mm on day 2 (prediction times)
    serve(monkeypatch, storm)
    r = L.live(NOW)
    assert r["windows"]["next_24h"]["counts"]["GREEN"] == 131
    d2 = r["windows"]["day_2"]["counts"]
    assert d2["RED"] + d2["ORANGE"] > 0
    worst = rows(r, "day_2")[0]                                             # most serious first
    assert worst["level"] in ("RED", "ORANGE") and worst["level"] == worst["details"]["level_max"]   # identical models agree
    assert all(v["peak_at"].startswith("2026-08-24") for v in worst["details"]["models"].values())
    assert worst["peak_at"].startswith("2026-08-24") and worst["onset_at"] <= worst["peak_at"]
    assert worst["rain"]["basis"] == "forecast" and worst["rain"]["max_mm"] >= 100
    assert [x["code"] for x in worst["reasons"]][:1] in (["burst"], ["long_rain"], ["unusual"])


def test_missing_hours_are_not_filled(monkeypatch):
    """A missing hour leaves every 7-day total that spans it unknown: those hours aren't scored, and a
    window that is only partly known is never called low risk."""
    serve(monkeypatch, drop={f"2026-08-20T{h:02d}:00Z" for h in range(0, 6)})
    r = L.live(NOW)
    assert r["windows"]["next_24h"]["counts"]["UNAVAILABLE"] == r["windows"]["day_2"]["counts"]["UNAVAILABLE"] == 155
    L._cache.clear()
    serve(monkeypatch, drop={"2026-08-23T12:00Z"})                         # one hour inside the window
    h = next(x for x in rows(L.live(NOW)) if x["details"].get("models"))
    assert h["level"] == "UNAVAILABLE"                                    # dry where known, but not "low risk"
    assert all(0 < v["hours"] < 24 for v in h["details"]["models"].values())


def test_a_failed_refresh_keeps_scoring_the_last_forecast_until_it_is_too_old(monkeypatch):
    serve(monkeypatch)
    L.live(NOW)
    refuse(monkeypatch)
    later = L.live(NOW + timedelta(hours=2))
    assert later["available"] is True and later["data_age_hours"] == 2.0
    assert later["issued_at"] == "2026-08-23T11:30:00+05:30"               # windows move on with the clock
    L._cache.pop("fail_at", None)
    old = L.live(NOW + timedelta(hours=15))                                # past FRESH_MAX: grey, never green
    assert old["available"] is False and old["stale"] is True
    assert {w["counts"]["UNAVAILABLE"] for w in old["windows"].values()} == {155}


def test_sathi_reads_the_live_engine(monkeypatch):
    from api import sathi
    serve(monkeypatch)
    lines = sathi.risk_sheet(L.live(NOW), None)
    assert lines[0].startswith("RISK: MCG flood-risk engine, LIVE FORECAST") and "Experimental" in lines[0]
    assert "not probabilities" in lines[0]
    assert "Severe 0, High 0, Moderate 0, Low 131, no assessment 24 (of 155 MCG spots)" in lines[1]


def test_when_open_meteo_refuses_the_server_scores_the_scheduled_jobs_copy(monkeypatch):
    refuse(monkeypatch)
    storm = {f"2026-08-24T{h:02d}:00Z": 25.0 for h in range(12, 17)}
    saved = {"fetched_at": "2026-08-22T23:40:00+00:00", "host": "api.open-meteo.com", "data": raw_answer(storm)}
    monkeypatch.setattr(L, "stored", lambda: saved)
    r = L.live(NOW)                                                          # 4.5 h after the job's fetch
    assert "scheduled job" in r["source"] and "23 Aug 05:10" in r["source"]
    assert r["windows"]["next_24h"]["start"] == "2026-08-23T10:30:00+05:30"   # windows from now, not from the fetch
    assert r["windows"]["day_2"]["counts"]["ORANGE"] + r["windows"]["day_2"]["counts"]["RED"] > 0
    for old in ({**saved, "fetched_at": "2026-08-22T04:00:00+00:00"}, None):  # 24 h old, or no copy: grey everywhere
        L._cache.clear()
        monkeypatch.setattr(L, "stored", lambda old=old: old)
        r = L.live(NOW)
        assert r["available"] is False and r["unavailable_reason"]
        assert all(h["level"] == "UNAVAILABLE" for w in r["windows"].values() for h in w["hotspots"])
