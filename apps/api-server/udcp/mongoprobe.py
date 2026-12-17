"""MongoDB connection test (ADR-0011): SCRAM-SHA-256 login and ping over OP_MSG on dbprobe's pinned socket.

pymongo resolves and connects on its own (no IP pinning, no separate SNI), which would break the egress rule, so the
three commands we need are framed by hand: saslStart, saslContinue, ping. Nothing is read or written. CONNECTED needs
the server's SCRAM signature to check out, so a server that does not know the password cannot pass (rule 1).
"""
import base64
import hashlib
import hmac
import os
import socket
import stringprep
import struct
import time
import unicodedata

import dns.exception
import dns.resolver

from . import dbprobe

DEADLINE = 10.0
MAX_MESSAGE = 65536
MAX_ITERATIONS = 100_000  # PBKDF2 runs outside the socket timer: a hostile server must not pick the CPU cost
OP_MSG = 2013


class MongoReply(Exception):
    """args[0] is the reply document or a short reason: classify it, never show it (may name hosts or users)."""


# ---- BSON: only what the three commands send, and a bounded reader for replies --------------------------------
def _cstr(s: str) -> bytes:
    b = s.encode()
    if b"\0" in b:
        raise dbprobe.BadCredential
    return b + b"\0"


def _enc(doc: dict) -> bytes:
    out = bytearray()
    for k, v in doc.items():
        key = _cstr(k)
        if isinstance(v, bool):
            out += b"\x08" + key + (b"\x01" if v else b"\x00")
        elif isinstance(v, int):
            out += b"\x10" + key + struct.pack("<i", v)
        elif isinstance(v, str):
            b = v.encode()
            out += b"\x02" + key + struct.pack("<i", len(b) + 1) + b + b"\0"
        elif isinstance(v, bytes):
            out += b"\x05" + key + struct.pack("<iB", len(v), 0) + v
        elif isinstance(v, dict):
            out += b"\x03" + key + _enc(v)
        else:
            raise TypeError(type(v))
    return struct.pack("<i", len(out) + 5) + bytes(out) + b"\0"


FIXED = {0x07: 12, 0x09: 8, 0x0A: 0, 0x11: 8, 0x13: 16, 0x7F: 0, 0xFF: 0}  # skipped: ObjectId, dates, timestamps...


def _dec(buf: bytes, depth: int = 0) -> dict:
    n = struct.unpack_from("<i", buf)[0] if len(buf) >= 5 else 0
    if depth > 8 or n != len(buf) or buf[-1:] != b"\0":
        raise MongoReply("bad bson")
    doc, i = {}, 4
    while i < n - 1:
        t, end = buf[i], buf.index(b"\0", i + 1, n - 1)
        key, i = buf[i + 1:end].decode(errors="replace"), end + 1
        if t in (0x02, 0x03, 0x04, 0x05):
            ln = struct.unpack_from("<i", buf, i)[0]
            if ln < 0:
                raise MongoReply("bad bson")
            if t == 0x02:
                v, size = buf[i + 4:i + 3 + ln].decode(errors="replace"), 4 + ln
            elif t == 0x05:
                v, size = buf[i + 5:i + 5 + ln], 5 + ln
            else:
                v, size = _dec(buf[i:i + ln], depth + 1), ln
        elif t == 0x01:
            v, size = struct.unpack_from("<d", buf, i)[0], 8
        elif t == 0x08:
            v, size = buf[i] == 1, 1
        elif t == 0x10:
            v, size = struct.unpack_from("<i", buf, i)[0], 4
        elif t == 0x12:
            v, size = struct.unpack_from("<q", buf, i)[0], 8
        elif t in FIXED:
            v, size = None, FIXED[t]
        else:
            raise MongoReply("bad bson")
        if i + size > n - 1:
            raise MongoReply("bad bson")
        doc[key], i = v, i + size
    return doc


# ---- wire ---------------------------------------------------------------------------------------------------
def _read(sock, n: int, deadline: float) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        sock.settimeout(left)
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionResetError
        buf += chunk
    return bytes(buf)


def _call(sock, deadline: float, doc: dict) -> dict:
    body = struct.pack("<I", 0) + b"\x00" + _enc(doc)
    rid = int.from_bytes(os.urandom(4), "little") & 0x7FFFFFFF
    sock.sendall(struct.pack("<iiii", 16 + len(body), rid, 0, OP_MSG) + body)
    length, _, response_to, op = struct.unpack("<iiii", _read(sock, 16, deadline))
    if op != OP_MSG or response_to != rid or not 26 <= length <= MAX_MESSAGE:
        raise MongoReply("not a MongoDB reply")
    rest = _read(sock, length - 16, deadline)
    if struct.unpack_from("<I", rest)[0] & 1:  # checksumPresent: CRC-32C trailer, TLS already protects the bytes
        rest = rest[:-4]
    if rest[4] != 0:
        raise MongoReply("unexpected section")
    return _dec(rest[5:5 + struct.unpack_from("<i", rest, 5)[0]])


def _ok(reply: dict) -> dict:
    if reply.get("ok") != 1:
        raise MongoReply(reply)
    return reply


