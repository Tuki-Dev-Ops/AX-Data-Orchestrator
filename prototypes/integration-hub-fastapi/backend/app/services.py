"""Hub services: vault access, connector construction, testing, fetching, OAuth, collection."""
import base64
import hashlib
import hmac
import json
import secrets as pysecrets
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import vault
from .config import settings
from .connectors import REGISTRY, ConnectorError, NotSupported, TestResult
from .connectors.http import classify_status
from .models import (CollectionRun, ConnectionTest, Dataset, DatasetRow, EventLog, Integration, Provider, Secret,
                     SecretAccessLog, UsageLog, User, now)
from .redact import redact, secret_values

STATUS_BY_RESULT = {"SUCCESS": "CONNECTED", "AUTH_FAILED": "AUTH_FAILED", "PERMISSION_DENIED": "AUTH_FAILED",
                    "INVALID_CONFIG": "INVALID_CONFIG"}


def json_safe(rows):
    return json.loads(json.dumps(rows, default=str))


# ---------- logging ----------
def log_event(db: Session, integration_id, event: str, message: str, *, level="info", user: User | None = None,
              known=()):
    db.add(EventLog(integration_id=integration_id, level=level, event=event, message=redact(message, known),
                    user_id=user.id if user else None))


def log_access(db, integration: Integration, action: str, user=None, secret: Secret | None = None, reason=None):
    db.add(SecretAccessLog(secret_id=secret.id if secret else None, integration_id=integration.id,
                           user_id=user.id if user else None, action=action, reason=reason,
                           environment=integration.environment))


# ---------- vault ----------
def assert_env(integration: Integration):
    if integration.environment != settings.app_env:
        raise HTTPException(409, f"{integration.environment} secrets cannot be stored or used on the "
                                 f"{settings.app_env} server")


def active_secret(db, integration) -> Secret | None:
    return db.scalar(select(Secret).where(Secret.integration_id == integration.id, Secret.status == "active")
                     .order_by(Secret.version.desc()))


def store_secret(db, integration, data: dict, user, *, expires_at=None, action="create", reason=None) -> Secret:
    assert_env(integration)
    prev = active_secret(db, integration)
    version = (db.scalar(select(func.max(Secret.version)).where(Secret.integration_id == integration.id)) or 0) + 1
    kid, nonce, ct = vault.encrypt(data, integration_id=integration.id, env=integration.environment, version=version)
    if prev:
        prev.status = "superseded"
    row = Secret(integration_id=integration.id, environment=integration.environment, version=version, key_id=kid,
                 nonce=nonce, ciphertext=ct, masked=vault.mask(data), expires_at=expires_at,
                 created_by=user.id if user else None)
    db.add(row)
    db.flush()
    log_access(db, integration, action, user, row, reason)
    return row


def decrypt_secret(db, integration, user, action: str, reason: str | None = None, *, check_expiry=True):
    assert_env(integration)
    row = active_secret(db, integration)
    if not row:
        return None, {}
    if check_expiry and row.expires_at and row.expires_at <= now():
        raise HTTPException(409, f"secret v{row.version} expired at {row.expires_at.isoformat()}: rotate the key")
    data = vault.decrypt(row.key_id, row.nonce, row.ciphertext, integration_id=integration.id,
                         env=integration.environment, version=row.version)
    log_access(db, integration, action, user, row, reason)
    return row, data


# ---------- OAuth 2.0 ----------
def redirect_uri(integration) -> str:
    return integration.config.get("redirect_uri") or f"{settings.public_url}/api/oauth/callback"


