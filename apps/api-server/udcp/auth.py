"""OIDC bearer authentication and tenant selection.

ADR-0007: a request's tenant comes only from a verified identity plus a membership row, never from the client alone.
Routes take `principal` (who) or `tenant` (who + which workspace); tests enforce that every non-public route does.
"""
import uuid
from dataclasses import dataclass
from functools import cache

import jwt
from fastapi import Depends, Header
from sqlalchemy import text

from .config import OIDC_AUDIENCE, OIDC_ISSUER
from .db import engine
from .errors import UdcpError


@dataclass(frozen=True)
class Principal:
    sub: str
    email: str | None


@dataclass(frozen=True)
class TenantCtx:
    tenant_id: uuid.UUID
    role: str
    principal: Principal


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{OIDC_ISSUER}/protocol/openid-connect/certs", cache_keys=True, lifespan=300)


def principal(authorization: str | None = Header(default=None)) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise UdcpError("AUTH.UNAUTHENTICATED")
    token = authorization[7:].strip()
    try:
        key = _jwks().get_signing_key_from_jwt(token).key
    except jwt.PyJWKClientConnectionError as e:
        raise UdcpError("AUTH.PROVIDER_UNAVAILABLE", type(e).__name__)
    except jwt.PyJWTError as e:
        raise UdcpError("AUTH.UNAUTHENTICATED", type(e).__name__)
    try:  # algorithms pinned: no alg=none / HS256 key-confusion
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=OIDC_AUDIENCE, issuer=OIDC_ISSUER,
                            options={"require": ["exp", "iat", "iss", "aud", "sub"]}, leeway=30)
    except jwt.PyJWTError as e:
        raise UdcpError("AUTH.UNAUTHENTICATED", type(e).__name__)
    if claims.get("email_verified") is not True:
        raise UdcpError("PERM.DENIED", "email not verified")
    return Principal(claims["sub"], claims.get("email"))


def memberships_of(sub: str) -> list[dict]:
    with engine.begin() as c:
        return [dict(r) for r in c.execute(text("select * from platform.memberships_of(:s)"), {"s": sub}).mappings()]


def tenant(p: Principal = Depends(principal), x_tenant_id: uuid.UUID | None = Header(default=None)) -> TenantCtx:
    ms = memberships_of(p.sub)
    if x_tenant_id is None:
        if len(ms) != 1:
            raise UdcpError("TENANT.SELECTION_REQUIRED")
        m = ms[0]
    else:
        m = next((m for m in ms if m["tenant_id"] == x_tenant_id), None)
        if m is None:
            raise UdcpError("PERM.DENIED", "not a member of the requested tenant")
    return TenantCtx(m["tenant_id"], m["role"], p)
