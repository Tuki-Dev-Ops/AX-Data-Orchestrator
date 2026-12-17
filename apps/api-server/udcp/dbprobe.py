"""PostgreSQL connection test: log in and disconnect, sending no query (stage 2b).

The host goes through the same egress guard as HTTP (egress.pin): resolved once, connected by IP (hostaddr) while
TLS still verifies and sends SNI for the name, private addresses and unencrypted traffic only when allowlisted.
"""
import os
import re
import socket

import psycopg

from . import egress

SSLMODES = ("verify-full", "require", "disable")
# libpq reads PGSERVICE, PGSSLROOTCERT, PGREQUIREAUTH, ... from the environment; none may steer a tenant's test.
# (Our own settings are PG_<NAME>, which libpq ignores.)
for _k in [k for k in os.environ if re.match(r"PG[A-Z]", k)]:
    del os.environ[_k]
# libpq connection errors carry no SQLSTATE, so they are matched on the server/libpq message text.
# shortcut: English messages only; a server with localized lc_messages lands on DB.CONNECTION_FAILED.
# Upgrade when psycopg exposes the startup-packet SQLSTATE.
MESSAGES = (
    ("authentication method requirement", "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),  # require_auth refused
    ("password authentication failed", "AUTH_FAILED", "AUTH.INVALID_CREDENTIALS"),
    ("no pg_hba.conf entry", "PERMISSION_DENIED", "PERM.DENIED"),
    ("permission denied", "PERMISSION_DENIED", "PERM.DENIED"),
    ("too many connections", "RATE_LIMITED", "RATE.LIMITED"),
    ("does not exist", "CONNECTION_FAILED", "VAL.INVALID_CONFIG"),
    ("SSL", "CONNECTION_FAILED", "NET.TLS_FAILED"),
    ("certificate", "CONNECTION_FAILED", "NET.TLS_FAILED"),
    ("Connection refused", "CONNECTION_FAILED", "NET.CONNECT_REFUSED"),
    ("timeout expired", "TIMEOUT", "TIMEOUT.CONNECT"),
)


def probe(cfg: dict, secret: dict) -> None:
    ip = egress.pin(cfg["host"], cfg["port"], plain=cfg["sslmode"] == "disable")
    kw = dict(host=cfg["host"], hostaddr=ip, port=cfg["port"], dbname=cfg["database"], user=secret["username"],
              password=secret["password"], sslmode=cfg["sslmode"], connect_timeout=5, gssencmode="disable",
              sslcertmode="disable",  # never offer this server's own client certificate to a user-chosen host
              passfile="/dev/null", application_name="udcp-connection-test",
              # The server must not pick cleartext/GSS auth; md5 only when the server's certificate was verified.
              require_auth="scram-sha-256,md5" if cfg["sslmode"] == "verify-full" else "scram-sha-256")
    if cfg["sslmode"] == "verify-full":
        kw["sslrootcert"] = "system"
    # A successful login proves the credentials. No query is sent: once logged in, only the server would bound it,
    # while connect_timeout bounds the whole login on our side.
    psycopg.connect(**kw, autocommit=True).close()


def classify(exc: Exception | None) -> tuple[str, str | None]:
    if exc is None:
        return "CONNECTED", None
    if isinstance(exc, egress.Blocked):
        return "CONNECTION_FAILED", "NET.EGRESS_BLOCKED"
    if isinstance(exc, socket.gaierror):
        return "CONNECTION_FAILED", "NET.DNS_FAILED"
    if isinstance(exc, psycopg.errors.ConnectionTimeout):
        return "TIMEOUT", "TIMEOUT.CONNECT"
    msg = str(exc)
    for needle, state, code in MESSAGES:
        if needle in msg:
            return state, code
    return "CONNECTION_FAILED", "DB.CONNECTION_FAILED"
