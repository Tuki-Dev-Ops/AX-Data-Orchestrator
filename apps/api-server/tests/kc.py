"""Real Keycloak helpers for tests (realm udcp). Users are created via the admin API and deleted afterwards."""
import base64
import os
import uuid

import httpx

BASE = f"http://127.0.0.1:{os.environ.get('KEYCLOAK_PORT', '18080')}"


def reachable() -> bool:
    try:
        return httpx.get(f"{BASE}/realms/udcp/.well-known/openid-configuration", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


def _admin() -> dict:
    r = httpx.post(f"{BASE}/realms/master/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "admin-cli", "username": "udcp-admin",
        "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"]})
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}


class User:
    def __init__(self, verified: bool = True):
        self.email = f"t-{uuid.uuid4().hex[:10]}@example.com"
        self.password = base64.b64encode(os.urandom(18)).decode()
        r = httpx.post(f"{BASE}/admin/realms/udcp/users", headers=_admin(), json={
            "username": self.email, "email": self.email, "firstName": "Test", "lastName": "User",
            "enabled": True, "emailVerified": verified,
            "credentials": [{"type": "password", "value": self.password, "temporary": False}]})
        r.raise_for_status()
        self.id = r.headers["Location"].rsplit("/", 1)[1]

    def token(self) -> str:
        r = httpx.post(f"{BASE}/realms/udcp/protocol/openid-connect/token", data={
            "grant_type": "password", "client_id": "udcp-dev-tests",
            "client_secret": os.environ["KEYCLOAK_DEV_TEST_CLIENT_SECRET"],
            "username": self.email, "password": self.password, "scope": "openid"})
        r.raise_for_status()
        return r.json()["access_token"]

    def delete(self) -> None:
        httpx.delete(f"{BASE}/admin/realms/udcp/users/{self.id}", headers=_admin())
