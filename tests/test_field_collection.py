import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from pydantic import ValidationError

from api import auth, collection, collection_weather as weather, engine_live
from api.collection_sheet import INPUTS, csv_bytes
from api.collection_store import CollectionStore, Conflict, utc
from tests.test_engine_live import raw_answer

DAY = date(2026, 8, 23)
AT = datetime(2026, 8, 23, 8, tzinfo=timezone.utc)
OFFICER = {"username": "test-officer"}


def item(hour, status="flooded", hotspot=1, **extras):
    return collection.Inspection(hotspot_id=hotspot, status=status, observed_at=AT + timedelta(hours=hour),
                                 physically_inspected=status != "not_inspected", **extras)


def assert_history(db):
    tried = collection.create_observation(item(0, depth_cm=40, pumps_deployed=2), db, OFFICER)
    dry = collection.create_observation(item(1, "not_flooded"), db, OFFICER)
    unknown = collection.create_observation(item(2, "not_inspected", hotspot=2), db, OFFICER)
    assert [tried["training_target"], dry["training_target"], unknown["training_target"]] == [1, 0, None]
    edited = collection.edit_observation(tried["id"], 1, item(0, depth_cm=30), db, {"username": "test-admin"})
    assert edited["version"] == 2 and edited["officer"] == OFFICER["username"]
    assert [(r["actor"], r["snapshot"]["depth_cm"]) for r in db.audit(tried["id"])] == [
        ("test-officer", 40), ("test-admin", 30),
    ]
    with pytest.raises(Conflict):
        db.save([(item(0).record())], "test-admin", (tried["id"], 1))
    with pytest.raises(Conflict):
        db.save([item(3).record(), item(0).record()], "test-admin")
    assert len(db.observations()) == 3
    summary = collection.register(DAY, db)
    assert summary["summary"] == {"total": 155, "inspected": 1, "flooded": 1, "verified_non_flooded": 1, "pending": 154}
    assert len(summary["rows"][0]["reports"]) == 2
    assert collection.register(DAY, db, ward="1", zone="3", completion="inspected")["rows"][0]["hotspot_id"] == 1


def test_observations_are_audited_and_survive_reopening(tmp_path):
    spec = f"sqlite:{tmp_path / 'observations.sqlite'}"
    assert_history(CollectionStore(spec))
    reopened = CollectionStore(spec)
    assert len(reopened.observations()) == 3
    assert len(reopened.audit(reopened.observations()[0]["id"])) == 2


def test_postgres_transactions(ops_db):
    db = CollectionStore("postgres")
    assert_history(db)
    assert_demo_isolation(db)


def test_collection_permissions_for_officials_and_demo():
    for role in ("officer", "admin", "viewer", "crew"):
        user = auth.public_user({"username": "test-user", "role": role, "zone": None})
        if role in ("officer", "admin"):
            assert collection.collection_user(user) == user
        else:
            with pytest.raises(HTTPException) as error:
                collection.collection_user(user)
            assert error.value.status_code == 403
    for user, code in ((None, 401), ({"demo": True, "role": "viewer", "permissions": [collection.PERMISSION], "demo_workspace": "practice"}, 403),
                       ({"demo": True, "permissions": ["collection:demo"]}, 401)):
        with pytest.raises(HTTPException) as error:
            collection.collection_user(user)
        assert error.value.status_code == code
    demo = {"demo": True, "permissions": ["collection:demo"], "demo_workspace": "practice"}
    assert collection.collection_user(demo) == demo
    with pytest.raises(ValidationError):
        collection.Inspection(hotspot_id=1, observed_at=AT, status="not_flooded", physically_inspected=False)
    with pytest.raises(ValidationError):
        item(0, hotspot=999)
    with pytest.raises(ValidationError):
        item(0, depth_cm=-1)


