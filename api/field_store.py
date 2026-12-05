"""Storage for field reports and their photos, behind one module.

FIELD_REPORTS_DB chooses the backend:
  unset or "postgres"  Postgres (DATABASE_URL, Neon): tables field_reports,
                       field_photos, field_places, created on first use
  "sqlite:<path>"      a local SQLite file, for development, demos and tests;
                       it never mixes with the live database

Photos are kept as bytes in field_photos under an unguessable token (the only
way to fetch one). To move them to MCG's object storage later, replace
put_photo() and get_photo(); nothing else needs to change.

No reporter names or phone numbers are stored: a report carries reporter_id only.
"""
import hashlib
import os
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from pipeline.config import ROOT

COLUMNS = [
    "id", "client_id", "created_at", "observed_at", "trigger", "location_id", "new_place_name", "lat", "lon",
    "gps_accuracy_m", "pin_lat", "pin_lon", "distance_to_spot_m", "distance_reason", "water", "depth_class", "depth_cm", "duration_class",
    "drains_blocked", "passable", "note", "photo_url", "photo_sha256", "photo_taken_at", "photo_lat", "photo_lon",
    "model_rain_1h_mm", "model_rain_3h_mm", "alert_level", "reporter_id", "zone", "is_demo", "lang", "status",
    "reviewed_by", "reviewed_at", "review_note",
]
BOOLS = {"water", "is_demo"}

