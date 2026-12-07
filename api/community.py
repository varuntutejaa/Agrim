"""Community reports: residents report waterlogging with a photo, a note and the exact place.

POST /community/posts                    anyone; a photo is required; posted at once, marked
                                         "unverified resident report". Signed in with
                                         'community:review', it is MCG's own post: tagged MCG,
                                         filed under MCG's preset name and phone, verified at once
GET  /community/mcg-contact              that preset name and phone ('community:review')
GET  /community/posts                    the public feed, newest first: never any contact details
GET  /community/posts/staff              the same with review state, for MCG staff ('field:read' or
                                         'community:review'); contact details only with 'field:read'
POST /community/posts/{id}/hide|unhide   MCG staff ('field:review'): abuse, a wrong place, a duplicate
POST /community/posts/{id}/verify|leave|reopen
                                         MCG staff ('community:review', which the demo account has), from the desk: "verify" after
                                         checking it (the public feed then says verified); "leave"
                                         keeps it as an unverified report and takes it off the desk's
                                         to-review list; "reopen" undoes either

Privacy: a name and (optionally) a phone number are asked so MCG can follow up. The phone
number is never shown publicly, and the name only if the person ticks "show my name"
(otherwise "Resident"). Notes may not contain phone numbers. Photos are re-encoded
without EXIF, so no hidden location travels with them; the place shown is the one the
person chose (live GPS, a search, a pin on the map, or the photo's own GPS).
Posts never reach the training data: pipeline/export_field_reports.py reads field
reports only, and only after an officer approves them.
Limit: COMMUNITY_PER_HOUR posts per address per hour.
"""
import os
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from api import auth, field_store
from api.field import REGION, process_photo

PHONE_IN_TEXT = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}")
MOBILE = re.compile(r"^(?:\+?91[\s-]?)?[6-9]\d{9}$")

DDL = """
CREATE TABLE IF NOT EXISTS {t} (
    id TEXT PRIMARY KEY,
    client_id TEXT UNIQUE,
    created_at TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    accuracy_m REAL,
    location_source TEXT NOT NULL,
    place_name TEXT,
    kind TEXT NOT NULL,
    depth TEXT,
    note TEXT NOT NULL,
    photo_token TEXT NOT NULL,
    photo_sha256 TEXT NOT NULL,
    display_name TEXT,
    contact_name TEXT NOT NULL,
    contact_phone TEXT,
    status TEXT NOT NULL DEFAULT 'visible',
    moderated_by TEXT,
    moderated_at TEXT
)
"""
# Added after the first release; init() adds them to an older table.
REVIEW_COLS = ("review", "reviewed_by", "reviewed_at")   # review: NULL (new), 'verified' or 'left'
SOURCE_COLS = ("source", "posted_by")                    # source: NULL/'resident', or 'mcg' (posted by signed-in staff)

PUBLIC = ("id", "created_at", "lat", "lon", "accuracy_m", "location_source", "place_name", "kind", "depth", "note",
          "display_name", "status")

# Reports posted by signed-in MCG staff carry MCG's preset contact, not a person's: MCG's
# toll-free citizen helpline, as published for MCG complaints (MCG_CONTACT_NAME and
# MCG_CONTACT_PHONE override them). Like every contact, it is never shown publicly.
MCG_NAME = "MCG Gurugram"
MCG_PHONE = "1800-180-1817"


def mcg_contact() -> dict:
    return {"name": os.getenv("MCG_CONTACT_NAME", "").strip() or MCG_NAME,
            "phone": os.getenv("MCG_CONTACT_PHONE", "").strip() or MCG_PHONE}


