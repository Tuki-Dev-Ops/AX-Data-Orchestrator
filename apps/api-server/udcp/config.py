import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # repo root
ENVIRONMENTS = ("development", "staging", "production")


def db_url(role: str) -> str:
    """DSN for one DB role (app, migrator, system). DATABASE_URL_<ROLE> overrides; else built from PG_* env."""
    e = os.environ
    if url := e.get(f"DATABASE_URL_{role.upper()}") or (role == "app" and e.get("DATABASE_URL")):
        return url
    return (f"postgresql+psycopg://udcp_{role}:{e[f'PG_{role.upper()}_PASSWORD']}@{e.get('PG_HOST', '127.0.0.1')}"
            f":{e.get('PG_PORT', '15432')}/{e.get('PG_DATABASE', 'udcp')}")


APP_ENV = os.environ.get("APP_ENV", "development")
if APP_ENV not in ENVIRONMENTS:
    raise RuntimeError(f"APP_ENV must be one of {ENVIRONMENTS}")
DATABASE_URL = db_url("app")

# OIDC (Keycloak realm "udcp"). The API only accepts access tokens issued for this audience.
OIDC_ISSUER = os.environ.get("OIDC_ISSUER") or f"http://127.0.0.1:{os.environ.get('KEYCLOAK_PORT', '18080')}/realms/udcp"
OIDC_AUDIENCE = os.environ.get("OIDC_AUDIENCE", "udcp-api")

# Outbound mail (dev: Mailpit sink on loopback; production: a real provider with SPF/DKIM).
SMTP_HOST = os.environ.get("SMTP_HOST", "127.0.0.1")
SMTP_PORT = int(os.environ.get("SMTP_PORT") or os.environ.get("MAILPIT_SMTP_PORT", "11025"))
MAIL_FROM = os.environ.get("MAIL_FROM", "UDCP <no-reply@udcp.local>")
CONSOLE_URL = os.environ.get("CONSOLE_URL", "http://127.0.0.1:5173")