def assert_demo_isolation(official):
    before = official.observations()
    demo = official.for_demo("session-one")
    other = official.for_demo("session-two")
    rec = demo.save([(item(0, depth_cm=25).record()[0], b"test photo")], auth.DEMO_USERNAME)[0]
    duplicate_time = other.save([item(0, "not_flooded").record()], auth.DEMO_USERNAME)[0]
    assert rec["is_demo"] and rec["id"] != duplicate_time["id"]
    assert demo.photo(rec["photo_id"]) == b"test photo"
    assert demo.audit(rec["id"])[0]["snapshot"]["is_demo"]
    for db in (official, other):
        assert db.audit(rec["id"]) == []
        assert db.photo(rec["photo_id"]) is None
        with pytest.raises(Conflict):
            db.save([item(0).record()], "someone-else", (rec["id"], 1))
    assert official.observations() == before
    assert demo.observations()[0]["id"] == rec["id"]
    assert official.for_demo("session-one").observations() == demo.observations()
    assert collection.readiness(demo)["positive"] == 1 and collection.readiness(other)["negative"] == 1
    samples = list(csv.DictReader(io.StringIO(collection.training(demo).body.decode("utf-8-sig"))))
    assert [(r["observation_id"], r["is_demo"], r["target"]) for r in samples] == [(rec["id"], "True", "1")]


def test_demo_isolated_and_demo_sheet_is_rejected_by_official_import(tmp_path, monkeypatch):
    official = CollectionStore(f"sqlite:{tmp_path / 'collection.sqlite'}")
    monkeypatch.setattr(collection, "store", lambda: official)
    assert_demo_isolation(official)
    user = {"demo": True, "permissions": ["collection:demo"], "demo_workspace": "reopened-demo"}
    demo = collection.database(collection.collection_user(user))
    assert demo.demo and not collection.database(OFFICER).demo
    sheet = collection.sheet(DAY, demo, format="xlsx")
    assert "agrim-demo-monitoring" in sheet.headers["Content-Disposition"]
    workbook = load_workbook(io.BytesIO(sheet.body))
    extra = workbook["More inspections"]
    extra["A2"], extra["B2"], extra["C2"], extra["D2"] = 1, "not_flooded", "2026-08-23 18:00", "yes"
    output = io.BytesIO()
    workbook.save(output)
    assert collection.import_sheet(output.getvalue(), "xlsx", demo, auth.DEMO_USERNAME)["imported"] == 1
    with pytest.raises(HTTPException, match="Practice sheets"):
        collection.import_sheet(output.getvalue(), "xlsx", official, "officer")
    assert official.observations() == []


def test_weather_and_forecasts_are_cut_at_issue_time(monkeypatch):
    db = CollectionStore("sqlite::memory:")
    issued = AT - timedelta(hours=2)
    monkeypatch.setattr(engine_live, "stored", lambda: {"fetched_at": issued.isoformat(), "host": "test",
                                                        "data": raw_answer({"2026-08-23T08:00Z": 12.0})})
    assert weather.archive_saved_forecast(db) == 48
    prior = collection.evidence(1, AT, db)
    assert prior["hotspot"]["static"]["vegetation_pct_250m"] is not None
    assert prior["weather"]["imerg"]["rain"]["rain_168h_mm"] is not None
    assert prior["weather"]["imerg"]["source"] != prior["weather"]["era5"]["source"]
    assert prior["advance_forecast"]["previous_warning"] is None
    assert prior["advance_forecast"]["models"]["ecmwf_ifs"]["forecast_rain_1h_mm"] == 12.0
    assert "risk_score" not in prior["advance_forecast"]["models"]["ecmwf_ifs"]
    first = collection.create_observation(item(0, waterlogging_start=AT - timedelta(hours=1, minutes=50)), db, OFFICER)
    later = collection.create_observation(item(1, "not_flooded"), db, OFFICER)
    collection.create_observation(item(2, "not_inspected"), db, OFFICER)
    details = collection.observation_evidence(first["id"], db)
    assert details["advance_forecast"]["issued_at"] == utc(issued)
    assert details["advance_forecast"]["models"]["ecmwf_ifs"]["risk_score"] is not None
    assert details["retrospective_score"]["source"] == "Agrim historical IMERG replay"
    # A run retrieved after this onset could not have predicted the event.
    late = collection.edit_observation(first["id"], 1, item(0, waterlogging_start=issued - timedelta(minutes=1)), db, OFFICER)
    assert collection.observation_evidence(late["id"], db)["advance_forecast"] is None
    assert collection.observation_evidence(later["id"], db)["advance_forecast"] is not None
    export = csv.DictReader(io.StringIO(collection.training(db).body.decode("utf-8-sig")))
    rows = list(export)
    assert [r["target"] for r in rows] == ["1", "0", ""]
    assert rows[0]["advance_issued_at"] == "" and rows[0]["retrospective_replay_risk_score"] != ""
    assert collection.readiness(db)["verified"] == 2
    missing = collection.evidence(1, datetime(2000, 8, 1, tzinfo=timezone.utc), db)
    assert all(v is None for v in missing["weather"]["imerg"]["rain"].values())


