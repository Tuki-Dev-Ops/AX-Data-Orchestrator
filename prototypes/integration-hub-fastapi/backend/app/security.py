"""User auth (bearer API tokens) and RBAC. secret:reveal (decrypt to screen) is separate from using a
secret inside a connector, which never exposes plaintext."""
import hashlib
import secrets as pysecrets

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Grant, User

ROLE_PERMS: dict[str, set[str]] = {
    "admin": {"*"},
    "integration_engineer": {"integration:read", "integration:write", "integration:test", "integration:collect",
                             "secret:write", "provider:write", "dataset:write", "sql:query"},
    "security_officer": {"integration:read", "integration:approve", "secret:write", "secret:reveal", "secret:revoke",
                         "audit:read", "vault:rekey", "grant:write"},
    "analyst": {"integration:read", "dataset:write", "sql:query"},
    "viewer": {"integration:read"},
}
GRANTABLE = ["integration:read", "integration:write", "integration:test", "integration:collect", "secret:write",
             "secret:reveal", "secret:revoke"]


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return "udcp_" + pysecrets.token_urlsafe(32)


def current_user(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "missing bearer token")
    user = db.scalar(select(User).where(User.token_hash == hash_token(authorization[7:].strip()), User.active))
    if not user:
        raise HTTPException(401, "invalid token")
    return user


def has_perm(db: Session, user: User, perm: str, integration_id: int | None = None) -> bool:
    role = ROLE_PERMS.get(user.role, set())
    if "*" in role or perm in role:
        return True
    if integration_id is None:
        return False
    g = db.scalar(select(Grant).where(Grant.integration_id == integration_id, Grant.user_id == user.id))
    return bool(g and perm in g.permissions)


def check(db: Session, user: User, perm: str, integration_id: int | None = None) -> None:
    if not has_perm(db, user, perm, integration_id):
        raise HTTPException(403, f"permission '{perm}' required")


def require(perm: str):
    def dep(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
        check(db, user, perm)
        return user
    return dep
