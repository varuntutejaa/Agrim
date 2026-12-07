"""Field Flood Reports: validation, GPS distance, photos, offline resends, review, export.

All reports here are SYNTHETIC test inputs written into a throwaway in-memory
SQLite store; nothing touches the live database or the real dataset files.
"""
import base64
import csv
import io
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from PIL import Image
from pydantic import ValidationError

from api import auth, field, field_store
from pipeline import export_field_reports as ex

IST = ZoneInfo("Asia/Kolkata")
HHC = (28.436014, 77.010327)            # Hero Honda Chowk (H002) in data/field/locations.csv
# Signed-in staff (SYNTHETIC test accounts; see api/auth.py for the roles).
CREW = auth.public_user({"username": "t-crew-1", "role": "crew", "zone": "III"})
CREW2 = auth.public_user({"username": "t-crew-2", "role": "crew", "zone": "III"})
VIEWER = auth.public_user({"username": "t-viewer", "role": "viewer", "zone": None})


@pytest.fixture(autouse=True)
def memory_store(monkeypatch):
    field._rate.clear()
    yield field_store.reset_for_tests("sqlite::memory:")


def jpeg_b64(size=(2400, 1800), with_exif=True) -> str:
    im = Image.new("RGB", size, (90, 120, 160))
    buf = io.BytesIO()
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = "TestCam"                                  # Make
        exif[0x0132] = "2026:07:09 10:00:00"                     # DateTime
        im.save(buf, "JPEG", exif=exif.tobytes())
    else:
        im.save(buf, "JPEG")
    return base64.b64encode(buf.getvalue()).decode()


def body(**kw) -> field.FieldReportIn:
    base = dict(client_id=kw.pop("client_id", f"test-{datetime.now().timestamp():.6f}".replace(".", "-")),
                observed_at=datetime.now(IST) - timedelta(minutes=5), trigger="manual", location_id="H002",
                lat=HHC[0], lon=HHC[1], water=False, drains_blocked="no", passable="yes", reporter_id="T-CREW-1",
                zone="III")
    base.update(kw)
    return field.FieldReportIn(**base)


# ---- form validation -----------------------------------------------------------------------
def test_water_yes_needs_depth_duration_and_photo():
    with pytest.raises(ValidationError, match="depth"):
        body(water=True, duration_class="lt1h", photo_b64=jpeg_b64())
    with pytest.raises(ValidationError, match="how long"):
        body(water=True, depth_class="knee", photo_b64=jpeg_b64())
    with pytest.raises(ValidationError, match="photo"):
        body(water=True, depth_class="knee", duration_class="lt1h")
    assert body(water=True, depth_class="knee", duration_class="lt1h", photo_b64=jpeg_b64()).water


def test_no_water_has_no_depth_and_photo_is_optional():
    with pytest.raises(ValidationError, match="depth only applies"):
        body(water=False, depth_class="ankle")
    assert body(water=False).photo_b64 is None


def test_no_names_or_phone_numbers():
    with pytest.raises(ValidationError):
        body(reporter_id="Ramesh Kumar")                  # spaces: a name, not a crew id
    with pytest.raises(ValidationError, match="phone"):
        body(reporter_id="9876543210")
    with pytest.raises(ValidationError, match="phone"):
        body(note="call me on 98765 43210")


def test_one_place_and_a_sane_time():
    with pytest.raises(ValidationError, match="one of the two"):
        body(location_id="H002", new_place_name="New underpass")
    with pytest.raises(ValidationError, match="needs a position"):
        body(location_id=None, new_place_name="New underpass", lat=None, lon=None)
    with pytest.raises(ValidationError, match="future"):
        body(observed_at=datetime.now(IST) + timedelta(hours=1))
    with pytest.raises(ValidationError, match="outside Gurugram"):
        body(lat=19.07, lon=72.87)


# ---- GPS distance ------------------------------------------------------------------------
def test_far_from_spot_needs_a_reason():
    far = (HHC[0] + 0.006, HHC[1])                         # ~670 m north
    with pytest.raises(HTTPException) as e:
        field.submit(body(lat=far[0], lon=far[1]), CREW)
    assert e.value.status_code == 422 and "give a reason" in e.value.detail
    out = field.submit(body(lat=far[0], lon=far[1], distance_reason="pin is on the wrong side of the flyover"), CREW)
    assert "far_from_spot" in out["warnings"]
    assert 600 < out["report"]["distance_to_spot_m"] < 750


def test_near_spot_has_no_warning():
    out = field.submit(body(lat=HHC[0] + 0.001, lon=HHC[1]), CREW)       # ~110 m
    assert out["warnings"] == [] and out["report"]["distance_to_spot_m"] < 300