class CommunityStore(field_store.Store):
    """Community posts, in the field-report database (photos share its photo table)."""

    def init(self):
        if self._ready:
            return
        super().init()                                   # field tables, including photos
        t = self._t("community_posts")
        stmt = DDL.format(t=t)
        if self.kind == "sqlite":
            with self._lock:
                self._con.execute(stmt)
                have = {r[1] for r in self._con.execute("PRAGMA table_info(community_posts)")}
                for col in REVIEW_COLS + SOURCE_COLS:
                    if col not in have:
                        self._con.execute(f"ALTER TABLE community_posts ADD COLUMN {col} TEXT")
                self._con.commit()
        else:
            with self._db.connect() as con:
                con.execute(stmt)
                for col in REVIEW_COLS + SOURCE_COLS:
                    con.execute(f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS {col} TEXT")

    def add(self, row: dict) -> tuple[dict, bool]:
        self.init()
        old = self._exec(f"SELECT * FROM {self._t('community_posts')} WHERE client_id = %s", (row["client_id"],), fetch="one")
        if old:
            return dict(old), False
        cols = list(row)
        self._exec(f"INSERT INTO {self._t('community_posts')} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                   tuple(row[c] for c in cols))
        return dict(self._exec(f"SELECT * FROM {self._t('community_posts')} WHERE id = %s", (row["id"],), fetch="one")), True

    def posts(self, since: str, limit: int, include_hidden: bool) -> list[dict]:
        self.init()
        hidden = "" if include_hidden else "AND status = 'visible'"
        return [dict(r) for r in self._exec(
            f"SELECT * FROM {self._t('community_posts')} WHERE created_at >= %s {hidden} ORDER BY created_at DESC LIMIT %s",
            (since, limit), fetch="all")]

    def moderate(self, post_id: str, status: str, by: str) -> dict | None:
        self.init()
        self._exec(f"UPDATE {self._t('community_posts')} SET status = %s, moderated_by = %s, moderated_at = %s WHERE id = %s",
                   (status, by, field_store._now(), post_id))
        r = self._exec(f"SELECT * FROM {self._t('community_posts')} WHERE id = %s", (post_id,), fetch="one")
        return dict(r) if r else None

    def review(self, post_id: str, review: str | None, by: str) -> dict | None:
        self.init()
        self._exec(f"UPDATE {self._t('community_posts')} SET review = %s, reviewed_by = %s, reviewed_at = %s WHERE id = %s",
                   (review, by if review else None, field_store._now() if review else None, post_id))
        r = self._exec(f"SELECT * FROM {self._t('community_posts')} WHERE id = %s", (post_id,), fetch="one")
        return dict(r) if r else None


_store: CommunityStore | None = None


def store() -> CommunityStore:
    global _store
    if _store is None:
        try:
            _store = CommunityStore()
        except field_store.NotConfigured as e:
            raise HTTPException(503, str(e))
    return _store


def reset_for_tests(spec: str) -> CommunityStore:
    global _store
    _store = CommunityStore(spec)
    _rate.clear()
    return _store


def public(r: dict) -> dict:
    out = {k: r.get(k) for k in PUBLIC}
    out["source"] = "mcg" if r.get("source") == "mcg" else "resident"
    out["display_name"] = "MCG" if out["source"] == "mcg" else (r.get("display_name") or "Resident")
    out["photo_url"] = f"/field-photos/{r['photo_token']}"
    # Verified once MCG staff have checked it and said so on the desk (MCG's own posts start verified).
    out["verified"] = r.get("review") == "verified"
    out["verified_at"] = r.get("reviewed_at") if out["verified"] else None
    return out


def staff_view(r: dict) -> dict:
    return {**public(r), "contact_name": r.get("contact_name"), "contact_phone": r.get("contact_phone"),
            "moderated_by": r.get("moderated_by"), "moderated_at": r.get("moderated_at"), "posted_by": r.get("posted_by"),
            "review": r.get("review"), "reviewed_by": r.get("reviewed_by"), "reviewed_at": r.get("reviewed_at")}


# ---- input ---------------------------------------------------------------------------------------

class PostIn(BaseModel):
    client_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    contact_name: str = Field(min_length=2, max_length=60)
    contact_phone: str | None = Field(default=None, max_length=16)
    show_name: bool = False
    consent: bool
    lat: float
    lon: float
    accuracy_m: float | None = Field(default=None, ge=0, le=5000)
    location_source: Literal["gps", "search", "map", "photo"]
    place_name: str | None = Field(default=None, max_length=160)
    kind: Literal["waterlogging", "drain_blocked", "road_blocked", "other"]
    depth: Literal["ankle", "knee", "waist", "vehicles_stuck"] | None = None
    note: str = Field(min_length=5, max_length=500)
    photo_b64: str = Field(min_length=100)

    @field_validator("contact_name")
    @classmethod
    def _name(cls, v):
        v = " ".join(v.split())
        if re.search(r"\d", v):
            raise ValueError("name: letters only, please")
        return v

    @field_validator("contact_phone")
    @classmethod
    def _phone(cls, v):
        if v is None or not v.strip():
            return None
        v = re.sub(r"[\s-]", "", v)
        if not MOBILE.match(v):
            raise ValueError("phone: a 10-digit Indian mobile number")
        return v[-10:]

    @field_validator("note", "place_name")
    @classmethod
    def _no_numbers(cls, v):
        if v and PHONE_IN_TEXT.search(v):
            raise ValueError("please don't put phone numbers in the note or the place; use the phone field (kept private)")
        return " ".join(v.split()) if v else v


# ---- limits ---------------------------------------------------------------------------------------

_rate: dict[str, deque] = defaultdict(deque)


def _allowed(ip: str) -> bool:
    q, now = _rate[ip], time.monotonic()
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= int(os.getenv("COMMUNITY_PER_HOUR", "5")):
        return False
    q.append(now)
    return True


# ---- routes -----------------------------------------------------------------------------------------

router = APIRouter(prefix="/community")


@router.get("/mcg-contact")
def mcg_contact_view(user: dict | None = Depends(auth.optional_user)):
    """The preset name and phone a staff member's post is filed under (shown on their report form)."""
    auth.check(user, "community:review")
    return mcg_contact()


@router.post("/posts")
def create_post(body: PostIn, request: Request, user: dict | None = Depends(auth.optional_user)):
    # Signed-in staff who may verify reports post as MCG: tagged MCG, MCG's preset contact, verified.
    mcg = "community:review" in (user or {}).get("permissions", [])
    if not body.consent:
        raise HTTPException(422, "Please agree that your photo, note and place are posted publicly.")
    s, w, n, e = REGION
    if not (s <= body.lat <= n and w <= body.lon <= e):
        raise HTTPException(422, "That place is outside Gurugram and its surroundings.")
    if not mcg and not _allowed(request.client.host if request.client else "-"):
        raise HTTPException(429, "You've posted several reports in the last hour. Please try again later.")
    jpeg = process_photo(body.photo_b64)
    st = store()
    token, sha = st.put_photo(jpeg)
    row = {
        "id": uuid.uuid4().hex[:16], "client_id": body.client_id, "created_at": field_store._now(),
        "lat": round(body.lat, 6), "lon": round(body.lon, 6), "accuracy_m": body.accuracy_m,
        "location_source": body.location_source, "place_name": body.place_name, "kind": body.kind, "depth": body.depth,
        "note": body.note, "photo_token": token, "photo_sha256": sha,
        "display_name": body.contact_name.split()[0] if body.show_name else None,
        "contact_name": body.contact_name, "contact_phone": body.contact_phone, "status": "visible",
        "source": "resident",
    }
    if mcg:
        c, now = mcg_contact(), field_store._now()
        row.update(display_name="MCG", contact_name=c["name"], contact_phone=c["phone"], source="mcg",
                   posted_by=user["username"], review="verified", reviewed_by=user["username"], reviewed_at=now)
    saved, created = st.add(row)
    return {"post": public(saved), "created": created}


def _since(hours: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")


@router.get("/posts")
def list_posts(hours: int = 168, limit: int = 50):
    hours, limit = max(1, min(hours, 24 * 30)), max(1, min(limit, 200))
    return {"posts": [public(r) for r in store().posts(_since(hours), limit, include_hidden=False)],
            "note": ("Reports from residents (unverified unless MCG staff mark them verified) and from MCG staff "
                     "(source 'mcg', verified). MCG staff can hide wrong or abusive posts.")}


def review_view(r: dict) -> dict:
    """The desk's view without contact details (accounts that may review but not read field reports)."""
    return {**public(r), "review": r.get("review"), "reviewed_by": r.get("reviewed_by"), "reviewed_at": r.get("reviewed_at"),
            "posted_by": r.get("posted_by")}


@router.get("/posts/staff")
def staff_posts(hours: int = 168, limit: int = 100, user: dict | None = Depends(auth.optional_user)):
    if "field:read" not in (user or {}).get("permissions", []):
        auth.check(user, "community:review")
    view = staff_view if "field:read" in user["permissions"] else review_view
    hours, limit = max(1, min(hours, 24 * 30)), max(1, min(limit, 300))
    return {"posts": [view(r) for r in store().posts(_since(hours), limit, include_hidden=True)]}


@router.post("/posts/{post_id}/{action}")
def moderate(post_id: str, action: Literal["hide", "unhide", "verify", "leave", "reopen"],
             user: dict | None = Depends(auth.optional_user)):
    auth.check(user, "field:review" if action in ("hide", "unhide") else "community:review")
    if action in ("hide", "unhide"):
        r = store().moderate(post_id, "hidden" if action == "hide" else "visible", user["username"])
    else:
        r = store().review(post_id, {"verify": "verified", "leave": "left", "reopen": None}[action], user["username"])
    if r is None:
        raise HTTPException(404, "No such post.")
    return {"post": staff_view(r)}
