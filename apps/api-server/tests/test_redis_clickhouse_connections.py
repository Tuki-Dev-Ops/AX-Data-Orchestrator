"""Redis (Valkey in the core stack) and ClickHouse (fixtures profile) connections end to end: real logins."""
import json
import os
import socket
import threading

import pytest

import kc
from test_connections import client, run_test, user  # noqa: F401  (user is a fixture)
from test_members import h, workspace
from udcp import dbprobe

pytestmark = pytest.mark.skipif(not kc.reachable(), reason="SKIPPED: Keycloak not reachable (make up)")
VALKEY_PORT = int(os.environ.get("VALKEY_PORT", "16379"))
VALKEY_PASSWORD = os.environ.get("VALKEY_PASSWORD")
CH_PORT = int(os.environ.get("CLICKHOUSE_FIXTURE_PORT", "18123"))
CH_PASSWORD = os.environ.get("CLICKHOUSE_FIXTURE_PASSWORD")


@pytest.fixture
def ws(user, monkeypatch):  # noqa: F811
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{VALKEY_PORT},127.0.0.1:{CH_PORT}")
    owner = user()
    return owner, workspace(owner)


def conn(owner, tid, preset, config, username, password, status=201):
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": preset, "name": f"c-{os.urandom(3).hex()}", "config": config,
        "secret": {"username": username, "password": password}})
    assert r.status_code == status, r.text
    return r.json()


def redis(owner, tid, password, sslmode="disable", host="127.0.0.1", port=None, **kw):
    return conn(owner, tid, "redis", {"host": host, "port": port or VALKEY_PORT, "sslmode": sslmode}, "default", password, **kw)


def clickhouse(owner, tid, password, database="fixture", **kw):
    return conn(owner, tid, "clickhouse", {"host": "127.0.0.1", "port": CH_PORT, "database": database, "sslmode": "disable"},
                "udcp_fixture", password, **kw)


# ---- Redis -------------------------------------------------------------------------------------------------------

@pytest.mark.skipif(not VALKEY_PASSWORD, reason="SKIPPED: VALKEY_PASSWORD not set (make env)")
def test_redis_real_login_connects_and_password_is_write_only(ws):
    owner, tid = ws
    c = redis(owner, tid, VALKEY_PASSWORD)
    assert VALKEY_PASSWORD not in json.dumps(c)
    assert (r := run_test(owner, tid, c["id"]))["result"] == "CONNECTED", r


