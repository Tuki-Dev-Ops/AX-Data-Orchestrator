"""Auth method schemas. The Control Center renders every auth form from these (one UI engine).

Fields with secret=True go to the vault; the rest are stored as plain integration config.
Provider presets override `default` values through Provider.defaults.
"""


def F(name, label, type="text", *, secret=False, required=True, default=None, options=None, help=None):
    return dict(name=name, label=label, type=type, secret=secret, required=required, default=default,
                options=options, help=help)


AUTH_SCHEMAS: dict[str, dict] = {
    "none": {"label": "No authentication", "fields": []},
    "api_key": {"label": "API Key", "fields": [
        F("api_key", "API Key", "password", secret=True),
        F("header_name", "Header Name", default="X-API-Key"),
        F("location", "전달 위치", "select", default="header", options=["header", "query"]),
        F("query_param", "Query parameter name", required=False, default="api_key", help="Used when 전달 위치 = query"),
    ]},
    "bearer": {"label": "Bearer Token", "fields": [
        F("access_token", "Access Token", "password", secret=True),
    ]},
    "oauth2": {"label": "OAuth 2.0", "fields": [
        F("grant_type", "Grant Type", "select", default="authorization_code",
          options=["authorization_code", "client_credentials"]),
        F("client_id", "Client ID"),
        F("client_secret", "Client Secret", "password", secret=True),
        F("authorization_url", "Authorization URL", "url", required=False),
        F("token_url", "Token URL", "url"),
        F("redirect_uri", "Redirect URI", "url", required=False,
          help="Default: <PUBLIC_URL>/api/oauth/callback — register this at the provider"),
        F("scope", "Scope", required=False),
        F("refresh_token", "Refresh Token", "password", secret=True, required=False),
    ]},
    "basic": {"label": "Basic Auth", "fields": [
        F("username", "Username"),
        F("password", "Password", "password", secret=True),
    ]},
    "database": {"label": "Database Credentials", "fields": [
        F("host", "Host"),
        F("port", "Port", "number"),
        F("database", "Database", required=False),
        F("username", "Username", required=False),
        F("password", "Password", "password", secret=True, required=False),
        F("ssl_mode", "SSL Mode", "select", default="prefer", options=["disable", "prefer", "require", "verify-full"]),
    ]},
    "aws_keys": {"label": "Access Key (S3 / MinIO)", "fields": [
        F("access_key_id", "Access Key ID", "password", secret=True),
        F("secret_access_key", "Secret Access Key", "password", secret=True),
        F("region", "Region", default="us-east-1"),
        F("bucket", "Bucket", required=False),
    ]},
    "custom": {"label": "Custom", "fields": [
        F("headers", "사용자 정의 Header", "keyvalue", secret=True, required=False),
        F("params", "사용자 정의 인증 필드 (query parameters)", "keyvalue", secret=True, required=False),
    ]},
}

SECRET_FIELDS = {m: [f["name"] for f in s["fields"] if f["secret"]] for m, s in AUTH_SCHEMAS.items()}


def split_credentials(method: str, values: dict, defaults: dict | None = None, *, require_secrets=True):
    """Return (config, secret, errors) for submitted form values."""
    if method not in AUTH_SCHEMAS:
        return {}, {}, [f"unknown auth method '{method}'"]
    defaults = defaults or {}
    config, secret, errors = {}, {}, []
    for f in AUTH_SCHEMAS[method]["fields"]:
        v = values.get(f["name"])
        if v in (None, "") and not f["secret"]:
            v = defaults.get(f["name"], f["default"])
        if f["type"] == "keyvalue":
            v = {str(k).strip(): str(x) for k, x in (v or {}).items() if str(k).strip()}
        elif f["type"] == "number" and v not in (None, ""):
            try:
                v = int(v)
            except (TypeError, ValueError):
                errors.append(f"{f['label']} must be a number")
                continue
        if f["type"] == "select" and v not in (None, "") and v not in f["options"]:
            errors.append(f"{f['label']} must be one of {f['options']}")
        empty = v in (None, "", {})
        if empty and f["required"] and (require_secrets or not f["secret"]):
            errors.append(f"{f['label']} is required")
        if not empty:
            (secret if f["secret"] else config)[f["name"]] = v
    return config, secret, errors
