"""Authentication + workspace flows against the real Keycloak realm and Postgres (no mocks)."""
import os
import time
import uuid

import httpx

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

import kc
from test_members import join
from udcp.config import OIDC_AUDIENCE, OIDC_ISSUER
from udcp.main import app

pytestmark = pytest.mark.skipif(not kc.reachable(), reason="SKIPPED: Keycloak not reachable (make up)")
client = TestClient(app, raise_server_exceptions=False)
PUBLIC = {"/api/v1/health", "/api/v1/meta/state-machines"}


@pytest.fixture
def user():
    users = []

    def make(verified=True):
        u = kc.User(verified)
        users.append(u)
        return u
    yield make
    for u in users:
        u.delete()


def auth(u, tenant=None):
    h = {"Authorization": "Bearer " + u.token()}
    return h | ({"X-Tenant-Id": str(tenant)} if tenant else {})


def slug():
    return "zz_test_" + uuid.uuid4().hex[:12]


def test_every_non_public_route_requires_a_token():
    for path, ops in app.openapi()["paths"].items():
        if path in PUBLIC or path.startswith("/api/v1/_test/"):  # routes added by other test modules
            continue
        for method in ops:
            r = client.request(method.upper(), path.replace("{", "").replace("}", ""))
            assert r.status_code == 401 and r.json()["error_code"] == "AUTH.UNAUTHENTICATED", (method, path)


@pytest.mark.parametrize("token", ["garbage", "a.b.c"])
def test_malformed_token_rejected(token):
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401 and r.json()["error_message"] == "로그인이 필요합니다."


def test_forged_token_rejected():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    forged = jwt.encode({"iss": OIDC_ISSUER, "aud": OIDC_AUDIENCE, "sub": "attacker", "email_verified": True,
                         "iat": now, "exp": now + 300}, key, algorithm="RS256", headers={"kid": "forged"})
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    hs = jwt.encode({"iss": OIDC_ISSUER, "aud": OIDC_AUDIENCE, "sub": "x", "iat": now, "exp": now + 300}, "k" * 32)
    assert client.get("/api/v1/me", headers={"Authorization": f"Bearer {hs}"}).status_code == 401


def test_unverified_email_gets_no_token(user):
    # realm verifyEmail=true: Keycloak refuses to issue tokens until the address is verified.
    # The API's own email_verified check (udcp.auth.principal) stays as defence in depth.
    import httpx
    with pytest.raises(httpx.HTTPStatusError) as e:
        user(verified=False).token()
    assert e.value.response.status_code == 400


def test_signup_to_workspace_flow(user):
    u = user()
    assert client.get("/api/v1/me", headers=auth(u)).json()["memberships"] == []
    r = client.get("/api/v1/tenants/current", headers=auth(u))
    assert r.status_code == 400 and r.json()["error_code"] == "TENANT.SELECTION_REQUIRED"

    s = slug()
    r = client.post("/api/v1/tenants", headers=auth(u), json={"slug": s, "name": "첫 워크스페이스"})
    assert r.status_code == 201 and r.json()["role"] == "owner"
    tid = r.json()["id"]
    me = client.get("/api/v1/me", headers=auth(u)).json()
    assert [(m["tenant_id"], m["role"]) for m in me["memberships"]] == [(tid, "owner")]
    cur = client.get("/api/v1/tenants/current", headers=auth(u)).json()
    assert cur["slug"] == s and cur["name"] == "첫 워크스페이스" and cur["role"] == "owner"

    r = client.post("/api/v1/tenants", headers=auth(u), json={"slug": s, "name": "dup"})
    assert r.status_code == 409 and r.json()["error_code"] == "CONFLICT.ALREADY_EXISTS"


def test_user_cannot_enter_another_users_workspace(user):
    a, b = user(), user()
    tid = client.post("/api/v1/tenants", headers=auth(a), json={"slug": slug(), "name": "A"}).json()["id"]
    r = client.get("/api/v1/tenants/current", headers=auth(b, tenant=tid))
    assert r.status_code == 403 and r.json()["error_code"] == "PERM.DENIED"
    assert client.get("/api/v1/tenants/current", headers=auth(a, tenant=tid)).json()["id"] == tid


def test_multiple_workspaces_need_explicit_selection(user):
    u = user()
    t1 = client.post("/api/v1/tenants", headers=auth(u), json={"slug": slug(), "name": "1"}).json()["id"]
    client.post("/api/v1/tenants", headers=auth(u), json={"slug": slug(), "name": "2"})
    assert client.get("/api/v1/tenants/current", headers=auth(u)).json()["error_code"] == "TENANT.SELECTION_REQUIRED"
    assert client.get("/api/v1/tenants/current", headers=auth(u, tenant=t1)).json()["id"] == t1


def test_invalid_input_does_not_echo_submitted_values(user):
    secret = "sk-ant-" + "Z" * 30
    r = client.post("/api/v1/tenants", headers=auth(user()), json={"slug": secret, "name": "x"})
    assert r.status_code == 422 and r.json()["error_code"] == "VAL.INVALID_INPUT"
    assert secret not in r.text


def _tokens(u) -> dict:
    r = httpx.post(f"{kc.BASE}/realms/udcp/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "udcp-dev-tests", "client_secret": os.environ["KEYCLOAK_DEV_TEST_CLIENT_SECRET"],
        "username": u.email, "password": u.password, "scope": "openid"})
    r.raise_for_status()
    return r.json()


def _refresh(rt: str):
    return httpx.post(f"{kc.BASE}/realms/udcp/protocol/openid-connect/token", data={
        "grant_type": "refresh_token", "client_id": "udcp-dev-tests",
        "client_secret": os.environ["KEYCLOAK_DEV_TEST_CLIENT_SECRET"], "refresh_token": rt})


def test_refresh_token_is_single_use(user):
    # realm policy (scripts/keycloak-sync.py): a stolen refresh token dies once either party uses it
    rt = _tokens(user())["refresh_token"]
    assert _refresh(rt).status_code == 200
    assert _refresh(rt).status_code == 400


def test_revoked_refresh_token_cannot_renew(user):
    # what the console does on logout (oidc-client-ts revokeTokensOnSignout)
    rt = _tokens(user())["refresh_token"]
    r = httpx.post(f"{kc.BASE}/realms/udcp/protocol/openid-connect/revoke", data={
        "client_id": "udcp-dev-tests", "client_secret": os.environ["KEYCLOAK_DEV_TEST_CLIENT_SECRET"],
        "token": rt, "token_type_hint": "refresh_token"})
    assert r.status_code == 200
    assert _refresh(rt).status_code == 400


def test_removed_member_loses_access_with_the_same_token(user):
    # access tokens live 5 minutes, but workspace access is checked against the DB on every request
    owner, member = user(), user()
    s = slug()
    tid = client.post("/api/v1/tenants", headers=auth(owner), json={"slug": s, "name": "R"}).json()["id"]
    join(owner, tid, member, "viewer")
    token = {"Authorization": "Bearer " + member.token(), "X-Tenant-Id": tid}
    assert client.get("/api/v1/tenants/current", headers=token).status_code == 200
    sub = client.get("/api/v1/me", headers=token).json()["sub"]
    assert client.delete(f"/api/v1/members/{sub}", headers=auth(owner, tid)).status_code == 204
    assert client.get("/api/v1/tenants/current", headers=token).status_code == 403
