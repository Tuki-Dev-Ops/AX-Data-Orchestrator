"""MongoDB connections end to end: real SCRAM-SHA-256 logins against the fixtures-profile mongo, and fake servers."""
import json
import os
import socket
import struct
import threading

import pytest
from hypothesis import given, settings, strategies as st

import kc
from test_connections import client, run_test, user  # noqa: F401  (user is a fixture)
from test_members import h, workspace
from udcp import dbprobe, mongoprobe

pytestmark = pytest.mark.skipif(not kc.reachable(), reason="SKIPPED: Keycloak not reachable (make up)")
PORT = int(os.environ.get("MONGO_FIXTURE_PORT", "27018"))
PASSWORD = os.environ.get("MONGO_FIXTURE_PASSWORD")
need_fixture = pytest.mark.skipif(not PASSWORD, reason="SKIPPED: MONGO_FIXTURE_PASSWORD not set (make env, make fixtures)")


def conn(owner, tid, config, password="x", preset="mongodb", username="udcp_fixture", status=201):
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": preset, "name": f"m-{os.urandom(3).hex()}", "config": config,
        "secret": {"username": username, "password": password}})
    assert r.status_code == status, r.text
    return r.json()


def result(owner, tid, cid):
    res = run_test(owner, tid, cid)
    return res["result"], res["error_code"]


@pytest.fixture
def ws(user, monkeypatch):  # noqa: F811
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{PORT}")
    owner = user()
    return owner, workspace(owner)


def local(**kw):
    return {"host": "127.0.0.1", "port": PORT, "sslmode": "disable"} | kw


@need_fixture
def test_mongodb_real_login_connects_and_password_is_write_only(ws):
    owner, tid = ws
    c = conn(owner, tid, local(), PASSWORD)
    assert PASSWORD not in json.dumps(c) and c["config"]["database"] == "admin"
    assert result(owner, tid, c["id"]) == ("CONNECTED", None)


