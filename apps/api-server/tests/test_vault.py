"""Secrets Vault envelope encryption (docs/security §3). Pure crypto; no mocks of the cipher."""
import base64
import os
import uuid

import pytest

from udcp import vault

T, C = uuid.uuid4(), uuid.uuid4()


@pytest.fixture(autouse=True)
def fresh_keyring():
    vault.keyring.cache_clear()
    yield
    vault.keyring.cache_clear()


def test_round_trip_and_nothing_plain_in_the_sealed_parts():
    s = vault.seal({"value": "sk-ant-canary-123"}, vault.aad(T, C, 1))
    assert vault.unseal(s, vault.aad(T, C, 1)) == {"value": "sk-ant-canary-123"}
    assert b"canary" not in s.ciphertext and b"canary" not in s.wrapped_dek
    kek = vault.keyring()[0][1]
    assert kek not in s.wrapped_dek and kek not in s.ciphertext


@pytest.mark.parametrize("other", [
    lambda: vault.aad(uuid.uuid4(), C, 1),          # copied to another tenant
    lambda: vault.aad(T, uuid.uuid4(), 1),          # moved to another connection
    lambda: vault.aad(T, C, 2),                     # replayed as another version
    lambda: vault.aad(T, C, 1, env="staging"),      # carried to another environment
])
def test_sealed_secret_is_bound_to_its_context(other):
    s = vault.seal({"value": "x"}, vault.aad(T, C, 1))
    with pytest.raises(vault.VaultError):
        vault.unseal(s, other())


def test_other_environment_cannot_open_development_secrets(monkeypatch):
    monkeypatch.setenv("UDCP_VAULT_KEYS_STAGING", "stg-k1:" + base64.b64encode(os.urandom(32)).decode())
    s = vault.seal({"value": "x"}, vault.aad(T, C, 1))
    with pytest.raises(vault.VaultError):
        vault.unseal(s, vault.aad(T, C, 1), env="staging")


def test_production_refuses_an_environment_keyring(monkeypatch):
    monkeypatch.setenv("UDCP_VAULT_KEYS_PRODUCTION", "prod-k1:" + base64.b64encode(os.urandom(32)).decode())
    with pytest.raises(vault.VaultError):
        vault.keyring("production")


def test_bad_keyring_entries_rejected(monkeypatch):
    monkeypatch.setenv("UDCP_VAULT_KEYS_STAGING", "short:" + base64.b64encode(b"x" * 16).decode())
    with pytest.raises(vault.VaultError):
        vault.keyring("staging")


def test_kek_rotation_rewraps_only_the_dek(monkeypatch):
    s = vault.seal({"value": "x"}, vault.aad(T, C, 1))
    old = os.environ["UDCP_VAULT_KEYS_DEVELOPMENT"]
    monkeypatch.setenv("UDCP_VAULT_KEYS_DEVELOPMENT", "new-k2:" + base64.b64encode(os.urandom(32)).decode() + "," + old)
    vault.keyring.cache_clear()
    r = vault.rewrap(s, vault.aad(T, C, 1))
    assert r.kek_id == "new-k2" and r.ciphertext == s.ciphertext and r.wrapped_dek != s.wrapped_dek
    assert vault.unseal(r, vault.aad(T, C, 1)) == {"value": "x"}


def test_hint_masks_short_values_fully():
    assert vault.hint({"value": "short-key"}) == "••••••••"
    assert vault.hint({"value": "k" * 28 + "WXYZ"}) == "••••WXYZ"
    assert vault.hint({"username": "me", "password": "pw"}) == "••••••••"
