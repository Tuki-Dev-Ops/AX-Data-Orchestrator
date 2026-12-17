"""SQL Server connections end to end: real TDS 7.4 logins against the fixtures-profile SQL Server 2022, and fakes."""
import json
import os
import socket
import ssl
import struct
import threading

import pytest
from hypothesis import given, settings, strategies as st

import kc
from test_connections import client, run_test, user  # noqa: F401  (user is a fixture)
from test_members import h, workspace
from udcp import dbprobe, mssqlprobe

pytestmark = pytest.mark.skipif(not kc.reachable(), reason="SKIPPED: Keycloak not reachable (make up)")
PORT = int(os.environ.get("MSSQL_FIXTURE_PORT", "14333"))
PASSWORD = os.environ.get("MSSQL_FIXTURE_PASSWORD")
need_fixture = pytest.mark.skipif(not PASSWORD, reason="SKIPPED: MSSQL_FIXTURE_PASSWORD not set (make env, make fixtures)")


def conn(owner, tid, config, password="x", preset="sqlserver", username="sa", status=201):
    r = client.post("/api/v1/connections", headers=h(owner, tid), json={
        "preset": preset, "name": f"q-{os.urandom(3).hex()}", "config": config,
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
def test_sqlserver_real_login_connects_and_password_is_write_only(ws):
    owner, tid = ws
    c = conn(owner, tid, local(), PASSWORD)
    assert PASSWORD not in json.dumps(c) and c["config"]["database"] == "master"
    assert result(owner, tid, c["id"]) == ("CONNECTED", None)


@need_fixture
@pytest.mark.parametrize("kw,state,code", [
    (dict(password="wrong-password"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (dict(username="nobody"), "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    (dict(database="no_such_db"), "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),   # error 4060
    (dict(sslmode="verify-full"), "CONNECTION_FAILED", "NET.TLS_FAILED"),        # the fixture's certificate is self-signed
])
def test_sqlserver_result_codes(ws, kw, state, code):
    owner, tid = ws
    cfg = local(**{k: v for k, v in kw.items() if k in ("database", "sslmode")})
    c = conn(owner, tid, cfg, kw.get("password", PASSWORD), username=kw.get("username", "sa"))
    assert result(owner, tid, c["id"]) == (state, code)


@need_fixture
@pytest.mark.parametrize("password,state", [(None, "CONNECTED"), ("wrong-password", "AUTH_FAILED")])
def test_sqlserver_login_over_tls_inside_tds(ws, monkeypatch, password, state):
    """The real TLS-in-PRELOGIN handshake and an encrypted LOGIN7. Only certificate trust is relaxed here (the
    fixture's certificate is self-signed for its container name); verification itself is the shared default context,
    and the test above shows it rejects this certificate."""
    def unverified(cfg):
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        return ctx
    monkeypatch.setattr(mssqlprobe, "_context", unverified)
    owner, tid = ws
    c = conn(owner, tid, local(sslmode="verify-full"), password or PASSWORD)
    assert result(owner, tid, c["id"])[0] == state


def test_sqlserver_egress_blocked(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    assert result(owner, tid, conn(owner, tid, {"host": "10.0.0.5"})["id"]) == ("CONNECTION_FAILED", "NET.EGRESS_BLOCKED")


# ---- fake servers --------------------------------------------------------------------------------------------

def _reply(payload: bytes) -> bytes:
    return struct.pack(">BBHHBB", mssqlprobe.REPLY, 1, 8 + len(payload), 0, 1, 0) + payload


def _fake(answers):
    """One-shot server: answers[n] is the raw reply to the n-th client message, None to stay silent."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def serve():
        c, _ = srv.accept()
        try:
            for out in answers:
                c.recv(65536)
                if out is None:
                    threading.Event().wait(3)
                    break
                c.sendall(out)
        except OSError:
            pass
        c.close()
        srv.close()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


NOT_SUP = _reply(mssqlprobe._prelogin(mssqlprobe.ENCRYPT_NOT_SUP))
REQ = _reply(mssqlprobe._prelogin(mssqlprobe.ENCRYPT_REQ))
DONE = b"\xfd" + b"\x00" * 12


def _error(number: int) -> bytes:
    body = struct.pack("<iBB", number, 1, 14) + struct.pack("<H", 0) + b"\x00\x00" + struct.pack("<i", 1)
    return b"\xaa" + struct.pack("<H", len(body)) + body


def _loginack() -> bytes:
    body = b"\x01" + struct.pack(">I", 0x74000004) + b"\x00" + b"\x10\x00\x00\x00\x00"
    return b"\xad" + struct.pack("<H", len(body)) + body


@pytest.mark.parametrize("answers,cfg,state,code", [
    ([None], {}, "TIMEOUT", "TIMEOUT.CONNECT"),                                                     # silent
    ([b"HTTP/1.1 400 Bad Request\r\n\r\n"], {}, "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),    # not TDS
    ([REQ], {}, "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),                    # server insists on encryption
    ([NOT_SUP], {"sslmode": "verify-full"}, "CONNECTION_FAILED", "NET.TLS_FAILED"),  # cannot encrypt: never downgrade
    ([NOT_SUP, _reply(DONE)], {}, "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),   # no LOGINACK: not a login
    ([NOT_SUP, _reply(_error(40615) + DONE)], {}, "PERMISSION_DENIED", "PERM.DENIED"),  # Azure firewall
    ([NOT_SUP, _reply(b"\x99junk")], {}, "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),
    ([NOT_SUP, _reply(_loginack() + b"\xfd\x02" + b"\x00" * 10)], {}, "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),  # DONE says error
    ([NOT_SUP, _reply(_loginack() + b"\xfd\x00")], {}, "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"),  # truncated DONE
])
def test_sqlserver_fake_servers(user, monkeypatch, answers, cfg, state, code):  # noqa: F811
    monkeypatch.setattr(mssqlprobe, "DEADLINE", 1.0)
    port = _fake(answers)
    monkeypatch.setenv("UDCP_EGRESS_ALLOWLIST", f"127.0.0.1:{port}")
    owner = user()
    tid = workspace(owner)
    assert result(owner, tid, conn(owner, tid, local(port=port) | cfg)["id"]) == (state, code)


# ---- config and parsers --------------------------------------------------------------------------------------

def test_sqlserver_config_validation(user):  # noqa: F811
    owner = user()
    tid = workspace(owner)
    c = conn(owner, tid, {"host": "MyServer.database.windows.net", "database": "app"}, preset="azure_sql")
    assert c["config"] == {"host": "myserver.database.windows.net", "port": 1433, "sslmode": "verify-full", "database": "app"}
    conn(owner, tid, {"host": "sql.example.com", "sslmode": "require"}, status=422)
    conn(owner, tid, {"host": "sql.example.com", "srv": True}, status=422)


def test_login7_layout():
    pkt = mssqlprobe._login7("h", "sa", "ab", "master")
    assert struct.unpack_from("<I", pkt)[0] == len(pkt) and struct.unpack_from("<I", pkt, 4)[0] == 0x74000004
    off, ln = struct.unpack_from("<HH", pkt, 36 + 8)  # third pair: password
    raw = pkt[off:off + ln * 2]
    assert bytes(((((b ^ 0xA5) << 4) & 0xF0) | ((b ^ 0xA5) >> 4)) for b in raw) == "ab".encode("utf-16-le")


def test_long_password_spans_packets():
    sent = []
    wire = mssqlprobe._Wire(None, 0)
    wire.write = sent.append
    wire.send(mssqlprobe.LOGIN7, mssqlprobe._login7("h", "sa", "p" * 5000, "master"))
    assert len(sent) == 3 and [p[1] for p in sent] == [0, 0, 1] and all(len(p) <= mssqlprobe.PACKET for p in sent)


def test_surrogate_credential_is_a_config_error():
    with pytest.raises(dbprobe.BadCredential):
        mssqlprobe.probe(local(database="master"), {"username": "a\ud800", "password": "x"})


@settings(max_examples=300, deadline=None)
@given(st.binary(max_size=200))
def test_token_reader_fails_closed_on_garbage(data):
    try:
        mssqlprobe._tokens(data)
    except (mssqlprobe.MssqlReply, IndexError, struct.error):
        pass  # what probe() turns into a classified failure; CONNECTED needs a real LOGINACK and no ERROR
