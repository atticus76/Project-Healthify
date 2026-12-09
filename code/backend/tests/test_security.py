"""NFR-03 helpers in backend.security (no database needed)."""

import hashlib

import pytest
from cryptography.fernet import Fernet

from backend import security


def test_scrypt_hash_round_trips_and_is_salted():
    first, second = security.hash_password("Abc123!x"), security.hash_password("Abc123!x")
    assert first.startswith("scrypt$") and first != second
    assert security.verify_password("Abc123!x", first) == (True, False)
    assert security.verify_password("wrong", first) == (False, False)


def test_legacy_sha256_hash_still_signs_in_and_asks_for_rehash():
    legacy = hashlib.sha256(b"Abc123!x").hexdigest()
    assert security.verify_password("Abc123!x", legacy) == (True, True)
    assert security.verify_password("wrong", legacy) == (False, False)


def test_garbage_hash_never_matches():
    assert security.verify_password("x", "not-a-hash") == (False, False)
    assert security.verify_password("x", None) == (False, False)


def test_without_key_secrets_are_stored_as_is(monkeypatch):
    monkeypatch.delenv(security.KEY_ENV, raising=False)
    assert security.encrypt_secret("tok") == "tok"
    assert security.decrypt_secret("tok") == "tok"


def test_with_key_secrets_round_trip_and_plaintext_still_reads(monkeypatch):
    monkeypatch.setenv(security.KEY_ENV, Fernet.generate_key().decode())
    stored = security.encrypt_secret("tok")
    assert stored.startswith(security.PREFIX) and "tok" not in stored
    assert security.decrypt_secret(stored) == "tok"
    assert security.decrypt_secret("old-plaintext") == "old-plaintext"
    assert security.encrypt_secret("") == ""


def test_wrong_key_raises_secret_unreadable(monkeypatch):
    monkeypatch.setenv(security.KEY_ENV, Fernet.generate_key().decode())
    stored = security.encrypt_secret("tok")
    monkeypatch.setenv(security.KEY_ENV, Fernet.generate_key().decode())
    with pytest.raises(security.SecretUnreadable):
        security.decrypt_secret(stored)


def test_old_key_still_decrypts_after_rotation(monkeypatch):
    old = Fernet.generate_key().decode()
    monkeypatch.setenv(security.KEY_ENV, old)
    stored = security.encrypt_secret("tok")
    monkeypatch.setenv(security.KEY_ENV, f"{Fernet.generate_key().decode()},{old}")
    assert security.decrypt_secret(stored) == "tok"


def test_malformed_key_fails_loudly(monkeypatch):
    monkeypatch.setenv(security.KEY_ENV, "not-a-key")
    with pytest.raises(ValueError):
        security.encrypt_secret("tok")


@pytest.mark.parametrize(
    "url, expected",
    [
        ("postgresql://u:p@db.abc.supabase.co:5432/postgres", {"sslmode": "require"}),
        ("postgresql://u:p@localhost:5432/db", {}),
        ("postgresql://u:p@db.abc.supabase.co/postgres?sslmode=verify-full", {}),
    ],
)
def test_tls_required_for_remote_databases(url, expected):
    assert security.tls_kwargs(url) == expected
