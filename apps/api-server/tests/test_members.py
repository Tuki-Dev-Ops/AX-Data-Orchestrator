"""Invitations, roles and the audit chain end to end: real Keycloak tokens, real Postgres, real SMTP (Mailpit)."""
import os
import re
import time
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

import kc
from udcp.main import app

pytestmark = pytest.mark.skipif(not kc.reachable(), reason="SKIPPED: Keycloak not reachable (make up)")
client = TestClient(app, raise_server_exceptions=False)
MAILPIT = f"http://127.0.0.1:{os.environ.get('MAILPIT_PORT', '18025')}"


@pytest.fixture
def user():
    made = []

    def make():
        u = kc.User()
        made.append(u)
        return u
    yield make
    for u in made:
        u.delete()


def h(u, tid=None):
    return {"Authorization": "Bearer " + u.token()} | ({"X-Tenant-Id": str(tid)} if tid else {})


def workspace(owner) -> str:
    r = client.post("/api/v1/tenants", headers=h(owner), json={"slug": "zz_test_" + uuid.uuid4().hex[:12], "name": "팀"})
    assert r.status_code == 201
    return r.json()["id"]


def invite_token(email: str) -> str:
    for _ in range(20):  # delivery to Mailpit is async
        msgs = httpx.get(f"{MAILPIT}/api/v1/search", params={"query": f'to:"{email}"'}).json()["messages"]
        if msgs:
            body = httpx.get(f"{MAILPIT}/api/v1/message/{msgs[0]['ID']}").json()["Text"]
            return re.search(r"#token=([A-Za-z0-9_-]+)", body).group(1)
        time.sleep(0.25)
    raise AssertionError("invitation mail not delivered")


def invite(owner, tid, email, role="editor"):
    r = client.post("/api/v1/invitations", headers=h(owner, tid), json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    return r.json()


def test_invite_accept_flow_and_mail(user):
    owner, guest = user(), user()
    tid = workspace(owner)
    invite(owner, tid, guest.email, "editor")
    token = invite_token(guest.email)
    assert "token" not in client.get("/api/v1/invitations", headers=h(owner, tid)).text  # never listed back

    r = client.post("/api/v1/invitations/accept", headers=h(guest), json={"token": token})
    assert r.status_code == 200 and r.json() == {"tenant_id": tid, "role": "editor"}
    members = {m["email"]: m["role"] for m in client.get("/api/v1/members", headers=h(owner, tid)).json()}
    assert members == {owner.email: "owner", guest.email: "editor"}
    # single use
    r = client.post("/api/v1/invitations/accept", headers=h(guest), json={"token": token})
    assert r.status_code == 400 and r.json()["error_code"] == "VAL.INVITATION_INVALID"


def test_invitation_bound_to_invited_email(user):
    owner, guest, stranger = user(), user(), user()
    tid = workspace(owner)
    invite(owner, tid, guest.email)
    token = invite_token(guest.email)
    r = client.post("/api/v1/invitations/accept", headers=h(stranger), json={"token": token})
    assert r.status_code == 400 and r.json()["error_code"] == "VAL.INVITATION_INVALID"
    assert client.get("/api/v1/tenants/current", headers=h(stranger, tid)).status_code == 403


def test_revoked_invitation_cannot_be_used(user):
    owner, guest = user(), user()
    tid = workspace(owner)
    inv = invite(owner, tid, guest.email)
    token = invite_token(guest.email)
    assert client.delete(f"/api/v1/invitations/{inv['id']}", headers=h(owner, tid)).status_code == 204
    assert client.post("/api/v1/invitations/accept", headers=h(guest), json={"token": token}).status_code == 400


def join(owner, tid, u, role):
    invite(owner, tid, u.email, role)
    assert client.post("/api/v1/invitations/accept", headers=h(u), json={"token": invite_token(u.email)}).status_code == 200


def test_role_rules(user):
    owner, admin, editor = user(), user(), user()
    tid = workspace(owner)
    join(owner, tid, admin, "admin")
    join(owner, tid, editor, "viewer")
    # editors/viewers cannot manage
    r = client.post("/api/v1/invitations", headers=h(editor, tid), json={"email": "x@example.com", "role": "viewer"})
    assert r.status_code == 403
    # admin can promote viewer -> editor, but not to admin/owner, and cannot touch the owner
    assert client.patch(f"/api/v1/members/{_sub(editor)}", headers=h(admin, tid), json={"role": "editor"}).status_code == 200
    assert client.patch(f"/api/v1/members/{_sub(editor)}", headers=h(admin, tid), json={"role": "admin"}).status_code == 403
    assert client.delete(f"/api/v1/members/{_sub(owner)}", headers=h(admin, tid)).status_code == 403
    # admin cannot invite another admin
    r = client.post("/api/v1/invitations", headers=h(admin, tid), json={"email": "y@example.com", "role": "admin"})
    assert r.status_code == 403
    # the last owner can neither leave nor be demoted
    r = client.delete(f"/api/v1/members/{_sub(owner)}", headers=h(owner, tid))
    assert r.status_code == 409 and r.json()["error_code"] == "TENANT.LAST_OWNER"
    r = client.patch(f"/api/v1/members/{_sub(owner)}", headers=h(owner, tid), json={"role": "admin"})
    assert r.status_code == 409
    # once there is a second owner, the first may step down; a member may leave
    assert client.patch(f"/api/v1/members/{_sub(admin)}", headers=h(owner, tid), json={"role": "owner"}).status_code == 200
    assert client.patch(f"/api/v1/members/{_sub(owner)}", headers=h(owner, tid), json={"role": "viewer"}).status_code == 200
    assert client.delete(f"/api/v1/members/{_sub(editor)}", headers=h(editor, tid)).status_code == 204
    assert client.get("/api/v1/tenants/current", headers=h(editor, tid)).status_code == 403


def _sub(u) -> str:
    return client.get("/api/v1/me", headers=h(u)).json()["sub"]


def test_audit_chain_records_and_detects_tampering(user):
    owner, guest = user(), user()
    tid = workspace(owner)
    join(owner, tid, guest, "viewer")
    r = client.get("/api/v1/audit-events", headers=h(owner, tid)).json()
    assert r["chain_intact"] is True
    assert [e["action"] for e in reversed(r["events"])] == ["tenant.created", "invitation.created", "member.joined"]
    assert client.get("/api/v1/audit-events", headers=h(guest, tid)).status_code == 403  # viewers cannot read audit

    e = os.environ  # superuser edit simulates an attacker with DB access; the app role has no UPDATE at all
    admin = create_engine(f"postgresql+psycopg://{e['PG_ADMIN_USER']}:{e['PG_ADMIN_PASSWORD']}@127.0.0.1:{e['PG_PORT']}/{e['PG_DATABASE']}")
    with admin.begin() as c:
        c.execute(text("update audit.audit_events set detail = '{\"role\": \"owner\"}' where tenant_id = :t and seq = 3"), {"t": tid})
    r = client.get("/api/v1/audit-events", headers=h(owner, tid)).json()
    assert r["chain_intact"] is False and r["first_broken_seq"] == 3
    admin.dispose()
