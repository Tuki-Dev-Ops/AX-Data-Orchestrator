"""Self-service workspaces: who am I, create a workspace, read the current workspace."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from .audit import record
from .auth import Principal, TenantCtx, memberships_of, principal, tenant
from .db import engine, tenant_session
from .errors import UdcpError

router = APIRouter(prefix="/api/v1")
# shortcut: fixed per-user cap against sign-up abuse; move to plan-based quotas when billing lands.
MAX_OWNED_TENANTS = 10


class TenantIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z][a-z0-9_]{1,40}$")
    name: str = Field(min_length=1, max_length=100)


@router.get("/me")
def me(p: Principal = Depends(principal)):
    return {"sub": p.sub, "email": p.email, "memberships": memberships_of(p.sub)}


@router.post("/tenants", status_code=201)
def create_tenant(body: TenantIn, request: Request, p: Principal = Depends(principal)):
    if sum(m["role"] == "owner" for m in memberships_of(p.sub)) >= MAX_OWNED_TENANTS:
        raise UdcpError("PERM.DENIED", "workspace limit reached")
    with engine.begin() as c:  # duplicate slug -> 23505 -> CONFLICT.ALREADY_EXISTS (main.on_db_error)
        tid = c.execute(text("select platform.provision_tenant(:slug, :name, :sub, :email)"),
                        {"slug": body.slug, "name": body.name, "sub": p.sub, "email": p.email}).scalar_one()
    with tenant_session(tid) as s:
        record(s, tid, p.sub, "tenant.created", "tenant", str(tid), {"slug": body.slug}, request.state.trace_id)
    return {"id": tid, "slug": body.slug, "name": body.name, "role": "owner"}


@router.get("/tenants/current")
def current_tenant(ctx: TenantCtx = Depends(tenant)):
    with tenant_session(ctx.tenant_id) as s:  # RLS: only this tenant's row is visible
        row = s.execute(text("select id, slug, name, state, created_at from platform.tenants")).mappings().one()
    return {**row, "role": ctx.role}
