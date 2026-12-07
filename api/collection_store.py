"""Private field inspections, immutable revisions, and timestamped weather archives."""
import gzip
import hashlib
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from copy import copy
from datetime import datetime, timezone
from functools import lru_cache

from api.field_store import Store

DDL = """
CREATE TABLE IF NOT EXISTS {p}ground_observation (
    id TEXT PRIMARY KEY, hotspot_id INTEGER NOT NULL, observed_at TEXT NOT NULL,
    submitted_at TEXT NOT NULL, officer TEXT NOT NULL, version INTEGER NOT NULL,
    body TEXT NOT NULL, photo_id TEXT,
    UNIQUE (hotspot_id, observed_at)
);
CREATE INDEX IF NOT EXISTS ground_observation_time ON {p}ground_observation (observed_at);
CREATE TABLE IF NOT EXISTS {p}ground_revision (
    observation_id TEXT NOT NULL, version INTEGER NOT NULL, actor TEXT NOT NULL, saved_at TEXT NOT NULL,
    snapshot TEXT NOT NULL, PRIMARY KEY (observation_id, version)
);
CREATE TABLE IF NOT EXISTS {p}ground_photo (
    id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, bytes {binary} NOT NULL
);
CREATE TABLE IF NOT EXISTS {p}ground_forecast (
    issued_at TEXT PRIMARY KEY, valid_from TEXT NOT NULL, valid_until TEXT NOT NULL, body {binary} NOT NULL
);
CREATE TABLE IF NOT EXISTS {p}ground_weather_hour (
    source TEXT NOT NULL, cell TEXT NOT NULL, hour TEXT NOT NULL, fetched_at TEXT NOT NULL,
    rainfall_mm DOUBLE PRECISION, soil_moisture DOUBLE PRECISION, peak_rate DOUBLE PRECISION, quality TEXT NOT NULL,
    PRIMARY KEY (source, cell, hour)
);
CREATE TABLE IF NOT EXISTS {p}ground_backfill (
    day TEXT PRIMARY KEY, checked_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS {p}ground_demo_observation (
    workspace TEXT NOT NULL, id TEXT PRIMARY KEY, hotspot_id INTEGER NOT NULL, observed_at TEXT NOT NULL,
    submitted_at TEXT NOT NULL, officer TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL, photo_id TEXT,
    UNIQUE (workspace, hotspot_id, observed_at)
);
CREATE INDEX IF NOT EXISTS ground_demo_observation_time ON {p}ground_demo_observation (workspace, observed_at);
CREATE TABLE IF NOT EXISTS {p}ground_demo_revision (
    workspace TEXT NOT NULL, observation_id TEXT NOT NULL, version INTEGER NOT NULL, actor TEXT NOT NULL,
    saved_at TEXT NOT NULL, snapshot TEXT NOT NULL, PRIMARY KEY (workspace, observation_id, version)
);
CREATE TABLE IF NOT EXISTS {p}ground_demo_photo (
    workspace TEXT NOT NULL, id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, bytes {binary} NOT NULL
);
"""


class Conflict(ValueError):
    pass


def utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def now() -> str:
    return utc(datetime.now(timezone.utc))


