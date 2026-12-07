"""Staff accounts and role-based access (RBAC) for the MCG dashboard.

The public site (home, map, about, public alerts) needs no
login. Everything MCG staff do needs an account with a role:

  role      can
  admin     everything below
  officer   the desk (checklist, alerts), field reports: send, read, approve or reject
  crew      send field reports
  viewer    open the dashboard read-only, run drills (exercises never touch live
            data), read field reports

The sign-in page is preset: there is no sign-up, no account screen and no
password change in the app. Credentials are issued by MCG; whoever runs the
server adds them on the command line (the password is typed at a prompt, never
passed as an argument or stored in plain text):

    python -m api.auth create-user <username> --role officer --zone III
    python -m api.auth list-users
    python -m api.auth set-role <username> viewer
    python -m api.auth set-password <username>
    python -m api.auth deactivate <username>      (activate <username> to undo)

Usernames are staff ids such as z3-je-07: not names, not phone numbers.
One public demo account (DEMO_USERNAME below) is shown on the sign-in page. It opens the desk and a
private practice workspace for Field Data Collection; DEMO_ACCOUNT=0 switches it off.
Passwords are hashed with scrypt; they are never stored or logged in plain text.
A session is a signed token (HMAC-SHA256 with AUTH_SECRET from .env) that lasts
SESSION_HOURS and is sent as "Authorization: Bearer <token>". Every request
re-reads the account, so switching an account off, changing its role or setting
a new password takes effect at once. Without AUTH_SECRET nobody can sign in.

Storage: tables staff_users and staff_audit, in the same database as field
reports (FIELD_REPORTS_DB, else DATABASE_URL).
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from api import field_store

SESSION_HOURS = 12
MIN_PASSWORD = 10
LOGIN_FAILS = 5             # failed sign-ins allowed per username and address ...
LOGIN_WINDOW_S = 15 * 60    # ... within this window

PERMISSIONS = {
    "dashboard:view": "Open the MCG dashboard (orders, checklist, alert log) and run drills",
    "ops:write": "Live desk actions: checklist ticks, sending alerts",
    "field:submit": "Send real field reports",
    "field:read": "Read field reports",
    "collection:inspect": "Record verified hotspot inspections and manage the field data register",
    "collection:demo": "Practise Field Data Collection in a demo workspace",
    "field:review": "Approve or reject field reports",
    "community:review": "Mark residents' community reports as verified, or leave them unverified",
}
ROLES = {
    "admin": set(PERMISSIONS),
    "officer": {"dashboard:view", "ops:write", "field:submit", "field:read", "field:review", "community:review", "collection:inspect"},
    "crew": {"field:submit"},
    "viewer": {"dashboard:view", "field:read"},
}
# The public demo account, shown on the sign-in page so visitors can look around the MCG desk.
# It opens the desk preview and can view historical risk. These credentials are public.
# By the owner's choice it may also verify or leave residents' community reports, and that is
# saved for everyone (so any visitor using the demo can change what shows as verified). It never
# sees reporters' contact details and can't act on field reports, checklists or alerts.
# DEMO_ACCOUNT=0 in .env disables the account and hides it from the page.
DEMO_USERNAME = "mcg-demo"
DEMO_PASSWORD = "Monsoon-Sector-5177"
DEMO_ROLE = "viewer"
DEMO_PERMISSIONS = ["collection:demo", "community:review", "dashboard:view"]
USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
PHONE = re.compile(r"\d{7,}")


# ---- passwords and tokens ----------------------------------------------------------------

def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    n, r, p = 2 ** 14, 8, 1
    h = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${_b64(salt)}${_b64(h)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, want = stored.split("$")
        if kind != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got, _unb64(want))
    except (ValueError, TypeError):
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(16))   # same work when the username doesn't exist


def check_password_rules(password: str, username: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters.")
    if username.lower() in password.lower():
        raise ValueError("Password must not contain the username.")


def check_username(username: str) -> str:
    u = username.strip().lower()
    if not USERNAME.match(u):
        raise ValueError("Username: 3 to 32 characters, lower-case letters, digits, dot, dash or underscore "
                         "(a staff id such as z3-je-07).")
    if PHONE.search(u):
        raise ValueError("Username looks like a phone number: use a staff id, not a number or a name.")
    return u


class AuthNotSetUp(RuntimeError):
    pass


def _secret() -> bytes:
    s = os.getenv("AUTH_SECRET", "")
    if len(s) < 32:
        raise AuthNotSetUp("Sign-in isn't set up on this server: add AUTH_SECRET (32 or more random characters) to .env.")
    return s.encode()


def make_token(username: str, token_version: int, now: float | None = None) -> tuple[str, int]:
    now = int(now if now is not None else time.time())
    exp = now + SESSION_HOURS * 3600
    claims = {"sub": username, "tv": token_version, "iat": now, "exp": exp}
    if username == DEMO_USERNAME:
        claims["demo_workspace"] = secrets.token_hex(16)
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}", exp


def read_token(token: str, now: float | None = None) -> dict | None:
    """The token's claims if the signature is right and it hasn't expired; else None."""
    try:
        body, sig = token.split(".")
        want = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, want):
            return None
        claims = json.loads(_unb64(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if claims.get("exp", 0) < (now if now is not None else time.time()):
        return None
    return claims


# ---- storage --------------------------------------------------------------------------------

DDL = """
CREATE TABLE IF NOT EXISTS {t_users} (
    username TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('admin', 'officer', 'crew', 'viewer')),
    zone TEXT,
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    token_version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    created_by TEXT,
    last_login_at TEXT
);
CREATE TABLE IF NOT EXISTS {t_audit} (
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT,
    detail TEXT
)
"""
PUBLIC_COLS = "username, role, zone, active, created_at, created_by, last_login_at"


class UserStore(field_store.Store):
    """Accounts and the account audit log, in the field-report database."""

    def init(self):
        if self._ready:
            return
        stmts = [s for s in DDL.format(t_users=self._t("staff_users"), t_audit=self._t("staff_audit")).split(";") if s.strip()]
        if self.kind == "sqlite":
            with self._lock:
                for s in stmts:
                    self._con.execute(s)
                self._con.commit()
        else:
            with self._db.connect() as con:
                for s in stmts:
                    con.execute(s)
        self._ready = True

    def get(self, username: str, with_hash: bool = False) -> dict | None:
        self.init()
        cols = PUBLIC_COLS + (", password_hash, token_version" if with_hash else ", token_version")
        return self._exec(f"SELECT {cols} FROM {self._t('staff_users')} WHERE username = %s", (username,), fetch="one")

    def users(self) -> list[dict]:
        self.init()
        return self._exec(f"SELECT {PUBLIC_COLS} FROM {self._t('staff_users')} ORDER BY role, username", fetch="all")

    def count(self) -> int:
        self.init()
        return int(self._exec(f"SELECT COUNT(*) AS n FROM {self._t('staff_users')}", fetch="one")["n"])

    def create(self, username: str, role: str, password: str, zone: str | None, actor: str) -> dict:
        self.init()
        username = check_username(username)
        if role not in ROLES:
            raise ValueError(f"Role must be one of: {', '.join(ROLES)}.")
        check_password_rules(password, username)
        if self.get(username):
            raise ValueError("That username is taken.")
        self._exec(f"INSERT INTO {self._t('staff_users')} (username, role, zone, password_hash, active, token_version, "
                   f"created_at, created_by) VALUES (%s, %s, %s, %s, 1, 0, %s, %s)",
                   (username, role, (zone or None), hash_password(password), field_store._now(), actor))
        self.audit(actor, "create_user", username, f"role={role}" + (f" zone={zone}" if zone else ""))
        return self.get(username)

    def update(self, username: str, actor: str, role: str | None = None, active: bool | None = None,
               zone: str | None = None) -> dict:
        user = self.get(username)
        if not user:
            raise KeyError(username)
        if role is not None and role not in ROLES:
            raise ValueError(f"Role must be one of: {', '.join(ROLES)}.")
        # Never leave the system without an active admin.
        losing_admin = user["role"] == "admin" and user["active"] and ((role and role != "admin") or active is False)
        if losing_admin and self._active_admins() <= 1:
            raise ValueError("This is the last active admin; make another admin first.")
        sets, params, notes = [], [], []
        if role is not None and role != user["role"]:
            sets.append("role = %s"); params.append(role); notes.append(f"role {user['role']}->{role}")
        if active is not None and bool(active) != bool(user["active"]):
            sets.append("active = %s"); params.append(int(active)); notes.append("activated" if active else "deactivated")
        if zone is not None and (zone or None) != user["zone"]:
            sets.append("zone = %s"); params.append(zone or None); notes.append(f"zone={zone or '-'}")
        if sets:
            sets.append("token_version = token_version + 1")       # end their current sessions
            self._exec(f"UPDATE {self._t('staff_users')} SET {', '.join(sets)} WHERE username = %s", (*params, username))
            self.audit(actor, "update_user", username, "; ".join(notes))
        return self.get(username)

    def set_password(self, username: str, password: str, actor: str) -> None:
        user = self.get(username)
        if not user:
            raise KeyError(username)
        check_password_rules(password, username)
        self._exec(f"UPDATE {self._t('staff_users')} SET password_hash = %s, token_version = token_version + 1 "
                   f"WHERE username = %s", (hash_password(password), username))
        self.audit(actor, "set_password", username, "self" if actor == username else "reset by admin")

    def touch_login(self, username: str) -> None:
        self._exec(f"UPDATE {self._t('staff_users')} SET last_login_at = %s WHERE username = %s", (field_store._now(), username))
        self.audit(username, "login", username, None)

    def audit(self, actor: str, action: str, target: str | None, detail: str | None) -> None:
        self.init()
        at = datetime.now(timezone.utc).isoformat(timespec="microseconds")   # keeps same-second events in order
        self._exec(f"INSERT INTO {self._t('staff_audit')} (at, actor, action, target, detail) VALUES (%s, %s, %s, %s, %s)",
                   (at, actor, action, target, detail))

    def audit_log(self, limit: int = 100) -> list[dict]:
        self.init()
        return self._exec(f"SELECT at, actor, action, target, detail FROM {self._t('staff_audit')} "
                          f"ORDER BY at DESC LIMIT %s", (limit,), fetch="all")

    def _active_admins(self) -> int:
        return int(self._exec(f"SELECT COUNT(*) AS n FROM {self._t('staff_users')} WHERE role = 'admin' AND active = 1",
                              fetch="one")["n"])


_users: UserStore | None = None
_users_lock = threading.Lock()


def users() -> UserStore:
    global _users
    with _users_lock:
        if _users is None:
            _users = UserStore()
        return _users


def demo_enabled() -> bool:
    return os.getenv("DEMO_ACCOUNT", "1").strip().lower() not in ("0", "off", "false", "no")


def ensure_demo_account(st: "UserStore | None" = None) -> str:
    """Keeps the public demo account as documented above: a viewer with the published password,
    switched on (or off with DEMO_ACCOUNT=0). Called when the server starts. Returns what it did."""
    st = st or users()
    u = st.get(DEMO_USERNAME, with_hash=True)
    if not demo_enabled():
        if u and u["active"]:
            st.update(DEMO_USERNAME, "system", active=False)
            return "switched off"
        return "off"
    if not u:
        st.create(DEMO_USERNAME, DEMO_ROLE, DEMO_PASSWORD, None, actor="system")
        return "created"
    done = []
    if u["role"] != DEMO_ROLE or not u["active"]:
        st.update(DEMO_USERNAME, "system", role=DEMO_ROLE, active=True)
        done.append("role and status reset")
    if not verify_password(DEMO_PASSWORD, u["password_hash"]):
        st.set_password(DEMO_USERNAME, DEMO_PASSWORD, actor="system")
        done.append("password reset")
    return ", ".join(done) or "ok"


def reset_for_tests(spec: str) -> UserStore:
    global _users
    _users = UserStore(spec)
    _fails.clear()
    return _users


def _store_or_503() -> UserStore:
    try:
        return users()
    except field_store.NotConfigured as e:
        raise HTTPException(503, str(e))


def public_user(u: dict) -> dict:
    if u["username"] == DEMO_USERNAME:
        return {"username": DEMO_USERNAME, "role": DEMO_ROLE, "zone": None,
                "permissions": DEMO_PERMISSIONS, "demo": True}
    perms = sorted(ROLES.get(u["role"], set()))
    return {"username": u["username"], "role": u["role"], "zone": u.get("zone"), "permissions": perms}


# ---- request checks -------------------------------------------------------------------------

def optional_user(authorization: str | None = Header(default=None)) -> dict | None:
    """The signed-in staff member, or None for the public. A bad or expired token is a 401."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Sign in again.")
    try:
        claims = read_token(token.strip())
    except AuthNotSetUp as e:
        raise HTTPException(503, str(e))
    if not claims:
        raise HTTPException(401, "Your session has ended. Sign in again.")
    if claims["sub"] == DEMO_USERNAME and not demo_enabled():
        raise HTTPException(401, "Your session has ended. Sign in again.")
    u = _store_or_503().get(claims["sub"])
    if not u or not u["active"] or int(u["token_version"]) != int(claims.get("tv", -1)):
        raise HTTPException(401, "Your session has ended. Sign in again.")
    user = public_user(u)
    if user.get("demo") and claims.get("demo_workspace"):
        user["demo_workspace"] = claims["demo_workspace"]
    return user


