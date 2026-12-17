"""Secrets Vault: AES-256-GCM with per-environment keyrings loaded from the process environment.

Keys are never stored in the DB. Each server only loads the keyring for its own APP_ENV, so a
development server cannot decrypt (or use) staging/production secrets and vice versa.
Ciphertext is bound to (integration, environment, version) via AAD, so copying a row between
integrations or environments makes decryption fail.

Keyring format:  UDCP_VAULT_KEYS_<ENV>="k2:<base64 32 bytes>,k1:<base64 32 bytes>"  (first = current)
"""
import base64
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import settings


class VaultError(Exception):
    pass


def _keyring(env: str) -> dict[str, bytes]:
    if env != settings.app_env:
        raise VaultError(f"'{env}' secrets cannot be used by the {settings.app_env} server")
    ring: dict[str, bytes] = {}
    for part in filter(None, (p.strip() for p in os.environ.get(f"UDCP_VAULT_KEYS_{env.upper()}", "").split(","))):
        kid, _, b64 = part.partition(":")
        key = base64.b64decode(b64)
        if len(key) != 32:
            raise VaultError(f"vault key '{kid}' for {env} must be 32 bytes")
        ring[kid] = key
    if not ring:
        raise VaultError(f"no vault key configured for {env} (set UDCP_VAULT_KEYS_{env.upper()})")
    return ring


def current_key_id(env: str) -> str:
    return next(iter(_keyring(env)))


def _aad(integration_id: int, env: str, version: int) -> bytes:
    return f"udcp:{integration_id}:{env}:{version}".encode()


def encrypt(data: dict, *, integration_id: int, env: str, version: int) -> tuple[str, bytes, bytes]:
    ring = _keyring(env)
    kid = next(iter(ring))
    nonce = os.urandom(12)
    ct = AESGCM(ring[kid]).encrypt(nonce, json.dumps(data).encode(), _aad(integration_id, env, version))
    return kid, nonce, ct


def decrypt(key_id: str, nonce: bytes, ct: bytes, *, integration_id: int, env: str, version: int) -> dict:
    ring = _keyring(env)
    if key_id not in ring:
        raise VaultError(f"vault key '{key_id}' is not loaded in this environment")
    if not ct:
        raise VaultError("secret material was destroyed (revoked)")
    try:
        pt = AESGCM(ring[key_id]).decrypt(nonce, ct, _aad(integration_id, env, version))
    except InvalidTag:
        raise VaultError("decryption failed: wrong key, tampered data or secret bound to another integration")
    return json.loads(pt)


def mask(value):
    if isinstance(value, dict):
        return {k: mask(v) for k, v in value.items()}
    s = str(value or "")
    if not s:
        return ""
    return "•" * 8 + s[-4:] if len(s) >= 16 else "•" * 8


def generate_key() -> str:
    return base64.b64encode(os.urandom(32)).decode()