class CollectionStore(Store):
    def __init__(self, spec=None):
        super().__init__(spec)
        self._init_lock = threading.Lock()
        self._workspace = None

    @property
    def demo(self):
        return self._workspace is not None

    def for_demo(self, workspace: str):
        if not workspace or self.demo:
            raise ValueError("A demo workspace requires a signed session ID.")
        self.init()
        scoped = copy(self)
        scoped._workspace = workspace
        return scoped

    @contextmanager
    def transaction(self):
        if self.kind == "sqlite":
            with self._lock, self._con:
                yield self._con
        else:
            with self._db.connect() as con:
                yield con

    def execute(self, con, sql, args=()):
        prefix = "" if self.kind == "sqlite" else f"{self._schema}."
        records = prefix + ("ground_demo_" if self.demo else "ground_")
        sql = sql.replace("{p}", prefix).replace("{records}", records)
        return con.execute(sql.replace("%s", "?") if self.kind == "sqlite" else sql, args)

    def scope(self):
        return ("workspace = %s", (self._workspace,)) if self.demo else ("1 = 1", ())

    def insert(self, con, table, values, returning=False):
        if self.demo:
            values = {"workspace": self._workspace, **values}
        placeholders = ", ".join(["%s"] * len(values))
        sql = f"INSERT INTO {{records}}{table} ({', '.join(values)}) VALUES ({placeholders})"
        return self.execute(con, sql + (" RETURNING *" if returning else ""), tuple(values.values()))

    def init(self):
        with self._init_lock:
            if self._ready:
                return
            binary = "BLOB" if self.kind == "sqlite" else "BYTEA"
            with self.transaction() as con:
                if self.kind == "postgres":
                    con.execute("SELECT pg_advisory_xact_lock(214394016)")
                for statement in DDL.replace("{binary}", binary).split(";"):
                    if statement.strip():
                        self.execute(con, statement)
            self._ready = True

    @staticmethod
    def observation(row):
        row = dict(row)
        if row.pop("workspace", None) is not None:
            row["is_demo"] = True
        return {**json.loads(row.pop("body")), **row}

    def save(self, entries, actor, revision=None):
        """Commit the whole upload or one versioned edit with its audit record."""
        self.init()
        results = []
        saved = now()
        scope, params = self.scope()
        try:
            with self.transaction() as con:
                for body, photo in entries:
                    data = body.copy()
                    hotspot_id = data.pop("hotspot_id")
                    observed_at = data.pop("observed_at")
                    old = None
                    if revision:
                        old = self.execute(con, f"SELECT * FROM {{records}}observation WHERE {scope} AND id = %s",
                                           (*params, revision[0])).fetchone()
                        if not old or old["version"] != revision[1]:
                            raise Conflict("This observation was changed. Reload the register before editing it.")
                        if hotspot_id != old["hotspot_id"]:
                            raise Conflict("A saved observation cannot be moved to a different hotspot.")
                    photo_id = old["photo_id"] if old else None
                    if photo:
                        photo_id = uuid.uuid4().hex
                        self.insert(con, "photo", {"id": photo_id, "sha256": hashlib.sha256(photo).hexdigest(), "bytes": photo})
                    body_json = json.dumps(data, ensure_ascii=False, allow_nan=False)
                    if old:
                        row = self.execute(con, f"""UPDATE {{records}}observation SET observed_at = %s, body = %s,
                                           photo_id = %s, version = version + 1
                                           WHERE {scope} AND id = %s AND version = %s RETURNING *""",
                                           (observed_at, body_json, photo_id, *params, revision[0], revision[1])).fetchone()
                        if not row:
                            raise Conflict("This observation was changed. Reload the register before editing it.")
                    else:
                        row = self.insert(con, "observation", {
                            "id": uuid.uuid4().hex, "hotspot_id": hotspot_id, "observed_at": observed_at, "submitted_at": saved,
                            "officer": actor, "version": 1, "body": body_json, "photo_id": photo_id,
                        }, returning=True).fetchone()
                    snapshot = self.observation(row)
                    self.insert(con, "revision", {"observation_id": row["id"], "version": row["version"], "actor": actor,
                                                  "saved_at": saved, "snapshot": json.dumps(snapshot, ensure_ascii=False)})
                    results.append(snapshot)
        except sqlite3.IntegrityError as error:
            raise Conflict("An observation already exists for that hotspot and time.") from error
        except Exception as error:
            from psycopg.errors import UniqueViolation
            if isinstance(error, UniqueViolation):
                raise Conflict("An observation already exists for that hotspot and time.") from error
            raise
        return results

    def observations(self, start=None, end=None):
        self.init()
        scope, params = self.scope()
        if start is not None:
            scope += " AND observed_at >= %s AND observed_at < %s"
            params += (start, end)
        with self.transaction() as con:
            rows = self.execute(con, f"SELECT * FROM {{records}}observation WHERE {scope} ORDER BY observed_at, id", params).fetchall()
        return [self.observation(r) for r in rows]

    def audit(self, identifier):
        self.init()
        scope, params = self.scope()
        with self.transaction() as con:
            rows = self.execute(con, f"""SELECT observation_id, version, actor, saved_at, snapshot FROM {{records}}revision
                                WHERE {scope} AND observation_id = %s ORDER BY version""", (*params, identifier)).fetchall()
        return [{**dict(r), "snapshot": json.loads(r["snapshot"])} for r in rows]

    def photo(self, identifier):
        self.init()
        scope, params = self.scope()
        with self.transaction() as con:
            row = self.execute(con, f"SELECT bytes FROM {{records}}photo WHERE {scope} AND id = %s", (*params, identifier)).fetchone()
        return bytes(row["bytes"]) if row else None

    def put_forecast(self, issued, start, end, data):
        self.init()
        body = gzip.compress(json.dumps(data, separators=(",", ":"), allow_nan=False).encode())
        with self.transaction() as con:
            self.execute(con, "INSERT INTO {p}ground_forecast VALUES (%s,%s,%s,%s) ON CONFLICT (issued_at) DO NOTHING",
                         (issued, start, end, body))

    def forecast(self, observed, valid):
        self.init()
        with self.transaction() as con:
            row = self.execute(con, """SELECT * FROM {p}ground_forecast
                WHERE issued_at <= %s AND valid_from <= %s AND valid_until >= %s
                ORDER BY issued_at DESC LIMIT 1""", (observed, valid, valid)).fetchone()
        return json.loads(gzip.decompress(row["body"])) if row else None

    def put_weather(self, rows):
        if not rows:
            return
        self.init()
        with self.transaction() as con:
            for row in rows:
                self.execute(con, """INSERT INTO {p}ground_weather_hour AS existing VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (source,cell,hour) DO UPDATE SET fetched_at=excluded.fetched_at,
                    rainfall_mm=COALESCE(excluded.rainfall_mm, existing.rainfall_mm),
                    soil_moisture=COALESCE(excluded.soil_moisture, existing.soil_moisture),
                    peak_rate=COALESCE(excluded.peak_rate, existing.peak_rate), quality=excluded.quality
                    WHERE existing.quality <> 'permanent' OR excluded.quality = 'permanent'""", row)

    def weather(self, start, end):
        self.init()
        with self.transaction() as con:
            rows = self.execute(con, "SELECT * FROM {p}ground_weather_hour WHERE hour >= %s AND hour <= %s",
                                (start, end)).fetchall()
        return [dict(row) for row in rows]

    def backfill_days(self, limit):
        self.init()
        with self.transaction() as con:
            rows = self.execute(con, """SELECT substr(o.observed_at, 1, 10) AS day, MIN(b.checked_at) AS checked
                FROM {p}ground_observation o LEFT JOIN {p}ground_backfill b ON substr(o.observed_at, 1, 10) = b.day
                GROUP BY substr(o.observed_at, 1, 10) ORDER BY CASE WHEN MIN(b.checked_at) IS NULL THEN 0 ELSE 1 END,
                MIN(b.checked_at), day LIMIT %s""", (limit,)).fetchall()
        return [row["day"] for row in rows]

    def mark_checked(self, day):
        self.init()
        with self.transaction() as con:
            self.execute(con, """INSERT INTO {p}ground_backfill VALUES (%s,%s)
                         ON CONFLICT (day) DO UPDATE SET checked_at=excluded.checked_at""", (day, now()))


@lru_cache(maxsize=1)
def store():
    return CollectionStore()
