"""SQL Server / Azure SQL connection test (ADR-0011): TDS 7.4 PRELOGIN + LOGIN7 on dbprobe's pinned socket.

Drivers (pymssql/FreeTDS, pytds, ODBC) open their own sockets, which would break the egress rule, so the two messages
are framed by hand. With TLS, the handshake travels inside PRELOGIN packets (the TDS 7.x way) through a memory BIO and
then wraps everything after it, verified like every other probe (system roots or the connection's own CA, host name).
Only a login is attempted; nothing is queried.
"""
import os
import ssl
import struct
import time

from . import dbprobe

DEADLINE = 10.0
MAX_REPLY = 65536
PACKET = 4096
PRELOGIN, LOGIN7, REPLY = 0x12, 0x10, 0x04
ENCRYPT_ON, ENCRYPT_NOT_SUP, ENCRYPT_REQ = 1, 2, 3


class MssqlReply(Exception):
    """args[0] is the server's error number, or a short reason: classify it, never show it."""


def _context(cfg: dict) -> ssl.SSLContext:
    return ssl.create_default_context(cadata=cfg.get("ca_pem"))


class _Wire:
    """TDS packets over the raw socket, or over TLS once _handshake has run."""

    def __init__(self, sock, deadline: float):
        self.sock, self.deadline, self.tls, self.inc, self.out = sock, deadline, None, None, None

    def _recv(self, n: int | None = None) -> bytes:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        self.sock.settimeout(left)
        chunk = self.sock.recv(n or 16384)
        if not chunk:
            raise ConnectionResetError
        return chunk

    def read(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            if self.tls is None:
                buf += self._recv(n - len(buf))
                continue
            try:
                buf += self.tls.read(n - len(buf))
            except ssl.SSLWantReadError:
                self.inc.write(self._recv())
            except ssl.SSLZeroReturnError:
                raise ConnectionResetError from None
        return bytes(buf)

    def write(self, data: bytes) -> None:
        if self.tls is None:
            self.sock.sendall(data)
        else:
            self.tls.write(data)
            self.sock.sendall(self.out.read())

    def send(self, kind: int, payload: bytes) -> None:
        step = PACKET - 8
        chunks = [payload[i:i + step] for i in range(0, len(payload), step)] or [b""]
        for n, chunk in enumerate(chunks):
            last = n == len(chunks) - 1
            self.write(struct.pack(">BBHHBB", kind, 1 if last else 0, 8 + len(chunk), 0, (n + 1) & 0xFF, 0) + chunk)

    def message(self, kinds: tuple[int, ...]) -> bytes:
        data = bytearray()
        while True:
            kind, status, length = struct.unpack(">BBH", self.read(4))
            self.read(4)  # SPID, packet id, window
            if kind not in kinds or length < 8:
                raise MssqlReply("not a TDS reply")
            data += self.read(length - 8)
            if len(data) > MAX_REPLY:
                raise MssqlReply("oversized reply")
            if status & 1:
                return bytes(data)


def _prelogin(encrypt: int) -> bytes:
    opts = [(0x00, struct.pack(">IH", 0, 0)), (0x01, bytes([encrypt])), (0x02, b"\x00"), (0x03, b"\x00" * 4), (0x04, b"\x00")]
    head, body, start = bytearray(), bytearray(), len(opts) * 5 + 1
    for token, value in opts:
        head += struct.pack(">BHH", token, start + len(body), len(value))
        body += value
    return bytes(head) + b"\xff" + bytes(body)


def _encryption(reply: bytes) -> int:
    i = 0
    while reply[i] != 0xFF:
        token, off, ln = struct.unpack_from(">BHH", reply, i)
        if token == 0x01 and ln >= 1:
            return reply[off]
        i += 5
    raise MssqlReply("no encryption option")


def _handshake(wire: _Wire, cfg: dict) -> None:
    wire.inc, wire.out = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = _context(cfg).wrap_bio(wire.inc, wire.out, server_hostname=cfg["host"])
    while True:
        try:
            tls.do_handshake()
            break
        except ssl.SSLWantReadError:
            if wire.out.pending:
                wire.send(PRELOGIN, wire.out.read())
            wire.inc.write(wire.message((PRELOGIN, REPLY)))  # server handshake records arrive inside TDS packets
    if wire.out.pending:  # TLS 1.3: the client Finished goes out after the handshake completes on our side
        wire.send(PRELOGIN, wire.out.read())
    wire.tls = tls


def _login7(host: str, user: str, password: str, database: str) -> bytes:
    def u(s: str) -> bytes:
        return s.encode("utf-16-le")
    scrambled = bytes((((b << 4) & 0xF0) | (b >> 4)) ^ 0xA5 for b in u(password))  # TDS obfuscation, not secrecy
    fields = [u("nexus"), u(user), scrambled, u("Nexus connection test"), u(host), b"", u("nexus"), b"", u(database)]
    base, offsets, data = 94, bytearray(), bytearray()
    for f in fields:
        offsets += struct.pack("<HH", base + len(data), len(f) // 2)
        data += f
    end = base + len(data)
    fixed = (struct.pack("<IIIIII", 0, 0x74000004, PACKET, 0, os.getpid() & 0xFFFFFFFF, 0)
             + bytes([0xE0, 0x03, 0x00, 0x00]) + struct.pack("<iI", 0, 0x0409))
    tail = b"\x00" * 6 + struct.pack("<HHHHHHI", end, 0, end, 0, end, 0, 0)  # client id, SSPI, attach file, new pw
    body = fixed[4:] + offsets + tail + data
    return struct.pack("<I", len(body) + 4) + body


def _tokens(data: bytes) -> None:
    i, ack, error = 0, False, None
    while i < len(data):
        token, i = data[i], i + 1
        if token in (0xAA, 0xAB, 0xAD, 0xE3):  # ERROR, INFO, LOGINACK, ENVCHANGE
            ln = struct.unpack_from("<H", data, i)[0]
            body, i = data[i + 2:i + 2 + ln], i + 2 + ln
            if len(body) != ln:
                raise MssqlReply("truncated token")
            if token == 0xAD:
                ack = True
            elif token == 0xAA and error is None:
                error = struct.unpack_from("<i", body)[0]
        elif token in (0xFD, 0xFE, 0xFF):  # DONE, DONEPROC, DONEINPROC: status 0x02 = the statement failed
            if i + 12 > len(data):
                raise MssqlReply("truncated token")
            if struct.unpack_from("<H", data, i)[0] & 0x02 and error is None:
                error = "done with error"
            i += 12
        else:
            raise MssqlReply("unexpected token")
    if error is not None:
        raise MssqlReply(error)
    if not ack:  # shortcut: an Azure SQL "Redirect" routing reply (clients inside Azure) lands here; follow it if we run in Azure
        raise MssqlReply("no LOGINACK")


def probe(cfg: dict, secret: dict) -> None:
    deadline = time.monotonic() + DEADLINE
    plain = cfg["sslmode"] == "disable"
    try:
        login = _login7(cfg["host"], secret["username"], secret["password"], cfg["database"])
    except UnicodeEncodeError:  # a lone surrogate in a credential: our input, not the server's reply
        raise dbprobe.BadCredential from None
    with dbprobe._dial(cfg["host"], cfg["port"], cfg, deadline, tls=False) as sock:
        wire = _Wire(sock, deadline)
        try:
            wire.send(PRELOGIN, _prelogin(ENCRYPT_NOT_SUP if plain else ENCRYPT_ON))
            encrypt = _encryption(wire.message((REPLY,)))
            if plain and encrypt != ENCRYPT_NOT_SUP:
                raise MssqlReply("server requires encryption")
            if not plain:
                if encrypt not in (ENCRYPT_ON, ENCRYPT_REQ):
                    raise ssl.SSLError("server does not offer encryption")
                _handshake(wire, cfg)
            wire.send(LOGIN7, login)
            _tokens(wire.message((REPLY,)))
        except (IndexError, struct.error):
            raise MssqlReply("malformed reply") from None


# Error numbers: 18456 login failed, 18452/18470/18486/18488 untrusted/disabled/locked/expired, 4060 cannot open database,
# 40532 Azure: cannot open server, 916 no access to database, 40615 Azure firewall rejects the client IP.
CODES = {18456: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"), 18452: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
         18470: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"), 18486: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"), 18488: ("AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
         4060: ("CONNECTION_FAILED", "VAL.INVALID_CONFIG"), 40532: ("CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
         916: ("PERMISSION_DENIED", "PERM.DENIED"), 40615: ("PERMISSION_DENIED", "PERM.DENIED")}


def classify(exc: Exception | None) -> tuple[str, str | None]:
    if exc is None:
        return "CONNECTED", None
    if isinstance(exc, dbprobe.BadCredential):
        return "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
    if isinstance(exc, MssqlReply):
        reason = exc.args[0]
        if isinstance(reason, int):
            return CODES.get(reason, ("CONNECTION_FAILED", "DB.CONNECTION_FAILED"))
        if reason == "server requires encryption":
            return "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
        return "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"
    if net := dbprobe._network(exc):
        return net
    if isinstance(exc, OSError):
        return "CONNECTION_FAILED", "NET.RESET"
    return "CONNECTION_FAILED", "DB.CONNECTION_FAILED"