def test_excel_and_csv_imports_are_atomic_and_ignore_automatic_cells():
    db = CollectionStore("sqlite::memory:")
    generated = collection.sheet(DAY, db, format="xlsx")
    book = load_workbook(io.BytesIO(generated.body))
    primary = book["Daily Register"]
    keys = {c.value: c.column for c in primary[1]}
    assert primary.max_row == 156 and primary.cell(2, keys["status"]).value is None
    assert primary.cell(2, keys["elevation_m"]).value > 0
    assert primary.cell(2, keys["elevation_m"]).protection.locked
    assert not primary.cell(2, keys["status"]).protection.locked
    from openpyxl.utils import get_column_letter
    assert primary.column_dimensions[get_column_letter(keys["replay_risk_score"])].hidden
    columns = {"status": "Flooded", "observed_at": "2026-08-23 13:20", "physically_inspected": "yes", "depth_cm": 20.5}
    for key, value in columns.items():
        primary.cell(2, keys[key], value)
    primary.cell(2, keys["elevation_m"], 999.0)
    extra = book["More inspections"]
    extra["A2"] = 1
    extra["B2"] = "Not flooded"
    extra["C2"] = "2026-08-23 18:00"
    extra["D2"] = "yes"
    out = io.BytesIO()
    book.save(out)
    assert collection.import_sheet(out.getvalue(), "xlsx", db, "test-officer") == {"imported": 2}
    unknown = dict(hotspot_id=2, observed_at="2026-08-23 18:00", physically_inspected="no", status="not_inspected")
    invalid = dict(hotspot_id=3, observed_at="2026-08-23 18:00", physically_inspected="yes", status="flooded", depth_cm="10 inches")
    repeated = dict(unknown, hotspot_id=1, physically_inspected="yes", status="not_flooded")
    for rows, code in (([unknown, unknown], 422), ([unknown, invalid], 422), ([unknown, repeated], 409)):
        with pytest.raises(HTTPException) as error:
            collection.import_sheet(csv_bytes(rows, INPUTS), "csv", db, "test-admin")
        assert error.value.status_code == code
        assert len(db.observations()) == 2
    assert collection.import_sheet(csv_bytes([unknown], INPUTS), "csv", db, "test-admin") == {"imported": 1}
    assert weather.catalog()[1]["static"]["elevation_m"] != 999


def test_imerg_publication_gaps_stay_null_and_backfill_raises_coverage():
    db = CollectionStore("sqlite::memory:")
    valid = datetime(2000, 9, 1, 2, tzinfo=timezone.utc)
    cell = weather.grid("imerg")[0][1]
    last = valid - timedelta(hours=1)
    def half(when, rate, quality="provisional"):
        return {"properties": {"cell": cell, "time_ms": when.timestamp() * 1000, "precipitation": rate, "quality": quality}}
    first = half(last, 0)
    final = half(last + timedelta(minutes=30), 5)
    assert not weather.aggregate_imerg([first])
    db.put_weather(weather.aggregate_imerg([first, final]))
    evidence = collection.evidence(1, valid, db)["weather"]["imerg"]
    assert evidence["rain"]["rain_1h_mm"] == 2.5 and evidence["rain"]["rain_3h_mm"] is None
    permanent = [half(last, 6, "permanent"), half(last + timedelta(minutes=30), 6, "permanent")]
    db.put_weather(weather.aggregate_imerg(permanent))
    db.put_weather(weather.aggregate_imerg([first, final]))
    assert collection.evidence(1, valid, db)["weather"]["imerg"]["rain"]["rain_1h_mm"] == 6
