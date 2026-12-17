"""Team membership: invitations, role changes, removal, leaving. Every change is audited in the same transaction.

Rules (owner > admin > editor > viewer):
- owner: invite admin/editor/viewer, set any role (incl. owner), remove anyone. The DB keeps >= 1 owner (UT002).
- admin: invite editor/viewer, change/remove editor and viewer only.
- anyone: leave (remove themselves), except the last owner.
"""
import hashlib
import secrets
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text

from .audit import MANAGERS, record, require_role
from .auth import Principal, TenantCtx, principal, tenant
from .db import engine, tenant_session
from .errors import UdcpError
from .mail import send_invitation

router = APIRouter(prefix="/api/v1")
Role = Literal["owner", "admin", "editor", "viewer"]
CAN_ASSIGN = {"owner": {"owner", "admin", "editor", "viewer"}, "admin": {"editor", "viewer"}}
CAN_MANAGE = {"owner": {"owner", "admin", "editor", "viewer"}, "admin": {"editor", "viewer"}}


class InviteIn(BaseModel):
    email: EmailStr
    role: Literal["admin", "editor", "viewer"]


class RoleIn(BaseModel):
    role: Role


class AcceptIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


def _token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


@router.get("/members")
def list_members(ctx: TenantCtx = Depends(tenant)):
    with tenant_session(ctx.tenant_id) as s:
        rows = s.execute(text("select user_sub, email, role, created_at from platform.memberships "
                              "order by created_at")).mappings().all()
    return [dict(r) for r in rows]


@router.post("/invitations", status_code=201)
def invite(body: InviteIn, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, MANAGERS)
    if body.role not in CAN_ASSIGN[ctx.role]:
        raise UdcpError("PERM.DENIED", f"{ctx.role} cannot invite {body.role}")
    email, token = body.email.lower(), secrets.token_urlsafe(32)
    with tenant_session(ctx.tenant_id) as s:
        if s.execute(text("select 1 from platform.memberships where email = :e"), {"e": email}).first():
            raise UdcpError("CONFLICT.ALREADY_EXISTS", "already a member")
        inv_id, expires = s.execute(text("""insert into platform.invitations (tenant_id, email, role, token_hash, invited_by)
            values (:t, :e, :r, :h, :by) returning id, expires_at"""),
            {"t": ctx.tenant_id, "e": email, "r": body.role, "h": _token_hash(token), "by": ctx.principal.sub}).one()
        workspace = s.execute(text("select name from platform.tenants")).scalar_one()
        record(s, ctx.tenant_id, ctx.principal.sub, "invitation.created", "invitation", str(inv_id),
               {"email": email, "role": body.role}, request.state.trace_id)
        # Sent inside the transaction: if mail fails, the invitation is rolled back instead of dangling.
        send_invitation(email, workspace, ctx.principal.email, body.role, token)
    return {"id": inv_id, "email": email, "role": body.role, "expires_at": expires}


@router.get("/invitations")
def list_invitations(ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, MANAGERS)
    with tenant_session(ctx.tenant_id) as s:
        rows = s.execute(text("""select id, email, role, invited_by, created_at, expires_at from platform.invitations
            where accepted_at is null and revoked_at is null and expires_at > now() order by created_at desc""")).mappings()
        return [dict(r) for r in rows]


@router.delete("/invitations/{inv_id}", status_code=204)
def revoke_invitation(inv_id: uuid.UUID, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, MANAGERS)
    with tenant_session(ctx.tenant_id) as s:
        n = s.execute(text("update platform.invitations set revoked_at = now() "
                           "where id = :i and accepted_at is null and revoked_at is null"), {"i": inv_id}).rowcount
        if n == 0:
            raise UdcpError("VAL.NOT_FOUND")
        record(s, ctx.tenant_id, ctx.principal.sub, "invitation.revoked", "invitation", str(inv_id),
               trace_id=request.state.trace_id)


@router.post("/invitations/accept")
def accept_invitation(body: AcceptIn, request: Request, p: Principal = Depends(principal)):
    if not p.email:
        raise UdcpError("VAL.INVITATION_INVALID", "token has no email")
    with engine.begin() as c:  # invitee has no tenant yet; the definer function checks token + email match
        tid, role = c.execute(text("select * from platform.accept_invitation(:h, :s, :e)"),
                              {"h": _token_hash(body.token), "s": p.sub, "e": p.email}).one()
    with tenant_session(tid) as s:
        record(s, tid, p.sub, "member.joined", "member", p.sub, {"role": role, "email": p.email.lower()},
               request.state.trace_id)
    return {"tenant_id": tid, "role": role}


def _target_role(s, sub: str) -> str:
    role = s.execute(text("select role from platform.memberships where user_sub = :s"), {"s": sub}).scalar()
    if role is None:
        raise UdcpError("VAL.NOT_FOUND")
    return role


@router.patch("/members/{sub}")
def change_role(sub: str, body: RoleIn, request: Request, ctx: TenantCtx = Depends(tenant)):
    require_role(ctx, MANAGERS)
    with tenant_session(ctx.tenant_id) as s:
        current = _target_role(s, sub)
        if current not in CAN_MANAGE[ctx.role] or body.role not in CAN_ASSIGN[ctx.role]:
            raise UdcpError("PERM.DENIED", f"{ctx.role} cannot change {current} to {body.role}")
        s.execute(text("update platform.memberships set role = :r where user_sub = :s"), {"r": body.role, "s": sub})
        record(s, ctx.tenant_id, ctx.principal.sub, "member.role_changed", "member", sub,
               {"from": current, "to": body.role}, request.state.trace_id)
    return {"user_sub": sub, "role": body.role}


@router.delete("/members/{sub}", status_code=204)
def remove_member(sub: str, request: Request, ctx: TenantCtx = Depends(tenant)):
    leaving = sub == ctx.principal.sub
    with tenant_session(ctx.tenant_id) as s:
        current = _target_role(s, sub)
        if not leaving:
            require_role(ctx, MANAGERS)
            if current not in CAN_MANAGE[ctx.role]:
                raise UdcpError("PERM.DENIED", f"{ctx.role} cannot remove {current}")
        s.execute(text("delete from platform.memberships where user_sub = :s"), {"s": sub})
        record(s, ctx.tenant_id, ctx.principal.sub, "member.left" if leaving else "member.removed", "member", sub,
               {"role": current}, request.state.trace_id)
