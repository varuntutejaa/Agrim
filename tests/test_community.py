"""Community reports (api/community.py). All posts, names and numbers here are SYNTHETIC
test inputs in a throwaway SQLite file; nothing touches the live database."""
import base64
import io

import pytest
from fastapi import HTTPException
from PIL import Image
from starlette.requests import Request

from api import auth, community, field_store

HHC = (28.436014, 77.010327)


def jpeg_b64(with_exif=True):
    im = Image.new("RGB", (1200, 900), (90, 120, 160))
    buf = io.BytesIO()
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = "TestCam"
        im.save(buf, "JPEG", exif=exif.tobytes())
    else:
        im.save(buf, "JPEG")
    return base64.b64encode(buf.getvalue()).decode()


@pytest.fixture(autouse=True)
def stores(tmp_path):
    spec = f"sqlite:{tmp_path / 'community.sqlite'}"
    field_store.reset_for_tests(spec)
    yield community.reset_for_tests(spec)


def req(ip="10.1.1.1"):
    return Request({"type": "http", "client": (ip, 1), "headers": []})


def post(ip="10.1.1.1", user=None, **kw):
    base = dict(client_id=f"test-{len(kw)}-{ip.replace('.', '')}-{kw.get('note', 'n')[:3]}", contact_name="Test Resident",
                contact_phone="98765 43210", show_name=False, consent=True, lat=HHC[0], lon=HHC[1], accuracy_m=12,
                location_source="gps", place_name="Hero Honda Chowk", kind="waterlogging", depth="knee",
                note="Knee-deep water at the underpass", photo_b64=jpeg_b64())
    base.update(kw)
    return community.create_post(community.PostIn(**base), req(ip), user=user)


def test_public_feed_never_shows_contact_details():
    out = post()
    assert out["created"] and out["post"]["display_name"] == "Resident" and out["post"]["verified"] is False
    feed = community.list_posts()["posts"]
    assert len(feed) == 1
    assert "contact_phone" not in feed[0] and "contact_name" not in feed[0]
    assert "98765" not in str(feed) and "Test Resident" not in str(feed)


def test_name_shown_only_when_asked_and_first_name_only():
    out = post(show_name=True, client_id="test-show-name-1")
    assert out["post"]["display_name"] == "Test"


def test_photo_is_stored_without_exif():
    out = post()
    token = out["post"]["photo_url"].rsplit("/", 1)[-1]
    data = field_store.store().get_photo(token)
    assert data and not Image.open(io.BytesIO(data)).getexif()


def test_input_rules():
    with pytest.raises(Exception):
        post(contact_phone="12345", client_id="test-bad-phone-1")
    with pytest.raises(Exception):
        post(note="call me on 9876543210 now", client_id="test-phone-note-1")
    with pytest.raises(Exception):
        post(contact_name="R2D2", client_id="test-digit-name-1")
    with pytest.raises(HTTPException) as e:
        post(consent=False, client_id="test-no-consent-1")
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        post(lat=19.07, lon=72.87, client_id="test-mumbai-0001")
    assert e.value.status_code == 422


def test_resend_is_not_a_duplicate_and_rate_limit(monkeypatch):
    a, b = post(client_id="test-same-0001"), post(client_id="test-same-0001")
    assert a["created"] and not b["created"] and a["post"]["id"] == b["post"]["id"]
    monkeypatch.setenv("COMMUNITY_PER_HOUR", "3")
    community._rate.clear()
    post(ip="10.9.9.9", client_id="test-rate-0001")
    post(ip="10.9.9.9", client_id="test-rate-0002")
    post(ip="10.9.9.9", client_id="test-rate-0003")
    with pytest.raises(HTTPException) as e:
        post(ip="10.9.9.9", client_id="test-rate-0004")
    assert e.value.status_code == 429


def test_staff_see_contacts_and_can_hide_posts():
    out = post(client_id="test-staff-0001")
    officer = auth.public_user({"username": "t-officer", "role": "officer", "zone": None})
    viewer = auth.public_user({"username": "t-viewer", "role": "viewer", "zone": None})
    crew = auth.public_user({"username": "t-crew", "role": "crew", "zone": None})
    staff = community.staff_posts(user=auth.require("field:read")(viewer))["posts"]
    assert staff[0]["contact_phone"] == "9876543210"
    with pytest.raises(HTTPException):
        auth.require("field:read")(crew)
    with pytest.raises(HTTPException):
        auth.require("field:review")(viewer)
    community.moderate(out["post"]["id"], "hide", user=auth.require("field:review")(officer))
    assert community.list_posts()["posts"] == []
    assert community.staff_posts(user=viewer)["posts"][0]["status"] == "hidden"


