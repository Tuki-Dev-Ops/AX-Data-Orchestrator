"""Integration Hub: connections, write-only secrets (Vault), and real connection tests (stage 2a).

Roles: owner/admin/editor manage connections and secrets; viewers read. Secrets are write-only through the API:
no endpoint returns a secret, only a masked hint. Every change is audited without secret values.
State changes go through state_machine.transition() (hard rule 4).
"""
import base64
import json
import re
import socket
import ssl
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import dbprobe, egress, mongoprobe, mssqlprobe, s3probe, vault
from .audit import record, require_role
from .auth import Principal, TenantCtx, principal, tenant
from .config import APP_ENV
from .db import tenant_session
from .errors import UdcpError
from .presets import PRESETS, SLACK_ERRORS, public
from .state_machine import transition

router = APIRouter(prefix="/api/v1")
EDITORS = {"owner", "admin", "editor"}
AuthType = Literal["api_key", "bearer", "basic", "none"]
SENSITIVE = ("authorization", "cookie", "proxy-authorization", "x-api-key", "api-key", "apikey", "token", "secret",
             "password", "key", "auth")
# Transport headers a user must never set: they would let a request reach another virtual host or smuggle data.
FORBIDDEN = {"host", "content-length", "transfer-encoding", "connection", "te", "upgrade", "trailer", "expect",
             "keep-alive", "proxy-connection"}
# Changing any of these sends the stored secret somewhere else, so the secret must be entered again (S1).
SECRET_BOUND = ("endpoint", "header_name", "host", "port", "sslmode", "ca_pem", "srv")
DB_PORTS = {"postgres": 5432, "mysql": 3306, "redis": 6379, "clickhouse": 8443, "mongodb": 27017, "sqlserver": 1433}