# ---- SCRAM-SHA-256 (RFC 5802 / 7677) ------------------------------------------------------------------------
def _saslprep(s: str) -> str:
    if s.isascii() and s.isprintable():
        return s
    # shortcut: RFC 4013 mapping, NFKC and prohibited characters; the bidi rule is not checked, add it if users hit it
    s = unicodedata.normalize("NFKC", "".join(" " if stringprep.in_table_c12(c) else "" if stringprep.in_table_b1(c)
                                              else c for c in s))
    bad = (stringprep.in_table_c12, stringprep.in_table_c21_c22, stringprep.in_table_c3, stringprep.in_table_c4,
           stringprep.in_table_c5, stringprep.in_table_c6, stringprep.in_table_c7, stringprep.in_table_c8,
           stringprep.in_table_c9, stringprep.in_table_a1)
    if not s or any(f(c) for c in s for f in bad):
        raise dbprobe.BadCredential
    return s


def _scram(sock, deadline: float, db: str, user: str, password: str) -> None:
    nonce = base64.b64encode(os.urandom(24)).decode()
    first_bare = f"n={user.replace('=', '=3D').replace(',', '=2C')},r={nonce}"
    r = _ok(_call(sock, deadline, {"saslStart": 1, "mechanism": "SCRAM-SHA-256", "payload": f"n,,{first_bare}".encode(),
                                   "autoAuthorize": 1, "options": {"skipEmptyExchange": True}, "$db": db}))
    server_first = r["payload"].decode()
    f = dict(kv.split("=", 1) for kv in server_first.split(","))
    rnonce, salt, iterations = f["r"], base64.b64decode(f["s"], validate=True), int(f["i"])
    if not rnonce.startswith(nonce) or rnonce == nonce or not 4096 <= iterations <= MAX_ITERATIONS:
        raise MongoReply("bad SCRAM challenge")
    salted = hashlib.pbkdf2_hmac("sha256", _saslprep(password).encode(), salt, iterations)
    client_key = hmac.digest(salted, b"Client Key", "sha256")
    final_bare = f"c=biws,r={rnonce}"
    auth_msg = f"{first_bare},{server_first},{final_bare}".encode()
    signature = hmac.digest(hashlib.sha256(client_key).digest(), auth_msg, "sha256")
    proof = base64.b64encode(bytes(a ^ b for a, b in zip(client_key, signature))).decode()
    r = _ok(_call(sock, deadline, {"saslContinue": 1, "conversationId": r["conversationId"],
                                   "payload": f"{final_bare},p={proof}".encode(), "$db": db}))
    want = b"v=" + base64.b64encode(hmac.digest(hmac.digest(salted, b"Server Key", "sha256"), auth_msg, "sha256"))
    if not hmac.compare_digest(r["payload"], want):  # the server must prove it knows the password too
        raise MongoReply("server signature mismatch")
    if not r.get("done"):  # servers before 4.4 ignore skipEmptyExchange and want one empty round
        if not _ok(_call(sock, deadline, {"saslContinue": 1, "conversationId": r["conversationId"], "payload": b"",
                                          "$db": db})).get("done"):
            raise MongoReply("SCRAM did not finish")


# ---- probe --------------------------------------------------------------------------------------------------
def _target(cfg: dict, deadline: float) -> tuple[str, int]:
    """mongodb+srv: the first SRV target under the queried name's parent domain (the SRV spec's anti-hijack rule)."""
    if not cfg.get("srv"):
        return cfg["host"], cfg["port"]
    host = cfg["host"]
    parent = host.split(".", 1)[1]
    try:
        answers = dns.resolver.resolve(f"_mongodb._tcp.{host}", "SRV",
                                       lifetime=max(0.5, min(5.0, deadline - time.monotonic())))
    except dns.exception.DNSException:
        raise socket.gaierror("SRV lookup failed") from None
    for a in sorted(answers, key=lambda a: (a.priority, -a.weight)):
        target = a.target.to_text(omit_final_dot=True).lower()
        if target.endswith("." + parent) and a.port:
            return target, a.port
    raise socket.gaierror("no usable SRV target")


def probe(cfg: dict, secret: dict) -> None:
    deadline = time.monotonic() + DEADLINE
    host, port = _target(cfg, deadline)
    with dbprobe._dial(host, port, cfg, deadline) as sock:
        try:
            _scram(sock, deadline, cfg["database"], secret["username"], secret["password"])
            _ok(_call(sock, deadline, {"ping": 1, "$db": cfg["database"]}))
        except dbprobe.BadCredential:
            raise
        except UnicodeEncodeError:  # a lone surrogate in a credential: our input, not the server's reply
            raise dbprobe.BadCredential from None
        except (KeyError, ValueError, TypeError, IndexError, struct.error):
            raise MongoReply("malformed reply") from None  # whatever answered, it does not speak MongoDB


def classify(exc: Exception | None) -> tuple[str, str | None]:
    if exc is None:
        return "CONNECTED", None
    if isinstance(exc, dbprobe.BadCredential):
        return "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
    if isinstance(exc, MongoReply):
        d = exc.args[0] if isinstance(exc.args[0], dict) else {}
        code = d.get("code")
        if code in (11, 18) or (code == 8000 and "auth" in str(d.get("errmsg", "")).lower()):  # 8000: Atlas proxy
            return "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"
        if code == 13:
            return "PERMISSION_DENIED", "PERM.DENIED"
        if code == 334:  # user has SCRAM-SHA-1 credentials only
            return "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
        return "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"
    if net := dbprobe._network(exc):
        return net
    if isinstance(exc, OSError):
        return "CONNECTION_FAILED", "NET.RESET"
    return "CONNECTION_FAILED", "DB.CONNECTION_FAILED"