def check(user: dict | None, perm: str) -> dict:
    if user is None:
        raise HTTPException(401, "Sign in to the MCG dashboard to do this.")
    if perm not in user["permissions"]:
        raise HTTPException(403, f"Your role ({user['role']}) can't do this: it needs '{perm}'.")
    return user


def require(perm: str):
    """FastAPI dependency: the signed-in user, who must hold `perm`."""
    def dep(user: dict | None = Depends(optional_user)) -> dict:
        return check(user, perm)
    return dep


# ---- sign-in rate limit ---------------------------------------------------------------------

_fails: dict[str, deque] = defaultdict(deque)


def _too_many(key: str) -> bool:
    q, now = _fails[key], time.monotonic()
    while q and now - q[0] > LOGIN_WINDOW_S:
        q.popleft()
    return len(q) >= LOGIN_FAILS


# ---- routes -----------------------------------------------------------------------------------

router = APIRouter(prefix="/auth")


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


@router.post("/login")
def login(body: LoginIn, request: Request):
    try:
        _secret()
    except AuthNotSetUp as e:
        raise HTTPException(503, str(e))
    username = body.username.strip().lower()
    key = f"{username}|{request.client.host if request.client else '-'}"
    if _too_many(key):
        raise HTTPException(429, "Too many wrong attempts. Wait 15 minutes, or ask an admin to reset your password.")
    st = _store_or_503()
    u = st.get(username, with_hash=True)
    ok = (verify_password(body.password, u["password_hash"] if u else _DUMMY_HASH)
          and bool(u) and bool(u["active"]) and (username != DEMO_USERNAME or demo_enabled()))
    if not ok:
        _fails[key].append(time.monotonic())
        raise HTTPException(401, "Wrong username or password, or the account is switched off.")
    _fails.pop(key, None)
    st.touch_login(username)
    token, exp = make_token(username, int(u["token_version"]))
    return {"token": token, "expires_at": exp, "user": public_user(u)}


