#!/usr/bin/env python3
"""Idempotently apply UDCP's identity policy to the Keycloak realm `udcp` via the admin REST API.

Why a script: --import-realm only runs when the realm does not exist yet, so later policy changes must be applied
to existing realms. infrastructure/keycloak/import/realm-udcp.json bootstraps; this script is the source of truth
for everything below. Policy (ADR-0008, user decision 2026-12-16): sign-up and login are Google SSO only.
Development exception (user decision 2026-12-16): with APP_ENV=development and no Google credentials, local
email/password sign-up and login are enabled (verification mail goes to Mailpit) so the console can be used now.
Any other APP_ENV, or Google credentials present, restores Google-only.

Reads from the environment (make keycloak-sync loads .env): KEYCLOAK_PORT, KEYCLOAK_ADMIN_PASSWORD,
GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET. Never prints secret values.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

K = f"http://127.0.0.1:{os.environ.get('KEYCLOAK_PORT', '18080')}"
REALM = f"{K}/admin/realms/udcp"


def call(method: str, url: str, body=None, token: str | None = None, form: bool = False):
    data, headers = None, {}
    if body is not None:
        data = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method)) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:300]


def ok(status, what):
    if status >= 300:
        sys.exit(f"FAIL  {what}: HTTP {status}")
    print(f"OK    {what}")


def main() -> None:
    st, tok = call("POST", f"{K}/realms/master/protocol/openid-connect/token", {
        "grant_type": "password", "client_id": "admin-cli", "username": "udcp-admin",
        "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"]}, form=True)
    ok(st, "admin login")
    t = tok["access_token"]
    cid, secret = os.environ.get("GOOGLE_CLIENT_ID", ""), os.environ.get("GOOGLE_CLIENT_SECRET", "")
    dev_local = os.environ.get("APP_ENV") == "development" and not (cid and secret)

    # 1. Local sign-up and password reset: off (Google only), except the development exception above.
    # Sessions: 30 min idle, 10 h max; refresh tokens are single-use so a stolen one dies on next use.
    ok(call("PUT", REALM, {"ssoSessionIdleTimeout": 1800, "ssoSessionMaxLifespan": 36000,
                           "revokeRefreshToken": True, "refreshTokenMaxReuse": 0, "accessTokenLifespan": 300}, t)[0],
       "realm: session idle 30m / max 10h, single-use refresh tokens, access token 5m")
    ok(call("PUT", REALM, {"loginTheme": "nexus", "displayName": "Nexus"}, t)[0], "realm: Nexus login theme and display name")
    ok(call("PUT", REALM, {"registrationAllowed": dev_local, "resetPasswordAllowed": dev_local}, t)[0],
       "realm: local registration and password reset " + ("ON (development, no Google credentials)" if dev_local else "off"))

    # 2. Google identity provider. Google verifies email, so trust it (email_verified=true in our tokens).
    if cid and secret:
        idp = {"alias": "google", "providerId": "google", "displayName": "Google", "enabled": True,
               "trustEmail": True, "storeToken": False, "linkOnly": False,
               "firstBrokerLoginFlowAlias": "first broker login",
               # shortcut: client secret stored in Keycloak's own DB (masked in admin UI); production uses
               # Keycloak's vault SPI (${vault.*}) backed by KMS/OpenBao.
               "config": {"clientId": cid, "clientSecret": secret, "syncMode": "IMPORT",
                          "defaultScope": "openid email profile", "guiOrder": "1"}}
        exists = call("GET", f"{REALM}/identity-provider/instances/google", token=t)[0] == 200
        st = call("PUT" if exists else "POST",
                  f"{REALM}/identity-provider/instances" + ("/google" if exists else ""), idp, t)[0]
        ok(st, f"identity provider google ({'updated' if exists else 'created'})")
    else:
        print("SKIP  identity provider google: GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET not set in .env")

    # 3. Browser flow goes straight to Google (no Keycloak login form).
    st, execs = call("GET", f"{REALM}/authentication/flows/browser/executions", token=t)
    ok(st, "read browser flow")
    redirector = next(e for e in execs if e.get("providerId") == "identity-provider-redirector")
    cfg = {"alias": "udcp-google-only", "config": {"defaultProvider": "google"}}
    if redirector.get("authenticationConfig"):
        cfg_id = redirector["authenticationConfig"]
        ok(call("PUT", f"{REALM}/authentication/config/{cfg_id}", {"id": cfg_id, **cfg}, t)[0],
           "browser flow: default provider google (updated)")
    else:
        ok(call("POST", f"{REALM}/authentication/executions/{redirector['id']}/config", cfg, t)[0],
           "browser flow: default provider google (created)")

    # 3b. Google-only: the password form and organization login are off, so browser login fails closed until the
    #     Google IdP exists. Development exception: the password form is on (the redirector skips a missing IdP).
    #     Direct-grant (dev tests) is a separate flow.
    for e in execs:
        if e["level"] != 0 or e.get("displayName") not in ("forms", "Organization"):
            continue
        want = "ALTERNATIVE" if dev_local and e["displayName"] == "forms" else "DISABLED"
        if e["requirement"] != want:
            ok(call("PUT", f"{REALM}/authentication/flows/browser/executions",
                    {"id": e["id"], "requirement": want}, t)[0], f"browser flow: '{e['displayName']}' {want}")

    # 4. Names are optional (Korean names often have no separate given/family split in Google profiles),
    #    so first login never stops on a "complete your profile" form.
    st, profile = call("GET", f"{REALM}/users/profile", token=t)
    ok(st, "read user profile")
    for a in profile["attributes"]:
        if a["name"] in ("firstName", "lastName"):
            a.pop("required", None)
    ok(call("PUT", f"{REALM}/users/profile", profile, t)[0], "user profile: first/last name optional")


if __name__ == "__main__":
    main()
