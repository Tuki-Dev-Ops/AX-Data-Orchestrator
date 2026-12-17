"""Database connection tests: PostgreSQL and MySQL log in and disconnect (no queries of ours; PyMySQL sends SET
NAMES), Redis sends AUTH and PING, ClickHouse runs SELECT 1 over its HTTP interface.

The host goes through the same egress guard as HTTP (egress.pin): resolved once, connected by IP (hostaddr) while
TLS still verifies and sends SNI for the name, private addresses and unencrypted traffic only when allowlisted.
"""
import os
import re
import socket
import ssl
import tempfile
import threading
import time
from contextlib import contextmanager
from urllib.parse import urlencode

import psycopg
import pymysql

from . import egress

SSLMODES = ("verify-full", "require", "disable")
# libpq reads PGSERVICE, PGSSLROOTCERT, PGREQUIREAUTH, ... from the environment; none may steer a tenant's test.
# (Our own settings are PG_<NAME>, which libpq ignores.)
for _k in [k for k in os.environ if re.match(r"PG[A-Z]", k)]:
    del os.environ[_k]
# libpq connection errors carry no SQLSTATE, so they are matched on the server/libpq message text.
# shortcut: English messages only; a server with localized lc_messages lands on DB.CONNECTION_FAILED.
# Upgrade when psycopg exposes the startup-packet SQLSTATE.
MESSAGES = (
    ("authentication method requirement", "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),  # require_auth refused
    ("password authentication failed", "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    ("no pg_hba.conf entry", "PERMISSION_DENIED", "PERM.DENIED"),
    ("permission denied", "PERMISSION_DENIED", "PERM.DENIED"),
    ("too many connections", "RATE_LIMITED", "RATE.LIMITED"),
    ("does not exist", "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
    ("SSL", "CONNECTION_FAILED", "NET.TLS_FAILED"),
    ("certificate", "CONNECTION_FAILED", "NET.TLS_FAILED"),
    ("Connection refused", "CONNECTION_FAILED", "NET.CONNECT_REFUSED"),
    ("timeout expired", "TIMEOUT", "TIMEOUT.CONNECT"),
)


def probe(cfg: dict, secret: dict) -> None:
    ip = egress.pin(cfg["host"], cfg["port"], plain=cfg["sslmode"] == "disable")
    kw = dict(host=cfg["host"], hostaddr=ip, port=cfg["port"], dbname=cfg["database"], user=secret["username"],
              password=secret["password"], sslmode=cfg["sslmode"], connect_timeout=5, gssencmode="disable",
              sslcertmode="disable",  # never offer this server's own client certificate to a user-chosen host
              passfile="/dev/null", application_name="udcp-connection-test",
              # The server must not pick cleartext/GSS auth; md5 only when the server's certificate was verified.
              require_auth="scram-sha-256,md5" if cfg["sslmode"] == "verify-full" else "scram-sha-256")
    # A successful login proves the credentials. No query is sent: once logged in, only the server would bound it,
    # while connect_timeout bounds the whole login on our side.
    if cfg.get("ca_pem"):  # private CA (Supabase, Aiven, ...): libpq takes it as a file
        if cfg["sslmode"] == "require":  # say verify-ca outright instead of relying on libpq's implicit upgrade
            kw["sslmode"] = "verify-ca"
        with tempfile.NamedTemporaryFile("w", suffix=".pem") as f:
            f.write(cfg["ca_pem"])
            f.flush()
            psycopg.connect(**kw, sslrootcert=f.name, autocommit=True).close()
        return
    if cfg["sslmode"] == "verify-full":
        kw["sslrootcert"] = "system"
    psycopg.connect(**kw, autocommit=True).close()


# ---- MySQL --------------------------------------------------------------------------------------------------------
# MySQL offers verify-full or disable only: caching_sha2's full-auth path sends the password itself over TLS, so TLS
# without certificate checks ("require") would hand it to a man in the middle.
MYSQL_SSLMODES = ("verify-full", "disable")
MYSQL_DEADLINE = 10.0  # wall clock for the whole login; per-read timeouts alone let a trickling server hold a worker
# Plugins that would send the password as-is (or that we cannot vet) are refused before anything is sent.
MYSQL_UNSAFE = {b"mysql_clear_password", b"dialog", b"mysql_old_password"}
MYSQL_ERRORS = {1045: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"), 1044: ("PERMISSION_DENIED", "PERM.DENIED"),
                1049: ("CONNECTION_FAILED", "VAL.INVALID_CONFIG"), 1040: ("RATE_LIMITED", "RATE.LIMITED"),
                1130: ("PERMISSION_DENIED", "PERM.DENIED")}  # 1130: host not allowed to connect


class UnsafeAuth(Exception):
    """The server asked for an auth method that would reveal the password."""


MYSQL_MAX_LOGIN_BYTES = 1024 * 1024  # a login is a few KB; a server streaming packets must not fill our memory


class _MySQL(pymysql.connections.Connection):
    _read_total = 0

    def _process_auth(self, plugin_name, auth_packet, handler=None):
        if plugin_name in MYSQL_UNSAFE:
            raise UnsafeAuth(plugin_name.decode(errors="replace"))
        return super()._process_auth(plugin_name, auth_packet, handler)

    # caching_sha2 full auth / sha256_password without TLS encrypt the password to a public key the server sends;
    # that server (or anyone in the path) holds the private key. Every such path stores the key here, so refuse it.
    @property
    def server_public_key(self):
        return self.__dict__.get("_spk")

    @server_public_key.setter
    def server_public_key(self, key):
        if key is not None and not getattr(self, "_secure", False):
            raise UnsafeAuth("public-key password exchange without TLS")
        self.__dict__["_spk"] = key

    def _read_bytes(self, num_bytes):
        self._read_total += num_bytes
        if self._read_total > MYSQL_MAX_LOGIN_BYTES:
            raise UnsafeAuth("login exchange too large")
        return super()._read_bytes(num_bytes)


def probe_mysql(cfg: dict, secret: dict) -> None:
    ip = egress.pin(cfg["host"], cfg["port"], plain=cfg["sslmode"] == "disable")
    tls = {"ssl_disabled": True} if cfg["sslmode"] == "disable" else \
        {"ssl": ssl.create_default_context(cadata=cfg.get("ca_pem"))}  # a private CA replaces the system roots
    # We open the socket to the pinned IP ourselves (no second DNS lookup); TLS still checks the host name.
    sock = socket.create_connection((ip, cfg["port"]), timeout=5)
    killer = sock.dup()  # TLS wrapping detaches `sock`; a dup of the same connection can still shut it down
    fired = threading.Event()

    def stop():
        fired.set()
        try:
            killer.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    timer = threading.Timer(MYSQL_DEADLINE, stop)
    timer.start()
    try:
        conn = _MySQL(host=cfg["host"], port=cfg["port"], user=secret["username"], password=secret["password"],
                      database=cfg["database"], connect_timeout=5, read_timeout=5, write_timeout=5,
                      local_infile=False, defer_connect=True, program_name="udcp-connection-test", **tls)
        conn.connect(sock)
        conn.close()
    except Exception as e:
        if fired.is_set():
            raise TimeoutError("deadline") from e
        raise
    finally:
        timer.cancel()
        killer.close()
        sock.close()


def classify_mysql(exc: Exception | None) -> tuple[str, str | None]:
    if exc is None:
        return "CONNECTED", None
    if isinstance(exc, egress.Blocked):
        return "CONNECTION_FAILED", "NET.EGRESS_BLOCKED"
    if isinstance(exc, socket.gaierror):
        return "CONNECTION_FAILED", "NET.DNS_FAILED"
    if isinstance(exc, UnsafeAuth):
        return "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
    if isinstance(exc, ssl.SSLError):
        return "CONNECTION_FAILED", "NET.TLS_FAILED"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "TIMEOUT", "TIMEOUT.CONNECT"
    if isinstance(exc, ConnectionRefusedError):
        return "CONNECTION_FAILED", "NET.CONNECT_REFUSED"
    if isinstance(exc, pymysql.err.MySQLError) and exc.args and isinstance(exc.args[0], int):
        if exc.args[0] in MYSQL_ERRORS:
            return MYSQL_ERRORS[exc.args[0]]
        msg = str(exc.args[1:])
        if "SSL" in msg or "CERTIFICATE" in msg.upper():
            return "CONNECTION_FAILED", "NET.TLS_FAILED"
        if "timed out" in msg:
            return "TIMEOUT", "TIMEOUT.CONNECT"
        if "refused" in msg:
            return "CONNECTION_FAILED", "NET.CONNECT_REFUSED"
    if isinstance(exc, OSError):
        return "CONNECTION_FAILED", "NET.RESET"
    return "CONNECTION_FAILED", "DB.CONNECTION_FAILED"


def classify(exc: Exception | None) -> tuple[str, str | None]:
    if exc is None:
        return "CONNECTED", None
    if isinstance(exc, egress.Blocked):
        return "CONNECTION_FAILED", "NET.EGRESS_BLOCKED"
    if isinstance(exc, socket.gaierror):
        return "CONNECTION_FAILED", "NET.DNS_FAILED"
    if isinstance(exc, psycopg.errors.ConnectionTimeout):
        return "TIMEOUT", "TIMEOUT.CONNECT"
    msg = str(exc)
    for needle, state, code in MESSAGES:
        if needle in msg:
            return state, code
    return "CONNECTION_FAILED", "DB.CONNECTION_FAILED"


# ---- Redis / Valkey (RESP) -------------------------------------------------------------------------------------
# Hand-written: two commands need no driver, and our own socket is what lets us connect to the pinned IP.
TLS_ONLY_SSLMODES = MYSQL_SSLMODES  # no "encrypt but don't verify" outside PostgreSQL
REDIS_DEADLINE = 10.0
REDIS_MAX_REPLY = 4096


class RedisReply(Exception):
    """Server answered with something other than success. args[0] is the raw line: classify it, never show it."""


def _resp(*args: str) -> bytes:
    out = [b"*%d\r\n" % len(args)]
    for a in args:
        b = a.encode()
        out.append(b"$%d\r\n%s\r\n" % (len(b), b))
    return b"".join(out)


def _reply_line(sock, deadline: float) -> bytes:
    buf = bytearray()
    while not buf.endswith(b"\r\n"):
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        sock.settimeout(left)
        chunk = sock.recv(1)  # one reply per command; byte reads keep the next reply unread
        if not chunk:
            raise ConnectionResetError
        buf += chunk
        if len(buf) > REDIS_MAX_REPLY:
            raise RedisReply(b"-oversized reply")
    return bytes(buf[:-2])


@contextmanager
def _dial(host: str, port: int, cfg: dict, deadline: float, tls: bool = True):
    """Our own socket to the pinned IP, TLS-verified unless sslmode=disable, cut by a timer at the deadline.
    tls=False: the protocol negotiates TLS itself (SQL Server); the caller must verify it the same way."""
    ip = egress.pin(host, port, plain=cfg["sslmode"] == "disable")
    raw = socket.create_connection((ip, port), timeout=max(0.1, min(5.0, deadline - time.monotonic())))
    sock, killer, timer = raw, None, None
    try:
        killer = raw.dup()  # the TLS socket takes over raw's fd; the timer needs its own handle to cut a slow handshake
        timer = threading.Timer(max(0.0, deadline - time.monotonic()), lambda: _shutdown(killer))
        timer.start()
        if tls and cfg["sslmode"] != "disable":
            try:
                sock = ssl.create_default_context(cadata=cfg.get("ca_pem")).wrap_socket(raw, server_hostname=host)
            except ssl.SSLError:
                raise
            except OSError as e:  # a plaintext server drops the ClientHello: that is a TLS failure, not a reset
                raise ssl.SSLError("handshake failed") from e
        yield sock
    except (OSError, ssl.SSLError):
        if time.monotonic() >= deadline:  # the deadline timer cut the socket: report it as the timeout it is
            raise TimeoutError from None
        raise
    finally:
        if timer:
            timer.cancel()
        sock.close()
        if killer:
            killer.close()


def probe_redis(cfg: dict, secret: dict) -> None:
    deadline = time.monotonic() + REDIS_DEADLINE  # from before DNS, so the whole test is bounded
    with _dial(cfg["host"], cfg["port"], cfg, deadline) as sock:
        sock.sendall(_resp("AUTH", secret.get("username") or "default", secret["password"]))
        line = _reply_line(sock, deadline)
        if line != b"+OK":  # a server without auth answers an error here: the credentials were not checked (rule 1)
            raise RedisReply(line)
        sock.sendall(_resp("PING"))
        line = _reply_line(sock, deadline)
        if line != b"+PONG":
            raise RedisReply(line)


def _shutdown(s: socket.socket) -> None:
    try:
        s.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _network(exc: Exception) -> tuple[str, str] | None:
    if isinstance(exc, egress.Blocked):
        return "CONNECTION_FAILED", "NET.EGRESS_BLOCKED"
    if isinstance(exc, socket.gaierror):
        return "CONNECTION_FAILED", "NET.DNS_FAILED"
    if isinstance(exc, ssl.SSLError):
        return "CONNECTION_FAILED", "NET.TLS_FAILED"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "TIMEOUT", "TIMEOUT.CONNECT"
    if isinstance(exc, ConnectionRefusedError):
        return "CONNECTION_FAILED", "NET.CONNECT_REFUSED"
    return None


def classify_redis(exc: Exception | None) -> tuple[str, str | None]:
    if exc is None:
        return "CONNECTED", None
    if isinstance(exc, RedisReply):
        line = exc.args[0]
        if line.startswith((b"-WRONGPASS", b"-NOAUTH")) or b"invalid password" in line or b"invalid username" in line:
            return "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"
        if line.startswith(b"-NOPERM"):
            return "PERMISSION_DENIED", "PERM.DENIED"
        if b"without any password configured" in line:  # server has no auth: nothing to verify the key against
            return "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
        return "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"  # not a Redis we can talk to (or not Redis at all)
    if net := _network(exc):
        return net
    if isinstance(exc, OSError):
        return "CONNECTION_FAILED", "NET.RESET"
    return "CONNECTION_FAILED", "DB.CONNECTION_FAILED"


# ---- ClickHouse (HTTP interface) -------------------------------------------------------------------------------
# Credentials go in headers, not the URL. SELECT 1 reads nothing; the answer must be exactly 1 to count (rule 1).
CLICKHOUSE_CODES = {516: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"), 192: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
                    194: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"), 497: ("PERMISSION_DENIED", "PERM.DENIED"),
                    81: ("CONNECTION_FAILED", "VAL.INVALID_CONFIG")}


class BadCredential(ValueError):
    """Credential cannot travel in an HTTP header (control or non-ASCII characters)."""


def probe_clickhouse(cfg: dict, secret: dict) -> egress.Reply:
    if not all(v.isascii() and v.isprintable() and v == v.strip() for v in (secret["username"], secret["password"])):
        raise BadCredential
    scheme = "http" if cfg["sslmode"] == "disable" else "https"
    query = urlencode({"query": "SELECT 1", "database": cfg["database"]})
    return egress.get(f"{scheme}://{cfg['host']}:{cfg['port']}/?{query}",
                      {"X-ClickHouse-User": secret["username"], "X-ClickHouse-Key": secret["password"]})


def classify_clickhouse(status: int, body: bytes, headers: dict[str, str] | None = None) -> tuple[str, str | None]:
    clickhouse = any(k.startswith("x-clickhouse-") for k in headers or {})  # any HTTP server can answer "1"
    if status == 200 and body.strip() == b"1" and clickhouse:
        return "CONNECTED", None
    if m := re.search(rb"Code: (\d+)", body[:2048]):
        if hit := CLICKHOUSE_CODES.get(int(m.group(1))):
            return hit
    if status in (401, 403):
        return "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"
    return "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"
