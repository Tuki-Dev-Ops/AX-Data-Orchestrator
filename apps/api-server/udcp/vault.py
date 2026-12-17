"""Secrets Vault: envelope encryption for connection secrets (docs/security/security-architecture.md §3).

- Every secret version gets its own 256-bit DEK; the secret is sealed with AES-256-GCM under the DEK, and the DEK is
  sealed under the environment KEK. Only ciphertext, the wrapped DEK and the KEK id reach the database.
- AAD binds both to tenant:connection:environment:version, so a row copied to another tenant, connection,
  environment or version fails to decrypt.
- Each process loads only its own APP_ENV keyring (UDCP_VAULT_KEYS_<ENV> = "kid:base64key[,kid:base64key...]",
  first = current). A development server therefore cannot open production secrets, and vice versa.
"""
import base64
import json
import os
from dataclasses import dataclass
from functools import cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import APP_ENV

NONCE = 12


class VaultError(Exception):
    """Decryption or keyring failure. Never carries key material or plaintext."""


@dataclass(frozen=True)
class Sealed:
    kek_id: str
    wrapped_dek: bytes  # nonce || AESGCM(kek).encrypt(dek)
    ciphertext: bytes   # nonce || AESGCM(dek).encrypt(secret)


@cache
def keyring(env: str = APP_ENV) -> tuple[tuple[str, bytes], ...]:
    if env == "production":
        # shortcut: production must use KMS/OpenBao Transit, not an env keyring; add that adapter before launch.
        raise VaultError("production KEK must come from KMS/OpenBao, not an environment variable")
    raw = os.environ.get(f"UDCP_VAULT_KEYS_{env.upper()}", "")
    keys = []
    for item in filter(None, (p.strip() for p in raw.split(","))):
        kid, _, b64 = item.partition(":")
        key = base64.b64decode(b64, validate=True)
        if not kid or len(key) != 32:
            raise VaultError(f"keyring entry {kid or '?'} is not a 256-bit key")
        keys.append((kid, key))
    if not keys:
        raise VaultError(f"UDCP_VAULT_KEYS_{env.upper()} is not set")
    return tuple(keys)


def _kek(kid: str, env: str) -> bytes:
    for k, key in keyring(env):
        if k == kid:
            return key
    raise VaultError("KEK not in this environment's keyring")


def aad(tenant_id, connection_id, version: int, env: str = APP_ENV) -> bytes:
    return f"{tenant_id}:{connection_id}:{env}:{version}".encode()


def _seal(key: bytes, data: bytes, ad: bytes) -> bytes:
    n = os.urandom(NONCE)
    return n + AESGCM(key).encrypt(n, data, ad)


def _open(key: bytes, blob: bytes, ad: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(blob[:NONCE], blob[NONCE:], ad)
    except Exception:
        raise VaultError("decryption failed (wrong key, tenant, connection, environment or version)") from None


def seal(secret: dict, ad: bytes, env: str = APP_ENV) -> Sealed:
    kid, kek = keyring(env)[0]
    dek = AESGCM.generate_key(bit_length=256)
    return Sealed(kid, _seal(kek, dek, ad), _seal(dek, json.dumps(secret).encode(), ad))


def unseal(s: Sealed, ad: bytes, env: str = APP_ENV) -> dict:
    dek = _open(_kek(s.kek_id, env), s.wrapped_dek, ad)
    return json.loads(_open(dek, s.ciphertext, ad))


def rewrap(s: Sealed, ad: bytes, env: str = APP_ENV) -> Sealed:
    """KEK rotation: re-seal only the DEK under the current KEK; the secret ciphertext is untouched."""
    dek = _open(_kek(s.kek_id, env), s.wrapped_dek, ad)
    kid, kek = keyring(env)[0]
    return Sealed(kid, _seal(kek, dek, ad), s.ciphertext)


def hint(secret: dict) -> str | None:
    """Masked display. Last 4 characters only for values of 32+ characters (review L1), else dots."""
    values = [v for k, v in secret.items() if k != "username" and isinstance(v, str)]
    if not values:
        return None
    v = values[0]
    return "••••" + v[-4:] if len(v) >= 32 else "••••••••"
