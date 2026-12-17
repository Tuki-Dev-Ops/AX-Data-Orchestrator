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


# ---- MySQL (make fixtures) ---------------------------------------------------------------------------------------
MY_PORT = int(os.environ.get("MYSQL_FIXTURE_PORT", "13306"))
MY_PASSWORD = os.environ.get("MYSQL_FIXTURE_PASSWORD")


def _mysql_up() -> bool:
    import socket
    try:
        socket.create_connection(("127.0.0.1", MY_PORT), timeout=1).close()
        return bool(MY_PASSWORD)
    except OSError:
        return False


needs_mysql = pytest.mark.skipif(not _mysql_up(), reason="SKIPPED: MySQL fixture not running (make fixtures)")


def _mysql_session(user, password, sql=None):
    """Test-side helper (not product code): log in over TLS without verifying the fixture's self-signed cert."""
    import pymysql
    c = pymysql.connect(host="127.0.0.1", port=MY_PORT, user=user, password=password,
                        ssl={"check_hostname": False, "verify_mode": False})
    with c:
        if sql:
            c.cursor().execute(sql)


@pytest.fixture
def myws(user, monkeypatch):  # noqa: F811
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{MY_PORT}")
    if _mysql_up():  # plaintext tests need a warm caching_sha2 cache: one TLS login (fresh servers start cold)
        _mysql_session("udcp_fixture", MY_PASSWORD)
    owner = user()
    return owner, workspace(owner)


def my(owner, tid, password, database="fixture", sslmode="disable", status=201):
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": "mysql", "name": "my-" + os.urandom(3).hex(), "config": {"host": "127.0.0.1", "port": MY_PORT,
                                                                       "database": database,
                                                     "sslmode": sslmode},
        "secret": {"username": "udcp_fixture", "password": password}})
    assert r.status_code == status, r.text
    return r.json()


@needs_mysql
@pytest.mark.parametrize("kw,state,code", [
    # Over plaintext a wrong password also lands on the refused public-key path: it reads as a config problem.
    (dict(password="wrong-password"), "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
    (dict(password=MY_PASSWORD, database="no_such_db"), "PERMISSION_DENIED", "PERM.DENIED"),  # 1044: no grant
    (dict(password=MY_PASSWORD, database="mysql"), "PERMISSION_DENIED", "PERM.DENIED"),
    (dict(password=MY_PASSWORD, sslmode="verify-full"), "CONNECTION_FAILED", "NET.TLS_FAILED"),  # self-signed
])
def test_mysql_result_codes(myws, kw, state, code):
    owner, tid = myws
    c = my(owner, tid, **kw)
    assert MY_PASSWORD not in json.dumps(c)
    res = run_test(owner, tid, c["id"])
    assert (res["result"], res["error_code"]) == (state, code)


@needs_mysql
def test_mysql_plaintext_never_sends_the_password_to_a_server_key_but_fast_path_connects(myws):
    owner, tid = myws
    _mysql_session("root", os.environ["MYSQL_FIXTURE_ROOT_PASSWORD"], "FLUSH PRIVILEGES")  # cold caching_sha2 cache
    cold = run_test(owner, tid, my(owner, tid, MY_PASSWORD)["id"])
    assert (cold["result"], cold["error_code"]) == ("CONNECTION_FAILED", "VAL.INVALID_CONFIG")  # RSA path refused
    _mysql_session("udcp_fixture", MY_PASSWORD)  # one TLS login warms the server cache
    warm = run_test(owner, tid, my(owner, tid, MY_PASSWORD)["id"])
    assert (warm["result"], warm["error_code"]) == ("CONNECTED", None)  # challenge-response only


def test_mysql_rejects_unverified_tls_mode(myws):
    owner, tid = myws
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": "mysql", "name": "my", "config": {"host": "db.example.com", "database": "d", "sslmode": "require"}})
    assert r.json()["error_code"] == "VAL.INVALID_INPUT"


def test_mysql_refuses_cleartext_auth_plugins():
    from udcp.dbprobe import MYSQL_UNSAFE, UnsafeAuth, _MySQL, classify_mysql
    conn = _MySQL.__new__(_MySQL)
    for plugin in MYSQL_UNSAFE:
        with pytest.raises(UnsafeAuth):
            conn._process_auth(plugin, None)
    assert classify_mysql(UnsafeAuth("dialog")) == ("CONNECTION_FAILED", "VAL.INVALID_CONFIG")
    import pymysql
    assert classify_mysql(pymysql.err.OperationalError(1045, "Access denied")) == ("AUTH_FAILED",
                                                                                   "AUTH.INVALID_CREDENTIALS")


@pytest.mark.parametrize("host,sslmode", [("127.0.0.1", "verify-full"), ("db.example.com", "disable")])
def test_mysql_egress_blocked(user, host, sslmode):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": "mysql", "name": "my", "config": {"host": host, "port": MY_PORT, "database": "d", "sslmode": sslmode},
        "secret": {"username": "u", "password": "x"}})
    res = run_test(owner, tid, r.json()["id"])
    assert (res["result"], res["error_code"]) == ("CONNECTION_FAILED", "NET.EGRESS_BLOCKED")


