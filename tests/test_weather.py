"""Server-side weather fallback (api/weather.py): same Open-Meteo answer, second host when the
first can't be reached, cached, and only around Gurugram."""
import pytest
import requests
from fastapi import HTTPException

from api import weather


class Resp:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class Req:
    def __init__(self, host="1.2.3.4"):
        self.client = type("C", (), {"host": host})()


@pytest.fixture(autouse=True)
def clean():
    weather._cache.clear()
    weather._rate.clear()


def test_second_host_is_used_when_the_first_cannot_be_reached(monkeypatch):
    calls = []

    def get(url, params, headers, timeout):
        calls.append(url)
        if url.startswith("https://api.open-meteo.com/"):
            raise requests.ConnectionError("Network is unreachable")
        return Resp({"current": {"temperature_2m": 22.8}, "params": params})

    monkeypatch.setattr(weather.requests, "get", get)
    out = weather.point(Req(), lat=28.4951, lon=77.0885)
    assert out["current"]["temperature_2m"] == 22.8
    assert calls == list(weather.HOSTS)
    assert out["params"]["latitude"] == "28.50" and out["params"]["forecast_days"] == "3"
    weather.point(Req(), lat=28.4951, lon=77.0885)                  # cached: no new calls
    assert len(calls) == 2


def test_both_hosts_down_is_a_502(monkeypatch):
    def get(*a, **k):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(weather.requests, "get", get)
    with pytest.raises(HTTPException) as e:
        weather.point(Req(), lat=28.46, lon=77.03)
    assert e.value.status_code == 502


def test_only_places_around_gurugram(monkeypatch):
    monkeypatch.setattr(weather.requests, "get", lambda *a, **k: Resp({}))
    with pytest.raises(HTTPException) as e:
        weather.point(Req(), lat=19.07, lon=72.87)
    assert e.value.status_code == 422


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(weather.requests, "get", lambda *a, **k: Resp({}))
    monkeypatch.setenv("WEATHER_PER_IP", "2")
    weather.point(Req(), lat=28.46, lon=77.03)
    weather.point(Req(), lat=28.46, lon=77.03)
    with pytest.raises(HTTPException) as e:
        weather.point(Req(), lat=28.46, lon=77.03)
    assert e.value.status_code == 429