# ---- photos: EXIF stripped, at most 1600 px, old photo warned ------------------------------------
def test_photo_is_reencoded_without_exif():
    out = field.submit(body(water=True, depth_class="knee", duration_class="1to3h", photo_b64=jpeg_b64()), CREW)
    rep = out["report"]
    data = field_store.store().get_photo(rep["photo_url"].rsplit("/", 1)[-1])
    im = Image.open(io.BytesIO(data))
    assert max(im.size) <= 1600
    assert len(im.getexif()) == 0
    assert rep["depth_cm"] == 45 and len(rep["photo_sha256"]) == 64


def test_old_photo_is_warned_not_blocked():
    out = field.submit(body(water=True, depth_class="ankle", duration_class="lt1h", photo_b64=jpeg_b64(with_exif=False),
                            photo_taken_at=datetime.now(IST) - timedelta(hours=5)), CREW)
    assert "photo_older_than_2h" in out["warnings"]


# ---- offline queue: a resend of the same report is stored once ---------------------------------------
def test_resend_of_the_same_report_is_stored_once():
    b = body(client_id="queued-0001-abcd")
    first, again = field.submit(b, CREW), field.submit(b, CREW)
    assert first["created"] and not again["created"]
    assert first["report"]["id"] == again["report"]["id"]
    assert len(field_store.store().list_reports()) == 1


# ---- sign-in, roles and rate limit -----------------------------------------------------------------------
def test_reports_need_a_sign_in_and_real_ones_need_field_submit():
    with pytest.raises(HTTPException) as e:
        field.submit(body(), None)                                   # the public can't send reports
    assert e.value.status_code == 401
    with pytest.raises(HTTPException) as e:
        field.submit(body(), VIEWER)                                 # viewer: demo only
    assert e.value.status_code == 403
    assert field.submit(body(is_demo=True), VIEWER)["created"]
    out = field.submit(body(reporter_id="SOMEONE-ELSE"), CREW)
    assert out["report"]["reporter_id"] == "t-crew-1"                # the signed-in id, not what the form says


def test_rate_limit_per_reporter(monkeypatch):
    monkeypatch.setenv("FIELD_RATE_PER_HOUR", "2")
    field.submit(body(), CREW)
    field.submit(body(), CREW)
    with pytest.raises(HTTPException) as e:
        field.submit(body(), CREW)
    assert e.value.status_code == 429
    assert field.submit(body(), CREW2)["created"]


# ---- review ------------------------------------------------------------------------------------------
def test_reject_needs_a_reason():
    with pytest.raises(ValidationError, match="reason"):
        field.ReviewIn(decision="reject", reviewer="Officer A")
    assert field.ReviewIn(decision="reject", reviewer="Officer A", note="photo is of another road")


def test_approving_a_new_place_can_add_it():
    rep = field.submit(body(location_id=None, new_place_name="Sector 99 underpass", lat=28.45, lon=76.98), CREW)["report"]
    out = field.review(rep["id"], field.ReviewIn(decision="approve", reviewer="Officer A", add_location=True))
    assert out["added_location"] and out["report"]["location_id"] == out["added_location"]
    assert any(x["location_id"] == out["added_location"] for x in field.locations())
    with pytest.raises(HTTPException) as e:                       # can't review twice
        field.review(rep["id"], field.ReviewIn(decision="approve", reviewer="Officer B"))
    assert e.value.status_code == 409


def test_forecast_vs_reality_line():
    assert field.forecast_vs_reality({"alert_level": "RED", "water": True, "depth_class": "knee"}) == \
        "Risk engine said Severe risk (Red), crew says knee-deep"
    assert field.forecast_vs_reality({"alert_level": "UNAVAILABLE", "water": False, "depth_class": None}) == \
        "No risk assessment at the time; crew says no water"
    assert field.forecast_vs_reality({"alert_level": "red", "water": True, "depth_class": "ankle"}) == \
        "Agrim's earlier rules said Red, crew says ankle-deep"                    # a report from before the engine
    assert field.forecast_vs_reality({"alert_level": None, "water": False, "depth_class": None}).startswith("No MCG point within")


# ---- rain trigger -------------------------------------------------------------------------------------
def test_rain_trigger(monkeypatch):
    """From the live engine's own forecast (Open-Meteo, three models): no other rain source."""
    import pandas as pd
    from api import engine_live as L
    from tests.test_engine_live import raw_answer
    now = datetime(2026, 8, 23, 12, 0, tzinfo=IST)                              # 06:30 UTC
    rain = {"2026-08-23T04:00Z": 0.4, "2026-08-23T05:00Z": 0.4, "2026-08-23T06:00Z": 0.4, "2026-08-23T08:00Z": 3.5}
    def offline():
        raise RuntimeError("no network in tests")
    monkeypatch.setattr(L, "fetch_raw", offline)
    monkeypatch.setattr(L, "stored", lambda: None)
    L._cache.clear()
    L._cache["inputs"] = {"inputs": L.parse(raw_answer(rain)), "fetched": pd.Timestamp(now).tz_convert("UTC"), "source": "test"}
    try:
        st = field.rain_status(now)
        assert st["rain_active"] and st["max_mm_per_h"] == 3.5
        monkeypatch.setenv("FIELD_RAIN_MMH", "5")
        assert not field.rain_status(now)["rain_active"]
        r = field.rain_at(28.45, 77.03, now)
        assert r["last_1h_mm"] == 0.4 and r["last_3h_mm"] == 1.2 and "model estimate" in r["label"]
    finally:
        L._cache.clear()
    assert field.rain_status(now)["rain_active"] is False                      # no forecast loaded: no trigger


