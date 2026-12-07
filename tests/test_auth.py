"""Staff accounts and role-based access (api/auth.py).
All usernames, passwords and the secret below are SYNTHETIC test values in a
throwaway SQLite file; nothing touches the live database."""

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from api import auth

SECRET = "test-secret-" + "x" * 40
PW = {"t-admin": "admin-test-pass-01", "t-officer": "officer-test-pass-01", "t-viewer": "viewer-test-pass-01",
      "t-crew": "crew-test-pass-01"}


@pytest.fixture
def st(monkeypatch, tmp_path):
    monkeypatch.setenv("AUTH_SECRET", SECRET)
    s = auth.reset_for_tests(f"sqlite:{tmp_path / 'auth.sqlite'}")
    for name in PW:
        s.create(name, name.split("-")[1], PW[name], "III", actor="test")
    return s


def req(ip="10.0.0.1"):
    return Request({"type": "http", "client": (ip, 1234), "headers": []})


def sign_in(name, pw=None, ip="10.0.0.1"):
    return auth.login(auth.LoginIn(username=name, password=pw or PW[name]), req(ip))


def who(token):
    return auth.optional_user(authorization=f"Bearer {token}")


# ---- passwords, usernames, tokens ---------------------------------------------------------------
def test_passwords_are_hashed_and_checked():
    h = auth.hash_password("a-long-test-password")
    assert h.startswith("scrypt$") and "a-long-test-password" not in h
    assert auth.verify_password("a-long-test-password", h)
    assert not auth.verify_password("a-long-test-passworD", h)
    with pytest.raises(ValueError):
        auth.check_password_rules("short", "t-user")
    with pytest.raises(ValueError):
        auth.check_password_rules("t-user-is-in-here", "t-user")


def test_usernames_are_staff_ids_not_names_or_numbers():
    assert auth.check_username(" Z3-JE-07 ") == "z3-je-07"
    for bad in ("Ramesh Kumar", "9876543210", "ab", "x" * 40):
        with pytest.raises(ValueError):
            auth.check_username(bad)


