"""PostgreSQL connections end to end: real Keycloak tokens and a real login to the local Postgres (make up)."""
import json
import os

import pytest

import kc
from test_connections import client, run_test, user  # noqa: F401  (user is a fixture)
from test_members import h, workspace
from udcp import dbprobe

pytestmark = pytest.mark.skipif(not kc.reachable(), reason="SKIPPED: Keycloak not reachable (make up)")
PORT = int(os.environ.get("PG_PORT", "15432"))
READER = os.environ.get("PG_READER_PASSWORD")


@pytest.fixture
def ws(user, monkeypatch):  # noqa: F811
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{PORT}")
    owner = user()
    return owner, workspace(owner)


def pg(owner, tid, password, host="127.0.0.1", database="udcp", sslmode="disable", status=201):
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": "postgresql", "name": "db", "config": {"host": host, "port": PORT, "database": database,
                                                          "sslmode": sslmode},
        "secret": {"username": "udcp_reader", "password": password}})
    assert r.status_code == status, r.text
    return r.json()


@pytest.mark.skipif(not READER, reason="SKIPPED: PG_READER_PASSWORD not set (make env)")
def test_real_login_connects_and_password_is_write_only(ws):
    owner, tid = ws
    c = pg(owner, tid, READER)
    assert c["auth_type"] == "basic" and READER not in json.dumps(c)
    res = run_test(owner, tid, c["id"])
    assert (res["result"], res["error_code"]) == ("CONNECTED", None)
    assert READER not in client.get("/api/v1/connections", headers=h(owner, tid)).text


@pytest.mark.parametrize("kw,state,code", [
    (dict(password="wrong-password"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (dict(password=READER or "x", database="no_such_db"), "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
    (dict(password=READER or "x", database="keycloak"), "PERMISSION_DENIED", "PERM.DENIED"),
    (dict(password="x", sslmode="require"), "CONNECTION_FAILED", "NET.TLS_FAILED"),  # local server has no TLS
])
def test_result_codes(ws, kw, state, code):
    owner, tid = ws
    res = run_test(owner, tid, pg(owner, tid, **kw)["id"])
    assert (res["result"], res["error_code"]) == (state, code)


@pytest.mark.parametrize("host,sslmode", [
    ("127.0.0.1", "verify-full"),  # private address, not on the allowlist for this test
    ("localhost", "verify-full"),
    ("10.0.0.5", "require"),
    ("db.example.com", "disable"),  # unencrypted is only for allowlisted hosts
])
def test_egress_blocked(user, host, sslmode):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    res = run_test(owner, tid, pg(owner, tid, "x", host=host, sslmode=sslmode)["id"])
    assert (res["result"], res["error_code"]) == ("CONNECTION_FAILED", "NET.EGRESS_BLOCKED")
    assert "127.0.0.1" not in json.dumps(res)


def test_invalid_config_rejected(ws):
    owner, tid = ws
    pg(owner, tid, "x", host="bad host/x", status=422)
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": "postgresql", "name": "db", "config": {"host": "db.example.com", "database": "d",
                                                          "endpoint": "https://x.example"}})
    assert r.json()["error_code"] == "VAL.INVALID_INPUT"


def test_moving_host_or_downgrading_tls_destroys_the_password(ws):
    owner, tid = ws
    c = pg(owner, tid, "x", sslmode="verify-full")
    same = {"host": "127.0.0.1", "port": PORT, "database": "udcp"}
    r = client.patch(f"/api/v1/connections/{c['id']}", headers=h(owner, tid),
                     json={"config": same | {"database": "other", "sslmode": "verify-full"}})
    assert r.json()["state"] == "CONFIGURED"  # same server, other database: the password may stay
    r = client.patch(f"/api/v1/connections/{c['id']}", headers=h(owner, tid),
                     json={"config": same | {"sslmode": "require"}})
    assert r.json()["state"] == "NOT_CONFIGURED" and r.json()["secret_hint"] is None


def test_unknown_messages_fall_back_to_a_db_code():
    assert dbprobe.classify(Exception("FATAL:  something new")) == ("CONNECTION_FAILED", "DB.CONNECTION_FAILED")


def test_libpq_environment_cannot_steer_tests():
    assert not [k for k in os.environ if k[:2] == "PG" and k[2:3].isalpha() and k[2:3].isupper()]


def test_weaker_auth_than_scram_is_refused_not_sent():
    msg = 'authentication method requirement "scram-sha-256" failed: server requested a cleartext password'
    assert dbprobe.classify(Exception(msg)) == ("CONNECTION_FAILED", "VAL.INVALID_CONFIG")