def test_desk_can_verify_leave_and_reopen():
    pid = post(client_id="test-review-0001")["post"]["id"]
    officer = auth.public_user({"username": "t-officer", "role": "officer", "zone": None})
    assert community.list_posts()["posts"][0]["verified"] is False
    r = community.moderate(pid, "verify", user=officer)["post"]
    assert r["review"] == "verified" and r["reviewed_by"] == "t-officer" and r["reviewed_at"]
    pub = community.list_posts()["posts"][0]
    assert pub["verified"] is True and pub["verified_at"] and "reviewed_by" not in pub
    community.moderate(pid, "leave", user=officer)
    pub = community.list_posts()["posts"][0]
    assert pub["verified"] is False and pub["status"] == "visible"      # left: still public, unverified
    r = community.moderate(pid, "reopen", user=officer)["post"]
    assert r["review"] is None and r["reviewed_by"] is None


def test_demo_can_verify_and_leave_but_not_hide_or_see_contacts():
    pid = post(client_id="test-demo-0001")["post"]["id"]
    demo = auth.public_user({"username": auth.DEMO_USERNAME, "role": "viewer", "zone": None})
    crew = auth.public_user({"username": "t-crew", "role": "crew", "zone": None})
    seen = community.staff_posts(user=demo)["posts"][0]
    assert "contact_phone" not in seen and "contact_name" not in seen and "98765" not in str(seen)
    community.moderate(pid, "verify", user=demo)
    assert community.list_posts()["posts"][0]["verified"] is True
    assert community.staff_posts(user=demo)["posts"][0]["reviewed_by"] == auth.DEMO_USERNAME
    community.moderate(pid, "leave", user=demo)
    assert community.staff_posts(user=demo)["posts"][0]["review"] == "left"
    for action in ("hide", "unhide"):
        with pytest.raises(HTTPException) as e:
            community.moderate(pid, action, user=demo)
        assert e.value.status_code == 403
    for who in (crew, None):
        with pytest.raises(HTTPException):
            community.moderate(pid, "verify", user=who)
        with pytest.raises(HTTPException):
            community.staff_posts(user=who)


def test_staff_post_as_mcg_tagged_preset_and_verified(monkeypatch):
    monkeypatch.setenv("MCG_CONTACT_PHONE", "1800-000-0000")
    officer = auth.public_user({"username": "t-officer", "role": "officer", "zone": None})
    out = post(client_id="test-mcg-0001", user=officer, contact_name="Someone Else", show_name=True)
    pub = out["post"]
    assert pub["source"] == "mcg" and pub["display_name"] == "MCG" and pub["verified"] is True and pub["verified_at"]
    assert "contact_phone" not in pub and "1800" not in str(community.list_posts())
    staff = community.staff_posts(user=officer)["posts"][0]
    assert staff["contact_name"] == community.MCG_NAME and staff["contact_phone"] == "1800-000-0000"
    assert staff["posted_by"] == "t-officer" and staff["review"] == "verified" and staff["reviewed_by"] == "t-officer"
    assert community.mcg_contact_view(user=officer) == {"name": community.MCG_NAME, "phone": "1800-000-0000"}
    # Residents, and staff without the review permission, post as residents.
    crew = auth.public_user({"username": "t-crew", "role": "crew", "zone": None})
    for who, cid in ((None, "test-mcg-0002"), (crew, "test-mcg-0003")):
        p = post(client_id=cid, user=who)["post"]
        assert p["source"] == "resident" and p["verified"] is False and p["display_name"] == "Resident"
    with pytest.raises(HTTPException):
        community.mcg_contact_view(user=crew)
    monkeypatch.delenv("MCG_CONTACT_PHONE")
    assert community.mcg_contact() == {"name": "MCG Gurugram", "phone": "1800-180-1817"}


def test_mcg_posts_skip_the_hourly_limit(monkeypatch):
    monkeypatch.setenv("COMMUNITY_PER_HOUR", "1")
    officer = auth.public_user({"username": "t-officer", "role": "officer", "zone": None})
    for i in range(3):
        assert post(client_id=f"test-mcg-lim-{i}", user=officer)["post"]["source"] == "mcg"


def test_review_columns_added_to_an_older_table(tmp_path):
    import sqlite3
    path = tmp_path / "old.sqlite"
    con = sqlite3.connect(path)
    con.execute(community.DDL.format(t="community_posts"))       # the first release's table, without review columns
    con.commit(); con.close()
    field_store.reset_for_tests(f"sqlite:{path}")
    st = community.reset_for_tests(f"sqlite:{path}")
    st.init()
    have = {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(community_posts)")}
    assert set(community.REVIEW_COLS + community.SOURCE_COLS) <= have


def test_reports_accepted_anywhere_in_gurugram_district():
    out = post(lat=28.3014, lon=76.7500, place_name="Pataudi", client_id="test-pataudi-0001")   # far west of the district
    assert out["created"]