@pytest.mark.parametrize("kw,state,code", [
    (dict(password="wrong-password"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (dict(password="x", sslmode="verify-full"), "CONNECTION_FAILED", "NET.TLS_FAILED"),  # local Valkey has no TLS
])
def test_redis_result_codes(ws, kw, state, code):
    owner, tid = ws
    res = run_test(owner, tid, redis(owner, tid, **kw)["id"])
    assert (res["result"], res["error_code"]) == (state, code)


@pytest.mark.parametrize("host,sslmode", [("127.0.0.1", "verify-full"), ("10.0.0.5", "verify-full"), ("redis.example.com", "disable")])
def test_redis_egress_blocked(user, host, sslmode):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    res = run_test(owner, tid, redis(owner, tid, "x", host=host, sslmode=sslmode)["id"])
    assert (res["result"], res["error_code"]) == ("CONNECTION_FAILED", "NET.EGRESS_BLOCKED")


def _fake_server(reply: bytes | None):
    """One-shot TCP server on 127.0.0.1: sends `reply` after the first command, or stays silent if None."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def serve():
        c, _ = srv.accept()
        c.recv(4096)
        if reply is not None:
            c.sendall(reply)
        threading.Event().wait(3)
        c.close()
        srv.close()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


@pytest.mark.parametrize("reply,state,code", [
    (None, "TIMEOUT", "TIMEOUT.CONNECT"),                              # silent server: our deadline ends it
    (b"x" * 5000, "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),     # endless line: capped, not buffered forever
    (b"HTTP/1.1 400 Bad Request\r\n", "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),  # not Redis at all
])
def test_redis_misbehaving_servers(user, monkeypatch, reply, state, code):  # noqa: F811
    monkeypatch.setattr(dbprobe, "REDIS_DEADLINE", 1.0)
    port = _fake_server(reply)
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    owner = user()
    tid = workspace(owner)
    res = run_test(owner, tid, redis(owner, tid, "x", port=port)["id"])
    assert (res["result"], res["error_code"]) == (state, code)


def test_redis_reply_classification():
    R = dbprobe.RedisReply
    assert dbprobe.classify_redis(R(b"-NOPERM this user has no permissions")) == ("PERMISSION_DENIED", "PERM.DENIED")
    assert dbprobe.classify_redis(R(b"-NOAUTH Authentication required.")) == ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS")
    assert dbprobe.classify_redis(R(b"-ERR invalid password")) == ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS")
    # no auth on the server: the key was never checked, so this is not CONNECTED (rule 1)
    assert dbprobe.classify_redis(R(b"-ERR AUTH <password> called without any password configured for the default user."
                                    )) == ("CONNECTION_FAILED", "VAL.INVALID_CONFIG")


def test_redis_config_validation(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    conn(owner, tid, "redis", {"host": "r.example.com", "database": "0"}, "default", "x", status=422)
    conn(owner, tid, "redis", {"host": "r.example.com", "sslmode": "require"}, "default", "x", status=422)
    conn(owner, tid, "aiven_valkey", {"host": "valkey-x.aivencloud.com"}, "default", "x", status=422)  # port required
    c = conn(owner, tid, "upstash_redis", {"host": "x-1.upstash.io"}, "default", "x")
    assert c["config"] == {"host": "x-1.upstash.io", "port": 6379, "sslmode": "verify-full"}


# ---- ClickHouse --------------------------------------------------------------------------------------------------

@pytest.mark.skipif(not CH_PASSWORD, reason="SKIPPED: CLICKHOUSE_FIXTURE_PASSWORD not set (make env, make fixtures)")
@pytest.mark.parametrize("kw,state,code", [
    (dict(), "CONNECTED", None),
    (dict(password="wrong-password"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (dict(database="no_such_db"), "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
])
def test_clickhouse_real_results(ws, kw, state, code):
    owner, tid = ws
    c = clickhouse(owner, tid, kw.pop("password", CH_PASSWORD), **kw)
    assert CH_PASSWORD not in json.dumps(c)
    res = run_test(owner, tid, c["id"])
    assert (res["result"], res["error_code"]) == (state, code), res


def test_clickhouse_config_and_classification(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    c = conn(owner, tid, "clickhouse_cloud", {"host": "abc.ap-northeast-1.aws.clickhouse.cloud"}, "default", "x")
    assert c["config"] == {"host": "abc.ap-northeast-1.aws.clickhouse.cloud", "port": 8443, "sslmode": "verify-full",
                           "database": "default"}
    conn(owner, tid, "clickhouse", {"host": "ch.example.com", "ca_pem": "-----BEGIN CERTIFICATE-----"}, "default", "x", status=422)
    assert dbprobe.classify_clickhouse(200, b"<html>captive portal</html>") == ("CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE")
    assert dbprobe.classify_clickhouse(403, b"Code: 497. DB::Exception: ACCESS_DENIED") == ("PERMISSION_DENIED", "PERM.DENIED")
    assert dbprobe.classify_clickhouse(200, b"1\n", {"server": "nginx"})[1] == "NET.UNEXPECTED_RESPONSE"  # not ClickHouse
    assert dbprobe.classify_clickhouse(200, b"1\n", {"x-clickhouse-summary": "{}"}) == ("CONNECTED", None)


@pytest.mark.skipif(not CH_PASSWORD, reason="SKIPPED: CLICKHOUSE_FIXTURE_PASSWORD not set (make env, make fixtures)")
def test_clickhouse_header_unsafe_credential_is_a_config_error(ws):
    owner, tid = ws
    res = run_test(owner, tid, clickhouse(owner, tid, "pa\nss")["id"])
    assert (res["result"], res["error_code"]) == ("CONNECTION_FAILED", "VAL.INVALID_CONFIG")


def _tls_redis(tmp_path):
    """One-shot TLS RESP server on 127.0.0.1 with a self-signed cert for that IP: answers AUTH and PING like Redis.

    Upstash and Aiven only speak TLS; the local Valkey is plaintext, so this is how the TLS success path is tested."""
    import ipaddress
    import ssl
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "udcp test redis")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(2).not_valid_before(now).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .sign(key, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM)
    (tmp_path / "c.pem").write_bytes(pem)
    (tmp_path / "k.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                       serialization.NoEncryption()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(tmp_path / "c.pem", tmp_path / "k.pem")
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def serve():
        raw, _ = srv.accept()
        try:
            c = ctx.wrap_socket(raw, server_side=True)
            c.recv(4096)
            c.sendall(b"+OK\r\n")
            c.recv(4096)
            c.sendall(b"+PONG\r\n")
            threading.Event().wait(1)
            c.close()
        except (OSError, ssl.SSLError):
            raw.close()  # the untrusted-certificate case: the client aborts the handshake
        srv.close()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1], pem.decode()


@pytest.mark.parametrize("with_ca,state,code", [(True, "CONNECTED", None), (False, "CONNECTION_FAILED", "NET.TLS_FAILED")])
def test_redis_tls_with_private_ca(user, monkeypatch, tmp_path, with_ca, state, code):  # noqa: F811
    port, pem = _tls_redis(tmp_path)
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    owner = user()
    tid = workspace(owner)
    cfg = {"host": "127.0.0.1", "port": port, "sslmode": "verify-full"} | ({"ca_pem": pem} if with_ca else {})
    res = run_test(owner, tid, conn(owner, tid, "redis", cfg, "default", "x")["id"])
    assert (res["result"], res["error_code"]) == (state, code)


def _http_server(handler):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def run():
        c, _ = srv.accept()
        c.recv(4096)
        try:
            handler(c)
        except OSError:
            pass
        finally:
            c.close()
            srv.close()
    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def test_egress_slow_headers_hit_the_hard_deadline(monkeypatch):
    import time

    import httpx

    from udcp import egress

    def drip(c):  # each byte arrives inside the per-read timeout, but the whole reply never finishes in time
        for b in b"HTTP/1.1 200 OK\r\nX-Pad: " + b"a" * 200:
            c.sendall(bytes([b]))
            time.sleep(0.05)
    port = _http_server(drip)
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    monkeypatch.setattr(egress, "DEADLINE", 1.0)
    t = time.monotonic()
    with pytest.raises(httpx.TimeoutException):
        egress.get(f"http://127.0.0.1:{port}/", {})
    assert time.monotonic() - t < 3


def test_egress_asks_for_identity_and_returns_raw_bytes(monkeypatch):
    import gzip

    from udcp import egress
    bomb = gzip.compress(b"\0" * 5_000_000)

    def reply(c):
        c.sendall(b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nX-ClickHouse-Summary: {}\r\n"
                  b"Content-Length: %d\r\n\r\n" % len(bomb) + bomb)
    port = _http_server(reply)
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    r = egress.get(f"http://127.0.0.1:{port}/", {"Accept-Encoding": "gzip"})
    assert len(r.body) <= egress.MAX_BODY and r.body[:2] == b"\x1f\x8b"  # never inflated
    assert "x-clickhouse-summary" in r.headers