def test_mysql_deadline_cuts_off_a_trickling_server(monkeypatch):
    import socket
    import threading
    import time
    from udcp import dbprobe
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    port = srv.getsockname()[1]

    def trickle():  # declares a 1000-byte packet, then sends one byte every 0.5s (each read stays under its timeout)
        c, _ = srv.accept()
        try:
            c.sendall(b"\xe8\x03\x00\x00")
            for _ in range(40):
                c.sendall(b"x")
                time.sleep(0.5)
        except OSError:
            pass
        finally:
            c.close()
    threading.Thread(target=trickle, daemon=True).start()
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    monkeypatch.setattr(dbprobe, "MYSQL_DEADLINE", 1.5)
    started = time.monotonic()
    with pytest.raises(Exception) as e:
        dbprobe.probe_mysql({"host": "127.0.0.1", "port": port, "database": "d", "sslmode": "disable"},
                            {"username": "u", "password": "p"})
    assert time.monotonic() - started < 4
    assert dbprobe.classify_mysql(e.value) == ("TIMEOUT", "TIMEOUT.CONNECT")
    srv.close()


def test_mysql_login_size_is_capped():
    from udcp.dbprobe import MYSQL_MAX_LOGIN_BYTES, UnsafeAuth, _MySQL
    conn = _MySQL.__new__(_MySQL)
    with pytest.raises(UnsafeAuth):
        conn._read_bytes(MYSQL_MAX_LOGIN_BYTES + 1)



def _self_signed_pem() -> str:
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "udcp test CA")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM).decode()


def test_private_ca_is_validated_stored_and_binds_the_password(ws):
    owner, tid = ws
    base = {"preset": "aiven_pg", "name": "ca-" + os.urandom(3).hex(), "secret": {"username": "u", "password": "p"}}
    cfg = {"host": "pg-x.aivencloud.com", "database": "defaultdb"}
    r = client.post("/api/v1/connections", headers=h(owner, tid), json=base | {"config": cfg})
    assert r.json()["error_code"] == "VAL.INVALID_INPUT"  # Aiven gives every service its own port
    r = client.post("/api/v1/connections", headers=h(owner, tid),
                    json=base | {"config": cfg | {"port": 12345, "ca_pem": "not a cert"}})
    assert r.json()["error_code"] == "VAL.INVALID_INPUT"
    pem = _self_signed_pem()
    c = client.post("/api/v1/connections", headers=h(owner, tid),
                    json=base | {"config": cfg | {"port": 12345, "ca_pem": pem}}).json()
    assert c["config"]["sslmode"] == "require" and c["config"]["ca_pem"].startswith("-----BEGIN CERTIFICATE-----")
    r = client.patch(f"/api/v1/connections/{c['id']}", headers=h(owner, tid),
                     json={"config": cfg | {"port": 12345, "ca_pem": _self_signed_pem()}})
    assert r.json()["state"] == "NOT_CONFIGURED"  # trusting another CA could let someone else answer: key destroyed


def test_private_ca_with_require_asks_libpq_for_verify_ca(monkeypatch):
    seen = {}
    monkeypatch.setattr(dbprobe.egress, "pin", lambda *a, **k: "203.0.113.7")
    monkeypatch.setattr(dbprobe.psycopg, "connect", lambda **kw: seen.update(kw) or type("C", (), {"close": lambda s: None})())
    dbprobe.probe({"host": "db.example.com", "port": 5432, "database": "d", "sslmode": "require",
                   "ca_pem": _self_signed_pem()}, {"username": "u", "password": "p"})
    assert seen["sslmode"] == "verify-ca" and seen["sslrootcert"].endswith(".pem")
    assert seen["require_auth"] == "scram-sha-256"