@need_fixture
@pytest.mark.parametrize("kw,state,code", [
    (dict(password="wrong-password"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (dict(username="nobody"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (dict(database="fixture"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),  # the user lives in admin, not here
    (dict(sslmode="verify-full"), "CONNECTION_FAILED", "NET.TLS_FAILED"),    # the fixture has no TLS
])
def test_mongodb_result_codes(ws, kw, state, code):
    owner, tid = ws
    cfg = local(**{k: v for k, v in kw.items() if k in ("database", "sslmode")})
    c = conn(owner, tid, cfg, kw.get("password", PASSWORD), username=kw.get("username", "udcp_fixture"))
    assert result(owner, tid, c["id"]) == (state, code)


def test_mongodb_egress_blocked(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    assert result(owner, tid, conn(owner, tid, {"host": "10.0.0.5"})["id"]) == ("CONNECTION_FAILED", "NET.EGRESS_BLOCKED")


# ---- fake servers: what a non-MongoDB, or a MongoDB that does not know the password, gets ----------------------

def _reply(rid: int, doc: dict) -> bytes:
    body = struct.pack("<I", 0) + b"\x00" + mongoprobe._enc(doc)
    return struct.pack("<iiii", 16 + len(body), 1, rid, mongoprobe.OP_MSG) + body


def _fake_mongo(answer):
    """One-shot server: answer(request_doc) returns the reply document, raw bytes, or None to stay silent."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def serve():
        c, _ = srv.accept()
        try:
            while head := c.recv(16):
                length, rid = struct.unpack_from("<ii", head)
                rest = c.recv(length - 16)
                out = answer(mongoprobe._dec(rest[5:]))
                if out is None:
                    threading.Event().wait(3)
                    break
                c.sendall(out if isinstance(out, bytes) else _reply(rid, out))
        except (OSError, struct.error):
            pass
        c.close()
        srv.close()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


def _scram_liar(iterations=4096):
    """Plays SCRAM but cannot know the password: its final signature is made up."""
    def answer(req):
        if "saslStart" in req:
            cnonce = req["payload"].decode().split("r=", 1)[1]
            return {"ok": 1, "conversationId": 1, "done": False,
                    "payload": f"r={cnonce}srv,s=c2FsdHNhbHQ=,i={iterations}".encode()}
        return {"ok": 1, "conversationId": 1, "done": True, "payload": b"v=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="}
    return answer


@pytest.mark.parametrize("answer,state,code", [
    (lambda req: None, "TIMEOUT", "TIMEOUT.CONNECT"),                                     # silent: our deadline ends it
    (lambda req: b"HTTP/1.1 400 Bad Request\r\n\r\n", "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),  # not MongoDB
    (lambda req: {"ok": 1}, "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),             # "ok" without SCRAM
    (_scram_liar(), "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),                    # forged server signature
    (_scram_liar(iterations=10**8), "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),    # CPU bomb refused
    (lambda req: {"ok": 0, "code": 8000, "codeName": "AtlasError", "errmsg": "bad auth : authentication failed"},
     "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (lambda req: {"ok": 0, "code": 334, "errmsg": "no SCRAM-SHA-256 credentials"}, "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
])
def test_mongodb_fake_servers(user, monkeypatch, answer, state, code):  # noqa: F811
    monkeypatch.setattr(mongoprobe, "DEADLINE", 1.0)
    port = _fake_mongo(answer)
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    owner = user()
    tid = workspace(owner)
    assert result(owner, tid, conn(owner, tid, local(port=port))["id"]) == (state, code)


# ---- config, SRV, SASLprep, BSON ---------------------------------------------------------------------------------

def test_mongodb_config_validation(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    c = conn(owner, tid, {"host": "Cluster0.abcde.mongodb.net"}, preset="mongodb_atlas")
    assert c["config"] == {"host": "cluster0.abcde.mongodb.net", "port": 27017, "sslmode": "verify-full",
                           "database": "admin", "srv": True}
    conn(owner, tid, {"host": "cluster0.abcde.mongodb.net", "port": 27017}, preset="mongodb_atlas", status=422)  # SRV: no port
    conn(owner, tid, {"host": "mongodb.net"}, preset="mongodb_atlas", status=422)          # SRV needs a parent domain
    conn(owner, tid, {"host": "m.example.com", "sslmode": "require"}, status=422)
    conn(owner, tid, {"host": "r.example.com", "srv": True}, preset="redis", username="default", status=422)


class _Srv:
    def __init__(self, target, port=27017, priority=0, weight=0):
        import dns.name
        self.target, self.port, self.priority, self.weight = dns.name.from_text(target), port, priority, weight


def test_srv_targets_must_sit_under_the_parent_domain(monkeypatch):
    import dns.resolver
    answers = [_Srv("evil.attacker.com."), _Srv("shard-00-01.abcde.mongodb.net.", 27017, priority=1)]
    monkeypatch.setattr(dns.resolver, "resolve", lambda *a, **k: answers)
    cfg = {"host": "cluster0.abcde.mongodb.net", "port": 27017, "srv": True}
    assert mongoprobe._target(cfg, 1e18) == ("shard-00-01.abcde.mongodb.net", 27017)
    answers.pop()
    with pytest.raises(socket.gaierror):
        mongoprobe._target(cfg, 1e18)


def test_saslprep():
    assert mongoprobe._saslprep("plain-ASCII_pw!") == "plain-ASCII_pw!"
    assert mongoprobe._saslprep("I­X") == "IX"            # RFC 4013 example: soft hyphen mapped to nothing
    assert mongoprobe._saslprep("a b") == "a b"           # non-ASCII space mapped to space
    assert mongoprobe._saslprep("Ⅸ") == "IX"              # NFKC
    with pytest.raises(dbprobe.BadCredential):
        mongoprobe._saslprep("\u0007")                         # control character prohibited


def test_bson_round_trip():
    doc = {"s": "가나", "i": -5, "b": True, "bin": b"\x00\xff", "d": {"x": 1}}
    assert mongoprobe._dec(mongoprobe._enc(doc)) == doc


@settings(max_examples=300, deadline=None)
@given(st.binary(max_size=200))
def test_bson_reader_fails_closed_on_garbage(data):
    try:
        mongoprobe._dec(data)
    except (mongoprobe.MongoReply, ValueError, IndexError, struct.error):
        pass  # exactly the exceptions probe() turns into NET.UNEXPECTED_RESPONSE


def test_slow_dns_is_cut_at_the_dns_timeout(monkeypatch):
    import time

    from udcp import egress
    monkeypatch.setattr(egress, "DNS_TIMEOUT", 0.3)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: time.sleep(3))
    t = time.monotonic()
    with pytest.raises(socket.gaierror):
        egress.pin("slow.example.com", 27017, plain=False)
    assert time.monotonic() - t < 1


def test_lone_surrogate_in_username_is_a_config_error(monkeypatch):
    port = _fake_mongo(lambda req: None)
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    monkeypatch.setattr(mongoprobe, "DEADLINE", 1.0)
    with pytest.raises(dbprobe.BadCredential):
        mongoprobe.probe(local(port=port, database="admin"), {"username": "a\ud800", "password": "x"})