class Config(BaseModel):
    endpoint: str | None = Field(default=None, max_length=500)
    test_path: str | None = Field(default=None, max_length=300, pattern=r"^/[^\s#]*$")
    header_name: str | None = Field(default=None, max_length=60, pattern=r"^[A-Za-z0-9-]+$")
    headers: dict[str, str] = Field(default_factory=dict, max_length=10)
    host: str | None = Field(default=None, max_length=253, pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")
    port: int | None = Field(default=None, ge=1, le=65535)
    database: str | None = Field(default=None, min_length=1, max_length=63)
    sslmode: Literal["verify-full", "require", "disable"] | None = None
    bucket: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    region: str | None = Field(default=None, pattern=r"^[a-z0-9-]{2,30}$")
    ca_pem: str | None = Field(default=None, max_length=6000)  # a private CA for DB TLS (public data, not a secret)
    srv: bool | None = None  # MongoDB mongodb+srv: host is the SRV name, the port comes from DNS


class SecretIn(BaseModel):
    value: str | None = Field(default=None, min_length=1, max_length=4096)
    username: str | None = Field(default=None, min_length=1, max_length=256)
    password: str | None = Field(default=None, min_length=1, max_length=4096)


class ConnectionIn(BaseModel):
    preset: str = Field(max_length=40)
    name: str = Field(min_length=1, max_length=100)
    auth_type: AuthType | None = None
    config: Config = Field(default_factory=Config)
    secret: SecretIn | None = None


class ConnectionPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    config: Config | None = None


class SecretPut(BaseModel):
    secret: SecretIn


def _secret_dict(auth_type: str, s: SecretIn) -> dict:
    if auth_type == "basic":
        if not (s.username and s.password):
            raise UdcpError("VAL.INVALID_INPUT", "basic auth needs username and password")
        return {"username": s.username, "password": s.password}
    if auth_type in ("api_key", "bearer"):
        if not s.value:
            raise UdcpError("VAL.INVALID_INPUT", "secret value required")
        return {"value": s.value}
    raise UdcpError("VAL.INVALID_INPUT", "this connection takes no secret")


def _config(preset: dict, auth_type: str, c: Config) -> dict:
    out: dict = {}
    d = preset.get("defaults", {})
    if preset.get("kind") == "s3":
        if not c.bucket:
            raise UdcpError("VAL.INVALID_INPUT", "bucket is required")
        if c.test_path or c.header_name or c.headers or c.host or c.database or c.sslmode or c.ca_pem:
            raise UdcpError("VAL.INVALID_INPUT", "S3 connections take endpoint, bucket and region only")
        out = {"bucket": c.bucket, "region": c.region or d.get("region") or "us-east-1", "endpoint": None}
        endpoint = c.endpoint or d.get("endpoint")
        if endpoint:  # S3-compatible service (a base path such as Supabase's /storage/v1/s3 is allowed); empty = AWS
            u = urlsplit(endpoint)
            if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password \
                    or "?" in endpoint or "#" in endpoint or re.search(r"\.\.|%|\\|\s", u.path):
                raise UdcpError("VAL.INVALID_INPUT", "endpoint must be an http(s) URL without credentials or query")
            out["endpoint"] = endpoint.rstrip("/")
        return out
    kind = preset.get("kind")
    if kind in DB_PORTS:
        mysql = kind == "mysql"
        if not c.host or (kind in ("postgres", "mysql") and not c.database):
            raise UdcpError("VAL.INVALID_INPUT", "host and database are required")
        if c.endpoint or c.test_path or c.header_name or c.headers or c.bucket or c.region or (kind == "redis" and c.database) \
                or (kind != "mongodb" and c.srv):
            raise UdcpError("VAL.INVALID_INPUT", "database connections take host, port, database and sslmode only")
        sslmode = c.sslmode or d.get("sslmode") or "verify-full"
        if kind != "postgres" and sslmode not in dbprobe.TLS_ONLY_SSLMODES:
            raise UdcpError("VAL.INVALID_INPUT", "MySQL supports sslmode verify-full or disable" if mysql
                            else "this service supports sslmode verify-full or disable")
        srv = bool(c.srv if c.srv is not None else d.get("srv"))
        if srv and (c.port or c.host.count(".") < 2):  # the SRV spec needs a name with a parent domain
            raise UdcpError("VAL.INVALID_INPUT", "an SRV address takes a cluster host name and no port")
        if d.get("port") == 0 and not c.port and not srv:  # services such as Aiven give every database its own port
            raise UdcpError("VAL.INVALID_INPUT", "port is required for this service")
        port = c.port or d.get("port") or DB_PORTS[kind]
        out = {"host": c.host.lower(), "port": port, "sslmode": sslmode}
        if kind == "mongodb":  # database is the authentication database here
            out |= {"database": c.database or "admin", "srv": srv}
        elif kind == "sqlserver":
            out["database"] = c.database or "master"
        elif kind != "redis":
            out["database"] = c.database or "default"  # only ClickHouse can get here without one
        if c.ca_pem and kind == "clickhouse":  # HTTPS through the shared egress client trusts the system roots only
            raise UdcpError("VAL.INVALID_INPUT", "ClickHouse connections use the system CA list")
        if c.ca_pem:
            pem = c.ca_pem.strip()
            try:
                if not pem.startswith("-----BEGIN CERTIFICATE-----"):
                    raise ValueError
                ssl.create_default_context(cadata=pem)
            except (ValueError, ssl.SSLError):
                raise UdcpError("VAL.INVALID_INPUT", "ca_pem must be PEM certificate(s)") from None
            if sslmode == "disable":
                raise UdcpError("VAL.INVALID_INPUT", "a CA certificate needs an encrypted connection")
            out["ca_pem"] = pem
        return out
    if preset["endpoint"] is None:  # custom_rest: user supplies endpoint and test path
        if not c.endpoint or not c.test_path:
            raise UdcpError("VAL.INVALID_INPUT", "endpoint and test_path are required")
        u = urlsplit(c.endpoint)
        if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password or u.query or u.fragment:
            raise UdcpError("VAL.INVALID_INPUT", "endpoint must be an http(s) URL without credentials or query")
        out |= {"endpoint": c.endpoint.rstrip("/"), "test_path": c.test_path}
        if auth_type == "api_key":
            out["header_name"] = c.header_name or "X-API-Key"
            if out["header_name"].lower() in FORBIDDEN:
                raise UdcpError("VAL.INVALID_INPUT", "header_name is a transport header")
        for h in c.headers:
            if h.lower() in FORBIDDEN:
                raise UdcpError("VAL.INVALID_INPUT", f"header {h} cannot be set")
            if any(w in h.lower() for w in SENSITIVE):  # S7: credentials belong in the Vault, not in config
                raise UdcpError("VAL.INVALID_INPUT", f"header {h} looks like a credential; use the secret field")
        out["headers"] = c.headers
    elif c.model_dump(exclude_defaults=True):
        raise UdcpError("VAL.INVALID_INPUT", "preset connections have fixed settings")
    return out


def _row(s: Session, cid: uuid.UUID, lock: bool = False):
    row = s.execute(text("select * from platform.connections where id = :id" + (" for update" if lock else "")),
                    {"id": cid}).mappings().one_or_none()
    if row is None:
        raise UdcpError("VAL.NOT_FOUND", "connection not found")
    return row


def _store_secret(s: Session, ctx: TenantCtx, conn, secret: dict) -> int:
    """Caller holds the connection row lock (FOR UPDATE), so concurrent rotations serialize (review M5)."""
    version = s.execute(text("select coalesce(max(version), 0) + 1 from platform.secret_versions "
                             "where connection_id = :c"), {"c": conn["id"]}).scalar_one()
    sealed = vault.seal(secret, vault.aad(ctx.tenant_id, conn["id"], version))
    s.execute(text("update platform.secret_versions set status = 'superseded' "
                   "where connection_id = :c and status = 'current'"), {"c": conn["id"]})
    s.execute(text("""insert into platform.secret_versions (tenant_id, connection_id, version, status, environment,
        kek_id, wrapped_dek, ciphertext, hint, created_by)
        values (:t, :c, :v, 'current', :env, :k, :w, :ct, :h, :by)"""),
        {"t": ctx.tenant_id, "c": conn["id"], "v": version, "env": APP_ENV, "k": sealed.kek_id,
         "w": sealed.wrapped_dek, "ct": sealed.ciphertext, "h": vault.hint(secret), "by": ctx.principal.sub})
    return version


def _shred(s: Session, cid) -> int:
    """Crypto-shred: drop ciphertext and wrapped DEKs of every version. Rows stay as an audit trail."""
    return s.execute(text("select platform.shred_secrets(:c)"), {"c": cid}).scalar_one()  # SECURITY DEFINER (0006)


def _move(s: Session, ctx: TenantCtx, conn, to: str, reason: str, trace: str) -> None:
    transition(s, "connection", conn["id"], to, expected_version=conn["row_version"], actor_type="user",
               actor_id=ctx.principal.sub, reason_code=reason, trace_id=trace)


def _out(r) -> dict:
    return {k: r[k] for k in ("id", "preset", "name", "auth_type", "config", "state", "last_test", "created_at",
                              "updated_at")} | {"secret_hint": r.get("hint"), "secret_version": r.get("version")}


LIST = """select c.*, v.hint, v.version from platform.connections c
          left join platform.secret_versions v on v.connection_id = c.id and v.status = 'current'"""


@router.get("/connection-presets")
def presets(_: Principal = Depends(principal)):
    return [public(k, p) for k, p in PRESETS.items()]


@router.get("/connections")
def list_connections(ctx: TenantCtx = Depends(tenant)):
    with tenant_session(ctx.tenant_id) as s:
        return [_out(r) for r in s.execute(text(LIST + " order by c.created_at desc")).mappings()]


@router.post("/connections", status_code=201)
def create(body: ConnectionIn, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, EDITORS)
    preset = PRESETS.get(body.preset)
    if preset is None:
        raise UdcpError("VAL.INVALID_INPUT", "unknown preset")
    auth_type = body.auth_type or preset["auth"][0]
    if auth_type not in preset["auth"]:
        raise UdcpError("VAL.INVALID_INPUT", "auth type not supported by this preset")
    config = _config(preset, auth_type, body.config)
    secret = _secret_dict(auth_type, body.secret) if body.secret else None
    trace = request.state.trace_id
    with tenant_session(ctx.tenant_id) as s:
        cid = s.execute(text("""insert into platform.connections (tenant_id, preset, name, auth_type, config, created_by)
            values (:t, :p, :n, :a, cast(:c as jsonb), :by) returning id"""),
            {"t": ctx.tenant_id, "p": body.preset, "n": body.name, "a": auth_type, "c": json.dumps(config),
             "by": ctx.principal.sub}).scalar_one()
        conn = _row(s, cid, lock=True)
        version = _store_secret(s, ctx, conn, secret) if secret else None
        if secret or auth_type == "none":
            _move(s, ctx, conn, "CONFIGURED", "secret.stored" if secret else "no_auth", trace)
        record(s, ctx.tenant_id, ctx.principal.sub, "connection.created", "connection", str(cid),
               {"preset": body.preset, "name": body.name, "secret_version": version}, trace)
        return _out(s.execute(text(LIST + " where c.id = :id"), {"id": cid}).mappings().one())


@router.patch("/connections/{cid}")
def update(cid: uuid.UUID, body: ConnectionPatch, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, EDITORS)
    trace = request.state.trace_id
    with tenant_session(ctx.tenant_id) as s:
        conn = _row(s, cid, lock=True)
        changes: dict = {}
        if body.name is not None and body.name != conn["name"]:
            changes["name"] = body.name
        rebound = False
        if body.config is not None:
            new = _config(PRESETS[conn["preset"]], conn["auth_type"], body.config)
            if new != conn["config"]:
                changes["config"] = new
                rebound = any(new.get(k) != conn["config"].get(k) for k in SECRET_BOUND)
                if PRESETS[conn["preset"]].get("kind") == "s3" and not new.get("endpoint"):  # on AWS, bucket and region pick the host
                    rebound |= any(new.get(k) != conn["config"].get(k) for k in ("bucket", "region"))
        if not changes:
            return _out(s.execute(text(LIST + " where c.id = :id"), {"id": cid}).mappings().one())
        s.execute(text("update platform.connections set name = coalesce(:n, name), "
                       "config = coalesce(cast(:c as jsonb), config), updated_at = now() where id = :id"),
                  {"n": changes.get("name"), "c": json.dumps(changes["config"]) if "config" in changes else None,
                   "id": cid})
        if rebound:  # S1: the stored key would now go to a different destination; destroy it
            _shred(s, cid)
            _move(s, ctx, conn, "NOT_CONFIGURED", "destination.changed", trace)
        record(s, ctx.tenant_id, ctx.principal.sub, "connection.updated", "connection", str(cid),
               {"fields": sorted(changes), "secret_destroyed": rebound}, trace)
        return _out(s.execute(text(LIST + " where c.id = :id"), {"id": cid}).mappings().one())


@router.put("/connections/{cid}/secret")
def put_secret(cid: uuid.UUID, body: SecretPut, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, EDITORS)
    trace = request.state.trace_id
    with tenant_session(ctx.tenant_id) as s:
        conn = _row(s, cid, lock=True)
        version = _store_secret(s, ctx, conn, _secret_dict(conn["auth_type"], body.secret))
        _move(s, ctx, conn, "CONFIGURED", "secret.rotated", trace)
        record(s, ctx.tenant_id, ctx.principal.sub, "secret.rotated", "connection", str(cid), {"version": version}, trace)
        return _out(s.execute(text(LIST + " where c.id = :id"), {"id": cid}).mappings().one())


@router.delete("/connections/{cid}", status_code=204)
def delete(cid: uuid.UUID, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, EDITORS)
    with tenant_session(ctx.tenant_id) as s:
        conn = _row(s, cid, lock=True)
        shredded = s.execute(text("select platform.delete_connection(:c)"), {"c": cid}).scalar_one()
        record(s, ctx.tenant_id, ctx.principal.sub, "connection.deleted", "connection", str(cid),
               {"name": conn["name"], "secrets_destroyed": shredded}, request.state.trace_id)


# ---- connection test -------------------------------------------------------------------------------------------

# Each test makes an outbound call chosen by the tenant, so tests are capped per workspace (abuse, port-scan oracle).
# shortcut: per-process window; with N API workers the effective cap is N x TEST_LIMIT. Move to Valkey on scale-out.
TEST_LIMIT, TEST_WINDOW = 10, 60.0
_tests: dict[str, deque] = defaultdict(deque)
_tests_lock = threading.Lock()


def _take_test_slot(tenant_id) -> None:
    now = time.monotonic()
    with _tests_lock:
        q = _tests[str(tenant_id)]
        while q and now - q[0] > TEST_WINDOW:
            q.popleft()
        if len(q) >= TEST_LIMIT:
            raise UdcpError("RATE.TEST_LIMITED", f"{TEST_LIMIT} tests per {TEST_WINDOW:.0f}s per workspace")
        q.append(now)

def _request(conn, secret: dict | None) -> tuple[str, dict[str, str]]:
    p = PRESETS[conn["preset"]]
    cfg = conn["config"]
    url = (p["endpoint"] or cfg["endpoint"]) + (p["test_path"] or cfg["test_path"])
    headers = {"Accept": "application/json", "User-Agent": "UDCP-connection-test/1"} | p.get("headers", {}) \
        | cfg.get("headers", {})
    a = conn["auth_type"]
    if a == "api_key":
        headers[p.get("key_header") or cfg["header_name"]] = secret["value"]
    elif a == "bearer":
        headers["Authorization"] = "Bearer " + secret["value"]
    elif a == "basic":
        headers["Authorization"] = "Basic " + base64.b64encode(
            f"{secret['username']}:{secret['password']}".encode()).decode()
    return url, headers


def classify(preset: dict, status: int | None, body: bytes, exc: Exception | None) -> tuple[str, str | None]:
    """(connection state, error code). The 7 test outcomes: CONNECTED, AUTH_FAILED, PERMISSION_DENIED,
    RATE_LIMITED, TIMEOUT, CONNECTION_FAILED (+ DEGRADED, set by monitoring, never by a single test)."""
    if isinstance(exc, egress.Blocked):
        return "CONNECTION_FAILED", "NET.EGRESS_BLOCKED"
    if isinstance(exc, socket.gaierror):
        return "CONNECTION_FAILED", "NET.DNS_FAILED"
    if isinstance(exc, httpx.ConnectTimeout):
        return "TIMEOUT", "TIMEOUT.CONNECT"
    if isinstance(exc, httpx.TimeoutException):
        return "TIMEOUT", "TIMEOUT.READ"
    if isinstance(exc, httpx.ConnectError):
        return "CONNECTION_FAILED", "NET.TLS_FAILED" if "SSL" in str(exc) or "certificate" in str(exc) \
            else "NET.CONNECT_REFUSED"
    if exc is not None:
        return "CONNECTION_FAILED", "NET.RESET"
    if status == 401:
        return "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"
    if status == 403:
        return "PERMISSION_DENIED", "PERM.DENIED"
    if status == 429:
        return "RATE_LIMITED", "RATE.LIMITED"
    if status is not None and 200 <= status < 300:
        if field := preset.get("ok_field"):
            try:
                data = json.loads(body)
            except ValueError:
                return "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"
            if not data.get(field):
                state = SLACK_ERRORS.get(str(data.get("error")), "CONNECTION_FAILED")
                return state, {"AUTH_FAILED": "AUTH.INVALID_CREDENTIALS", "PERMISSION_DENIED": "PERM.DENIED",
                               "RATE_LIMITED": "RATE.LIMITED"}.get(state, "NET.UNEXPECTED_RESPONSE")
        return "CONNECTED", None
    return "CONNECTION_FAILED", "NET.UNEXPECTED_RESPONSE"  # 3xx (redirects are not followed), other 4xx, 5xx


@router.post("/connections/{cid}/test")
def test(cid: uuid.UUID, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, EDITORS)
    _take_test_slot(ctx.tenant_id)
    with tenant_session(ctx.tenant_id) as s:
        conn = s.execute(text("select * from platform.connections where id = :id for share"), {"id": cid}) \
            .mappings().one_or_none()
        if conn is None:
            raise UdcpError("VAL.NOT_FOUND", "connection not found")
        if conn["state"] in ("NOT_CONFIGURED", "DISABLED"):
            raise UdcpError("VAL.SECRET_REQUIRED" if conn["state"] == "NOT_CONFIGURED" else "STATE.INVALID_TRANSITION",
                            f"connection is {conn['state']}")
        secret, tested_version = None, None
        if conn["auth_type"] != "none":
            v = s.execute(text("select version, kek_id, wrapped_dek, ciphertext from platform.secret_versions "
                               "where connection_id = :c and status = 'current'"), {"c": cid}).one_or_none()
            if v is None:
                raise UdcpError("VAL.SECRET_REQUIRED", "no current secret")
            tested_version = v.version
            secret = vault.unseal(vault.Sealed(v.kek_id, bytes(v.wrapped_dek), bytes(v.ciphertext)),
                                  vault.aad(ctx.tenant_id, cid, v.version))
    # The outbound call runs outside any DB transaction so a slow provider never holds a lock.
    preset = PRESETS[conn["preset"]]
    started, status, body, exc = time.monotonic(), None, b"", None
    kind = preset.get("kind")
    if kind in ("postgres", "mysql", "redis", "mongodb", "sqlserver"):
        probe, verdict = {"postgres": (dbprobe.probe, dbprobe.classify), "mysql": (dbprobe.probe_mysql, dbprobe.classify_mysql),
                          "redis": (dbprobe.probe_redis, dbprobe.classify_redis),
                          "mongodb": (mongoprobe.probe, mongoprobe.classify),
                          "sqlserver": (mssqlprobe.probe, mssqlprobe.classify)}[kind]
        try:
            probe(conn["config"], secret)
        except Exception as e:  # classified below; message never returned (may contain hostnames/IPs)
            exc = e
        del secret
        state, code = verdict(exc)
    elif kind in ("s3", "clickhouse"):
        try:
            reply = (s3probe.probe if kind == "s3" else dbprobe.probe_clickhouse)(conn["config"], secret)
            status, body = reply.status, reply.body
        except Exception as e:  # classified below; message never returned (may contain hostnames/IPs)
            exc = e
        del secret
        if isinstance(exc, dbprobe.BadCredential):
            state, code = "CONNECTION_FAILED", "VAL.INVALID_CONFIG"
        elif exc:
            state, code = classify(preset, None, b"", exc)
        elif kind == "s3":
            state, code = s3probe.classify(status, body)
        else:
            state, code = dbprobe.classify_clickhouse(status, body, reply.headers)
    else:
        url, headers = _request(conn, secret)
        del secret
        try:
            reply = egress.get(url, headers)
            status, body = reply.status, reply.body
        except Exception as e:  # classified below; message never returned (may contain hostnames/IPs)
            exc = e
        finally:
            headers.clear()
        state, code = classify(preset, status, body, exc)
    result = {"result": state, "error_code": code, "http_status": status,
              "latency_ms": round((time.monotonic() - started) * 1000), "at": datetime.now(timezone.utc).isoformat()}
    with tenant_session(ctx.tenant_id) as s:
        now = _row(s, cid, lock=True)
        current = s.execute(text("select version from platform.secret_versions where connection_id = :c "
                                 "and status = 'current'"), {"c": cid}).scalar_one_or_none()
        if current != tested_version or now["config"] != conn["config"] or now["auth_type"] != conn["auth_type"]:
            # The key or destination changed while we were testing: this result is about the old one.
            return result | {"superseded": True}
        _move(s, ctx, now, state, code or "test.ok", request.state.trace_id)
        s.execute(text("update platform.connections set last_test = cast(:r as jsonb) where id = :id"),
                  {"r": json.dumps(result), "id": cid})
    return result