@router.get("/me")
def me(user: dict | None = Depends(optional_user)):
    if user is None:
        raise HTTPException(401, "Not signed in.")
    return {"user": {key: value for key, value in user.items() if key != "demo_workspace"}}


@router.get("/roles")
def roles():
    return {"roles": {r: sorted(p) for r, p in ROLES.items()}, "permissions": PERMISSIONS}


@router.get("/demo")
def demo():
    """Offer the desk and practice workspace when the demo account can sign in."""
    if not demo_enabled():
        return {"enabled": False}
    try:
        _secret()
        user = users().get(DEMO_USERNAME)
    except (AuthNotSetUp, field_store.NotConfigured):
        return {"enabled": False}
    if not user or not user["active"]:
        return {"enabled": False}
    return {"enabled": True, "username": DEMO_USERNAME, "password": DEMO_PASSWORD, "role": DEMO_ROLE,
            "permissions": DEMO_PERMISSIONS}


# ---- command line (for the person running the server) -------------------------------------

def _ask_password(username: str) -> str:
    while True:
        a = getpass.getpass(f"New password for {username}: ")
        b = getpass.getpass("Type it again: ")
        if a != b:
            print("They don't match. Try again.", file=sys.stderr)
            continue
        try:
            check_password_rules(a, username)
            return a
        except ValueError as e:
            print(e, file=sys.stderr)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m api.auth", description="Manage MCG dashboard accounts.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user", help="make an account (asks for the password)")
    c.add_argument("username")
    c.add_argument("--role", choices=list(ROLES), required=True)
    c.add_argument("--zone", default=None)
    sub.add_parser("list-users", help="list accounts")
    s = sub.add_parser("set-password", help="set a new password (asks for it)")
    s.add_argument("username")
    r = sub.add_parser("set-role", help="change an account's role")
    r.add_argument("username")
    r.add_argument("role", choices=list(ROLES))
    d = sub.add_parser("deactivate", help="switch an account off")
    d.add_argument("username")
    e = sub.add_parser("activate", help="switch an account back on")
    e.add_argument("username")
    a = p.parse_args(argv)
    st = users()
    try:
        if a.cmd == "create-user":
            u = check_username(a.username)
            if st.get(u):
                raise ValueError("That username is taken.")
            st.create(u, a.role, _ask_password(u), a.zone, actor="command-line")
            print(f"Created {u} ({a.role}).")
        elif a.cmd == "list-users":
            for u in st.users():
                print(f"{u['username']:<24} {u['role']:<8} zone={u['zone'] or '-':<4} "
                      f"{'active' if u['active'] else 'OFF':<6} last sign-in: {u['last_login_at'] or 'never'}")
        elif a.cmd == "set-password":
            st.set_password(a.username, _ask_password(a.username), actor="command-line")
            print(f"Password changed for {a.username}; their old sessions have ended.")
        elif a.cmd == "set-role":
            st.update(a.username, "command-line", role=a.role)
            print(f"{a.username} is now {a.role}; their old sessions have ended.")
        elif a.cmd == "deactivate":
            st.update(a.username, "command-line", active=False)
            print(f"{a.username} is switched off.")
        elif a.cmd == "activate":
            st.update(a.username, "command-line", active=True)
            print(f"{a.username} is switched on.")
    except (ValueError, KeyError) as e:
        print(f"Not done: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