def test_tokens_are_signed_and_expire(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", SECRET)
    tok, exp = auth.make_token("t-user", 0, now=1_000_000)
    assert auth.read_token(tok, now=1_000_100)["sub"] == "t-user"
    assert auth.read_token(tok, now=exp + 1) is None                          # expired
    body, sig = tok.split(".")
    assert auth.read_token(f"{body}.{sig[:-2]}AA", now=1_000_100) is None     # tampered
    monkeypatch.setenv("AUTH_SECRET", "y" * 40)
    assert auth.read_token(tok, now=1_000_100) is None                        # another server's secret


def test_nobody_can_sign_in_without_a_secret(st, monkeypatch):
    monkeypatch.delenv("AUTH_SECRET")
    with pytest.raises(HTTPException) as e:
        sign_in("t-admin")
    assert e.value.status_code == 503


# ---- sign-in -------------------------------------------------------------------------------------
def test_sign_in_returns_the_role_and_its_permissions(st):
    out = sign_in("t-officer")
    assert out["user"]["role"] == "officer" and "ops:write" in out["user"]["permissions"]
    assert set(out["user"]["permissions"]) == auth.ROLES["officer"]
    assert who(out["token"])["username"] == "t-officer"
    assert st.get("t-officer")["last_login_at"]


def test_wrong_password_then_lockout(st):
    for _ in range(auth.LOGIN_FAILS):
        with pytest.raises(HTTPException) as e:
            sign_in("t-viewer", "not-the-password")
        assert e.value.status_code == 401
    with pytest.raises(HTTPException) as e:
        sign_in("t-viewer")                                                    # even the right one, for a while
    assert e.value.status_code == 429
    assert sign_in("t-viewer", ip="10.0.0.2")["token"]                         # another address isn't blocked
    with pytest.raises(HTTPException) as e:
        sign_in("no-such-user", "whatever-password")
    assert e.value.status_code == 401


def test_the_public_has_no_user_and_bad_tokens_are_401(st):
    assert auth.optional_user(authorization=None) is None
    for bad in ("Bearer nonsense", "Basic abc", "Bearer "):
        with pytest.raises(HTTPException) as e:
            auth.optional_user(authorization=bad)
        assert e.value.status_code == 401


# ---- roles -----------------------------------------------------------------------------------------
def test_role_matrix():
    assert auth.ROLES["admin"] == set(auth.PERMISSIONS)
    assert auth.ROLES["crew"] == {"field:submit"}
    assert "ops:write" not in auth.ROLES["viewer"] and "dashboard:view" in auth.ROLES["viewer"]
    viewer = auth.public_user({"username": "v", "role": "viewer", "zone": None})
    assert auth.require("dashboard:view")(viewer) is viewer
    with pytest.raises(HTTPException) as e:
        auth.require("ops:write")(viewer)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        auth.require("dashboard:view")(None)
    assert e.value.status_code == 401


def test_the_app_has_sign_in_only_no_sign_up_or_account_screens():
    paths = {r.path for r in auth.router.routes}
    assert paths == {"/auth/login", "/auth/me", "/auth/roles", "/auth/demo"}


def test_role_change_switch_off_and_new_password_end_sessions(st):
    tok = sign_in("t-officer")["token"]
    st.update("t-officer", "test", role="viewer")
    with pytest.raises(HTTPException):
        who(tok)                                                               # old session ended
    tok = sign_in("t-officer")["token"]
    assert who(tok)["role"] == "viewer"
    st.set_password("t-officer", "reset-test-pass-02", actor="test")
    with pytest.raises(HTTPException):
        who(tok)
    st.update("t-officer", "test", active=False)
    with pytest.raises(HTTPException) as e:
        sign_in("t-officer", "reset-test-pass-02")
    assert e.value.status_code == 401
    assert [a["action"] for a in st.audit_log(10)][:3] == ["update_user", "set_password", "login"]


def test_the_last_admin_cannot_be_removed(st):
    with pytest.raises(ValueError):
        st.update("t-admin", "test", role="officer")
    with pytest.raises(ValueError):
        st.update("t-admin", "test", active=False)


def test_command_line_creates_an_account_with_a_prompted_password(st, monkeypatch):
    answers = iter(["cli-test-pass-001", "cli-test-pass-001"])
    monkeypatch.setattr(auth.getpass, "getpass", lambda prompt="": next(answers))
    assert auth.main(["create-user", "Z1-JE-09", "--role", "officer", "--zone", "I"]) == 0
    assert st.get("z1-je-09")["role"] == "officer"
    assert auth.main(["create-user", "z1-je-09", "--role", "viewer"]) == 1    # taken
    assert auth.main(["set-role", "z1-je-09", "viewer"]) == 0 and st.get("z1-je-09")["role"] == "viewer"
    assert auth.main(["deactivate", "z1-je-09"]) == 0 and not st.get("z1-je-09")["active"]
    assert auth.main(["activate", "z1-je-09"]) == 0 and st.get("z1-je-09")["active"]


# ---- the public demo account ----------------------------------------------------------------------

def test_demo_account_is_a_viewer_that_signs_in(st, monkeypatch):
    monkeypatch.delenv("DEMO_ACCOUNT", raising=False)
    assert auth.ensure_demo_account(st) == "created"
    assert auth.ensure_demo_account(st) == "ok"
    shown = auth.demo()
    assert shown["enabled"] and shown["username"] == auth.DEMO_USERNAME and shown["role"] == "viewer"
    out = sign_in(auth.DEMO_USERNAME, shown["password"])
    assert out["user"]["role"] == "viewer"
    user = who(out["token"])
    assert user["demo"]
    assert user["permissions"] == shown["permissions"] == ["collection:demo", "community:review", "dashboard:view"]
    another = sign_in(auth.DEMO_USERNAME, shown["password"])
    assert user["demo_workspace"] != who(another["token"])["demo_workspace"]
    assert "demo_workspace" not in out["user"] and "demo_workspace" not in auth.me(user)["user"]
    for permission in ("ops:write", "field:read", "field:submit", "field:review", "collection:inspect"):
        with pytest.raises(HTTPException) as e:
            auth.check(user, permission)
        assert e.value.status_code == 403


def test_demo_account_is_put_back_if_changed_and_can_be_switched_off(st, monkeypatch):
    monkeypatch.delenv("DEMO_ACCOUNT", raising=False)
    auth.ensure_demo_account(st)
    st.update(auth.DEMO_USERNAME, "test", role="officer")
    st.set_password(auth.DEMO_USERNAME, "something-else-01", actor="test")
    assert auth.ensure_demo_account(st) == "role and status reset, password reset"
    assert st.get(auth.DEMO_USERNAME)["role"] == "viewer"
    session = sign_in(auth.DEMO_USERNAME, auth.DEMO_PASSWORD)
    monkeypatch.setenv("DEMO_ACCOUNT", "0")
    with pytest.raises(HTTPException) as e:
        who(session["token"])
    assert e.value.status_code == 401
    assert auth.ensure_demo_account(st) == "switched off"
    assert auth.demo() == {"enabled": False}
    with pytest.raises(HTTPException) as e:
        sign_in(auth.DEMO_USERNAME, auth.DEMO_PASSWORD, ip="10.0.0.9")
    assert e.value.status_code == 401