PG_DDL = """
CREATE TABLE IF NOT EXISTS {s}.field_reports (
    id TEXT PRIMARY KEY, client_id TEXT UNIQUE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(), observed_at TIMESTAMPTZ NOT NULL,
    trigger TEXT NOT NULL CHECK (trigger IN ('rain_banner', 'daily_check', 'manual')),
    location_id TEXT, new_place_name TEXT, lat DOUBLE PRECISION, lon DOUBLE PRECISION,
    gps_accuracy_m REAL, distance_to_spot_m REAL, distance_reason TEXT,
    water BOOLEAN NOT NULL,
    depth_class TEXT CHECK (depth_class IN ('ankle', 'knee', 'waist', 'vehicles_stuck')), depth_cm REAL,
    duration_class TEXT CHECK (duration_class IN ('lt1h', '1to3h', 'gt3h', 'unknown')),
    drains_blocked TEXT CHECK (drains_blocked IN ('yes', 'no', 'cant_see')),
    passable TEXT CHECK (passable IN ('yes', 'slow', 'no')),
    note TEXT, photo_url TEXT, photo_sha256 TEXT, photo_taken_at TIMESTAMPTZ,
    photo_lat DOUBLE PRECISION, photo_lon DOUBLE PRECISION,
    model_rain_1h_mm REAL, model_rain_3h_mm REAL, alert_level TEXT,
    reporter_id TEXT NOT NULL, zone TEXT, is_demo BOOLEAN NOT NULL DEFAULT false, lang TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewed_by TEXT, reviewed_at TIMESTAMPTZ, review_note TEXT
);
CREATE INDEX IF NOT EXISTS field_reports_status ON {s}.field_reports (status, created_at DESC);
-- Added Dec 2026: the exact spot, pinned on the satellite map.
ALTER TABLE {s}.field_reports ADD COLUMN IF NOT EXISTS pin_lat DOUBLE PRECISION;
ALTER TABLE {s}.field_reports ADD COLUMN IF NOT EXISTS pin_lon DOUBLE PRECISION;
CREATE TABLE IF NOT EXISTS {s}.field_photos (
    token TEXT PRIMARY KEY, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    content_type TEXT NOT NULL, sha256 TEXT NOT NULL, bytes BYTEA NOT NULL
);
CREATE TABLE IF NOT EXISTS {s}.field_places (
    location_id TEXT PRIMARY KEY, name TEXT NOT NULL, lat DOUBLE PRECISION NOT NULL, lon DOUBLE PRECISION NOT NULL,
    from_report TEXT, added_by TEXT, added_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

SQLITE_DDL = """
CREATE TABLE IF NOT EXISTS field_reports (
    id TEXT PRIMARY KEY, client_id TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL, observed_at TEXT NOT NULL,
    trigger TEXT NOT NULL CHECK (trigger IN ('rain_banner', 'daily_check', 'manual')),
    location_id TEXT, new_place_name TEXT, lat REAL, lon REAL, gps_accuracy_m REAL, pin_lat REAL, pin_lon REAL,
    distance_to_spot_m REAL,
    distance_reason TEXT, water INTEGER NOT NULL,
    depth_class TEXT CHECK (depth_class IN ('ankle', 'knee', 'waist', 'vehicles_stuck')), depth_cm REAL,
    duration_class TEXT CHECK (duration_class IN ('lt1h', '1to3h', 'gt3h', 'unknown')),
    drains_blocked TEXT CHECK (drains_blocked IN ('yes', 'no', 'cant_see')),
    passable TEXT CHECK (passable IN ('yes', 'slow', 'no')),
    note TEXT, photo_url TEXT, photo_sha256 TEXT, photo_taken_at TEXT, photo_lat REAL, photo_lon REAL,
    model_rain_1h_mm REAL, model_rain_3h_mm REAL, alert_level TEXT, reporter_id TEXT NOT NULL, zone TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0, lang TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewed_by TEXT, reviewed_at TEXT, review_note TEXT
);
CREATE TABLE IF NOT EXISTS field_photos (token TEXT PRIMARY KEY, created_at TEXT NOT NULL, content_type TEXT NOT NULL,
    sha256 TEXT NOT NULL, bytes BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS field_places (location_id TEXT PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL,
    lon REAL NOT NULL, from_report TEXT, added_by TEXT, added_at TEXT NOT NULL);
"""


class NotConfigured(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


class Store:
    """One place for every read and write of field reports, photos and new places."""

    def __init__(self, spec: str | None = None):
        spec = spec if spec is not None else os.getenv("FIELD_REPORTS_DB", "").strip()
        self.kind = "sqlite" if spec.startswith("sqlite:") else "postgres"
        self._lock = threading.Lock()
        self._ready = False
        if self.kind == "sqlite":
            path = spec[len("sqlite:"):] or ":memory:"
            if path != ":memory:" and not Path(path).is_absolute():
                path = str(ROOT / path)
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._con = sqlite3.connect(path, check_same_thread=False)
            self._con.row_factory = sqlite3.Row
        else:
            from api import db
            if not db.configured():
                raise NotConfigured("Database not configured: add DATABASE_URL (Neon) to .env, "
                                    "or set FIELD_REPORTS_DB=sqlite:<path> for local use.")
            self._db = db
            self._schema = db._schema() or "public"

    # ---- low level ------------------------------------------------------------------
    def _t(self, name: str) -> str:
        return name if self.kind == "sqlite" else f"{self._schema}.{name}"

    def _exec(self, sql: str, params=(), fetch: str | None = None):
        if self.kind == "sqlite":
            with self._lock:
                cur = self._con.execute(sql.replace("%s", "?"), params)
                rows = cur.fetchall() if fetch else None
                self._con.commit()
            if fetch == "one":
                return dict(rows[0]) if rows else None
            return [dict(r) for r in rows] if fetch == "all" else None
        with self._db.connect() as con:
            cur = con.execute(sql, params)
            if fetch == "one":
                return cur.fetchone()
            if fetch == "all":
                return cur.fetchall()
            return None

    def init(self):
        if self._ready:
            return
        if self.kind == "sqlite":
            with self._lock:
                self._con.executescript(SQLITE_DDL)
                have = {r[1] for r in self._con.execute("PRAGMA table_info(field_reports)")}
                for col in ("pin_lat", "pin_lon"):
                    if col not in have:
                        self._con.execute(f"ALTER TABLE field_reports ADD COLUMN {col} REAL")
                self._con.commit()
        else:
            with self._db.connect() as con:
                for stmt in [s for s in PG_DDL.format(s=self._schema).split(";") if s.strip()]:
                    con.execute(stmt)
        self._ready = True

    def _row(self, r: dict | None) -> dict | None:
        if r is None:
            return None
        out = {k: _iso(r.get(k)) for k in COLUMNS}
        for k in BOOLS:
            out[k] = bool(out[k]) if out[k] is not None else None
        return out

    # ---- photos -----------------------------------------------------------------------
    def put_photo(self, jpeg: bytes) -> tuple[str, str]:
        """Store photo bytes; returns (unguessable token, sha256)."""
        self.init()
        token = secrets.token_urlsafe(24)
        sha = hashlib.sha256(jpeg).hexdigest()
        self._exec(f"INSERT INTO {self._t('field_photos')} (token, created_at, content_type, sha256, bytes) "
                   f"VALUES (%s, %s, %s, %s, %s)", (token, _now(), "image/jpeg", sha, jpeg))
        return token, sha

    def get_photo(self, token: str) -> bytes | None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,64}", token or ""):
            return None
        self.init()
        r = self._exec(f"SELECT bytes FROM {self._t('field_photos')} WHERE token = %s", (token,), fetch="one")
        return bytes(r["bytes"]) if r else None

    # ---- reports ------------------------------------------------------------------------
    def add_report(self, rec: dict) -> tuple[dict, bool]:
        """Insert a report. Returns (report, created). The same client_id twice returns the first (offline resend)."""
        self.init()
        old = self._exec(f"SELECT * FROM {self._t('field_reports')} WHERE client_id = %s", (rec["client_id"],), fetch="one")
        if old:
            return self._row(old), False
        rec = {**rec, "id": rec.get("id") or secrets.token_hex(8), "created_at": _now(), "status": "pending"}
        cols = [c for c in COLUMNS if c in rec]
        vals = [int(rec[c]) if (self.kind == "sqlite" and c in BOOLS and rec[c] is not None) else rec[c] for c in cols]
        self._exec(f"INSERT INTO {self._t('field_reports')} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})", vals)
        return self.get(rec["id"]), True

    def get(self, report_id: str) -> dict | None:
        self.init()
        return self._row(self._exec(f"SELECT * FROM {self._t('field_reports')} WHERE id = %s", (report_id,), fetch="one"))

    def list_reports(self, status: str | None = None, include_demo: bool = True, limit: int = 200) -> list[dict]:
        self.init()
        where, params = [], []
        if status:
            where.append("status = %s")
            params.append(status)
        if not include_demo:
            where.append("is_demo = %s")
            params.append(0 if self.kind == "sqlite" else False)
        sql = f"SELECT * FROM {self._t('field_reports')}" + (f" WHERE {' AND '.join(where)}" if where else "")
        sql += " ORDER BY created_at DESC LIMIT %s"
        return [self._row(r) for r in self._exec(sql, (*params, limit), fetch="all")]

    def review(self, report_id: str, decision: str, reviewer: str, note: str | None) -> dict | None:
        self.init()
        status = {"approve": "approved", "reject": "rejected"}[decision]
        self._exec(f"UPDATE {self._t('field_reports')} SET status = %s, reviewed_by = %s, reviewed_at = %s, review_note = %s "
                   f"WHERE id = %s AND status = 'pending'", (status, reviewer, _now(), note, report_id))
        return self.get(report_id)

    def approved_for_export(self) -> list[dict]:
        """Approved, non-demo reports only: the only ones that may reach the training data."""
        self.init()
        demo_false = 0 if self.kind == "sqlite" else False
        rows = self._exec(f"SELECT * FROM {self._t('field_reports')} WHERE status = 'approved' AND is_demo = %s "
                          f"ORDER BY observed_at", (demo_false,), fetch="all")
        return [self._row(r) for r in rows]

    def count(self) -> dict:
        self.init()
        rows = self._exec(f"SELECT status, is_demo, COUNT(*) AS n FROM {self._t('field_reports')} GROUP BY status, is_demo",
                          fetch="all")
        return {f"{r['status']}{'_demo' if r['is_demo'] else ''}": r["n"] for r in rows}

    def set_location(self, report_id: str, location_id: str):
        """After an approved new place is added to the places list, the report points at it."""
        self.init()
        self._exec(f"UPDATE {self._t('field_reports')} SET location_id = %s WHERE id = %s", (location_id, report_id))

    # ---- new places approved from the field ------------------------------------------------
    def add_place(self, location_id: str, name: str, lat: float, lon: float, from_report: str, added_by: str):
        self.init()
        self._exec(f"INSERT INTO {self._t('field_places')} (location_id, name, lat, lon, from_report, added_by, added_at) "
                   f"VALUES (%s, %s, %s, %s, %s, %s, %s)", (location_id, name, lat, lon, from_report, added_by, _now()))

    def places(self) -> list[dict]:
        self.init()
        return [dict(r) for r in self._exec(f"SELECT location_id, name, lat, lon, from_report FROM {self._t('field_places')}",
                                            fetch="all")]


_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def reset_for_tests(spec: str) -> Store:
    global _store
    _store = Store(spec)
    return _store