def _sign(payload: str) -> str:
    if not settings.app_secret:
        raise HTTPException(500, "UDCP_APP_SECRET is not configured")
    return hmac.new(settings.app_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def sign_state(integration_id: int, user_id: int) -> str:
    payload = f"{integration_id}.{user_id}.{int(time.time()) + 600}.{pysecrets.token_urlsafe(8)}"
    return base64.urlsafe_b64encode(f"{payload}.{_sign(payload)}".encode()).decode()


def verify_state(state: str) -> tuple[int, int]:
    try:
        payload, sig = base64.urlsafe_b64decode(state.encode()).decode().rsplit(".", 1)
        iid, uid, exp, _ = payload.split(".", 3)
    except Exception:
        raise HTTPException(400, "malformed OAuth state")
    if not hmac.compare_digest(sig, _sign(payload)):
        raise HTTPException(400, "invalid OAuth state signature")
    if int(exp) < time.time():
        raise HTTPException(400, "OAuth state expired")
    return int(iid), int(uid)


def authorize_url(integration, state: str) -> str:
    cfg = integration.config
    if cfg.get("grant_type", "authorization_code") != "authorization_code" or not cfg.get("authorization_url"):
        raise HTTPException(400, "integration is not configured for the authorization code flow")
    q = {"response_type": "code", "client_id": cfg["client_id"], "redirect_uri": redirect_uri(integration),
         "state": state, **(cfg.get("authorize_params") or {})}
    if cfg.get("scope"):
        q["scope"] = cfg["scope"]
    url = cfg["authorization_url"]
    return url + ("&" if "?" in url else "?") + urlencode(q)


def token_request(cfg: dict, secret: dict, data: dict) -> dict:
    # shortcut: client_secret_post only; add client_secret_basic if a provider rejects body credentials.
    data = {**data, "client_id": cfg["client_id"], "client_secret": secret.get("client_secret", "")}
    try:
        r = httpx.post(cfg["token_url"], data=data, headers={"Accept": "application/json"}, timeout=15)
    except httpx.TimeoutException:
        raise ConnectorError("TIMEOUT", "token endpoint timed out")
    except httpx.TransportError as e:
        raise ConnectorError("CONNECTION_FAILED", f"token endpoint unreachable: {e}")
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code >= 400 or "access_token" not in body:
        result = "AUTH_FAILED" if r.status_code in (200, 400, 401) else classify_status(r.status_code, r.headers)
        raise ConnectorError(result, f"token endpoint HTTP {r.status_code}: {body.get('error', '')} "
                                     f"{body.get('error_description', '')}".strip(), r.status_code)
    out = {"access_token": body["access_token"]}
    if body.get("refresh_token"):
        out["refresh_token"] = body["refresh_token"]
    if body.get("expires_in"):
        out["token_expires_at"] = (now() + timedelta(seconds=int(body["expires_in"]))).isoformat()
    return out


def ensure_access_token(db, integration, secret: dict, user) -> dict:
    exp = secret.get("token_expires_at")
    if secret.get("access_token") and (not exp or datetime.fromisoformat(exp) > now() + timedelta(seconds=60)):
        return secret
    cfg = integration.config
    if cfg.get("grant_type") == "client_credentials":
        data = {"grant_type": "client_credentials", **({"scope": cfg["scope"]} if cfg.get("scope") else {})}
    elif secret.get("refresh_token"):
        data = {"grant_type": "refresh_token", "refresh_token": secret["refresh_token"]}
    else:
        raise ConnectorError("AUTH_FAILED", "OAuth authorization required: click 'Authorize' to obtain tokens")
    new = {**secret, **token_request(cfg, secret, data)}
    prev = active_secret(db, integration)
    store_secret(db, integration, new, user, expires_at=prev.expires_at if prev else None, action="oauth_refresh",
                 reason=data["grant_type"])
    return new


def exchange_code(db, integration, code: str, user):
    row, secret = decrypt_secret(db, integration, user, "use", "oauth code exchange")
    tokens = token_request(integration.config, secret, {"grant_type": "authorization_code", "code": code,
                                                        "redirect_uri": redirect_uri(integration)})
    store_secret(db, integration, {**secret, **tokens}, user, expires_at=row.expires_at if row else None,
                 action="oauth_authorize")


# ---------- connectors ----------
def connector_config(integration: Integration, provider: Provider) -> dict:
    cfg = integration.config
    return {**cfg, "auth_method": integration.auth_method,
            "headers": {**(provider.default_headers or {}), **(cfg.get("headers") or {})},
            "test_path": cfg.get("test_path") or provider.test_path}


def build_connector(db, integration, user, purpose: str):
    provider = db.get(Provider, integration.provider_id)
    cls = REGISTRY.get(provider.connector_type)
    if not cls:
        raise HTTPException(400, f"no connector registered for type '{provider.connector_type}'")
    _, secret = decrypt_secret(db, integration, user, "use", purpose)
    if integration.auth_method == "oauth2":
        secret = ensure_access_token(db, integration, secret, user)
    return cls(integration.endpoint, connector_config(integration, provider), secret), secret, provider


def run_test(db, integration, user) -> ConnectionTest:
    known, provider = [], db.get(Provider, integration.provider_id)
    try:
        conn, secret, provider = build_connector(db, integration, user, "connection test")
        known = secret_values(secret)
        res = conn.test_connection()
    except ConnectorError as e:
        res = TestResult(e.result, e.message, e.http_status)
    except HTTPException as e:
        res = TestResult("INVALID_CONFIG", str(e.detail))
    except vault.VaultError as e:
        res = TestResult("INVALID_CONFIG", f"vault: {e}")
    except Exception as e:  # a connector bug must still produce a recorded, redacted result
        res = TestResult("CONNECTION_FAILED", f"{type(e).__name__}: {e}")
    checks = [{**c, "detail": redact(c.get("detail"), known) if isinstance(c.get("detail"), str) else c.get("detail")}
              for c in res.checks]
    test = ConnectionTest(integration_id=integration.id, result=res.result, http_status=res.http_status,
                          latency_ms=res.latency_ms, checks=json_safe(checks), message=redact(res.message, known),
                          user_id=user.id)
    db.add(test)
    integration.status = STATUS_BY_RESULT.get(res.result, "DISCONNECTED")
    integration.last_tested_at = now()
    db.add(UsageLog(integration_id=integration.id, operation="test", status=res.result, latency_ms=res.latency_ms,
                    est_cost=provider.cost_per_call if res.http_status else 0.0, user_id=user.id))
    log_event(db, integration.id, "connection_test", f"{res.result}: {res.message}",
              level="info" if res.result == "SUCCESS" else "warn", user=user, known=known)
    db.commit()
    return test


def run_op(db, integration, user, operation: str, fn):
    """Run fn(connector) with usage + redacted error logging. Maps connector failures to HTTP errors."""
    known, status, records, t = [], "SUCCESS", 0, time.monotonic()
    provider = db.get(Provider, integration.provider_id)
    try:
        conn, secret, provider = build_connector(db, integration, user, operation)
        known = secret_values(secret)
        out = fn(conn)
        records = len(out.rows) if hasattr(out, "rows") else 0
        return out
    except NotSupported as e:
        status = "INVALID_CONFIG"
        raise HTTPException(400, str(e))
    except ConnectorError as e:
        status = e.result
        raise HTTPException(502, redact(f"{e.result}: {e.message}", known))
    except HTTPException as e:
        status = "INVALID_CONFIG"
        raise
    except vault.VaultError as e:
        status = "INVALID_CONFIG"
        raise HTTPException(409, f"vault: {e}")
    except Exception as e:
        status = "CONNECTION_FAILED"
        raise HTTPException(502, redact(f"{type(e).__name__}: {e}", known))
    finally:
        db.add(UsageLog(integration_id=integration.id, operation=operation, status=status, records=records,
                        latency_ms=int((time.monotonic() - t) * 1000), est_cost=provider.cost_per_call, user_id=user.id))
        log_event(db, integration.id, operation, f"{status} ({records} records)",
                  level="info" if status == "SUCCESS" else "error", user=user, known=known)
        db.commit()


# ---------- collection ----------
def run_collection(db, dataset: Dataset, user) -> CollectionRun:
    integration = db.get(Integration, dataset.integration_id)
    if not integration.enabled:
        raise HTTPException(409, "integration is disabled")
    if not integration.approved:
        raise HTTPException(409, "integration must be approved before collecting data")
    run = CollectionRun(dataset_id=dataset.id, status="running", user_id=user.id)
    db.add(run)
    db.commit()
    try:
        res = run_op(db, integration, user, "collect", lambda c: c.fetch(dataset.params or {}))
        rows = json_safe(res.rows)
        if (dataset.params or {}).get("mode", "replace") == "replace":
            db.execute(delete(DatasetRow).where(DatasetRow.dataset_id == dataset.id))
        db.add_all(DatasetRow(dataset_id=dataset.id, run_id=run.id, data=r) for r in rows)
        db.flush()
        dataset.row_count = db.scalar(select(func.count()).where(DatasetRow.dataset_id == dataset.id))
        dataset.last_run_at = now()
        run.status, run.records = "success", len(rows)
    except HTTPException as e:
        db.rollback()
        run = db.get(CollectionRun, run.id)
        run.status, run.error = "failed", str(e.detail)
    run.finished_at = now()
    db.commit()
    return run