# ---- export ------------------------------------------------------------------------------------------
def at(hid: str) -> dict:
    loc = next(x for x in field.locations() if x["location_id"] == hid)
    return {"location_id": hid, "lat": loc["lat"], "lon": loc["lon"]}


def _approve(rep_id):
    field.review(rep_id, field.ReviewIn(decision="approve", reviewer="Officer A"))


def test_export_only_approved_non_demo_one_row_per_day(tmp_path):
    t0 = datetime.now(IST).replace(hour=10, minute=0, second=0, microsecond=0)
    if t0 > datetime.now(IST):
        t0 -= timedelta(days=1)
    photo = jpeg_b64(size=(800, 600))
    mk = lambda **kw: field.submit(body(observed_at=t0, **kw), CREW)["report"]["id"]  # noqa: E731
    # H002: two approved "yes" the same day (keep the deeper) plus an approved "no".
    a = mk(water=True, depth_class="ankle", duration_class="lt1h", photo_b64=photo)
    b = mk(water=True, depth_class="waist", duration_class="1to3h", photo_b64=photo)
    c = mk(water=False)
    # H003: approved "no" only -> exported as flooded = no.
    d = mk(**at("H003"), water=False)
    # Not exported: a demo report (approved), a pending one, a rejected one.
    e = mk(**at("H004"), water=True, depth_class="knee", duration_class="gt3h", photo_b64=photo, is_demo=True)
    mk(**at("H005"), water=True, depth_class="knee", duration_class="gt3h", photo_b64=photo)
    f = mk(**at("H006"), water=False)
    for rid in (a, b, c, d, e):
        _approve(rid)
    field.review(f, field.ReviewIn(decision="reject", reviewer="Officer A", note="wrong spot"))

    s = ex.export(tmp_path)
    rows = list(csv.DictReader(open(tmp_path / "field_labels.csv")))
    by_loc = {r["location_id"]: r for r in rows}
    assert set(by_loc) == {"H002", "H003"}                       # demo, pending and rejected are not there
    assert by_loc["H002"]["flooded"] == "yes" and by_loc["H002"]["depth_cm"] == "90"
    assert by_loc["H002"]["source_url"] == f"field-report:{b}"
    assert by_loc["H003"]["flooded"] == "no" and by_loc["H003"]["strength"] == "field_verified"
    assert by_loc["H003"]["review_status"] == "approved by Officer A"
    assert s["label_rows"] == 2 and s["approved_non_demo_reports"] == 4
    assert s["not_exported"].get("approved_demo") == 1 and s["not_exported"].get("pending") == 1
    manifest = list(csv.DictReader(open(tmp_path / "photos" / "manifest.csv")))
    assert {m["class"] for m in manifest} == {"ankle", "waist"}  # the demo photo is not exported
    assert all((tmp_path / m["path"]).exists() for m in manifest)
    assert e not in {m["report_id"] for m in manifest}


# ---- the exact spot, pinned on the satellite map -----------------------------------------------------
def test_pin_is_stored_and_checked():
    with pytest.raises(ValidationError, match="pin_lat and pin_lon"):
        body(pin_lat=28.4362)
    with pytest.raises(ValidationError, match="outside Gurugram"):
        body(pin_lat=19.07, pin_lon=72.87)
    rep = field.submit(body(pin_lat=28.43611, pin_lon=77.01042), CREW)["report"]
    assert (rep["pin_lat"], rep["pin_lon"]) == (28.43611, 77.01042)


def test_new_place_uses_the_pin_when_approved(tmp_path):
    rep = field.submit(body(location_id=None, new_place_name="Pinned underpass", lat=28.4500, lon=76.9800,
                            pin_lat=28.4504, pin_lon=76.9807), CREW)["report"]
    out = field.review(rep["id"], field.ReviewIn(decision="approve", reviewer="Officer A", add_location=True))
    place = next(x for x in field.locations() if x["location_id"] == out["added_location"])
    assert (place["lat"], place["lon"]) == (28.4504, 76.9807)
    ex.export(tmp_path)
    row = next(csv.DictReader(open(tmp_path / "field_labels.csv")))
    assert "pinned_at=28.450400,76.980700" in row["evidence"]


def test_a_new_place_can_be_given_by_pin_alone():
    rep = field.submit(body(location_id=None, new_place_name="Pin only", lat=None, lon=None,
                            pin_lat=28.47, pin_lon=77.06), CREW)["report"]
    assert rep["lat"] is None and rep["pin_lat"] == 28.47
