"""Encryption of personal and account data (NFR-03, roadmap item S3-02).

NFR-03:
----------------------
- Passwords: scrypt (memory-hard, salted, from Python's standard library),
  replacing unsalted SHA-256. Old SHA-256 hashes still sign in and are
  upgraded to scrypt the first time the right password is entered.
- Google OAuth access/refresh tokens and PKCE verifiers: encrypted with Fernet
  (AES-128-CBC + HMAC-SHA256, from `cryptography`, already installed through
  google-auth). Reversible, because the app must send the real token to
  Google. The key is HEALTHIFY_ENCRYPTION_KEY in the environment (.env
  locally, Render's environment variables in production), never in the DB.
  Plaintext tokens saved before this are encrypted when the app starts.
- App <-> database: TLS required (sslmode=require) for any non-local host.
  Supabase accepts unencrypted connections unless the client insists.
- Browser <-> app: HTTPS. Render issues the certificate and redirects HTTP.
- Everything else at rest (profiles, goals, alerts, reports, telemetry):
  Supabase's AES-256 disk encryption. Not encrypted column by column, because
  the app does SQL math, sorting and filtering on those columns.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

log = logging.getLogger(__name__)


# --- Passwords ------------------------------------------------------------------

# OWASP's low-memory scrypt setting: 16 MiB and ~140 ms per hash on a 2-core
# machine. The 128 MiB setting would risk running a small Render instance out
# of memory when several people sign in at once.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 5
_SCRYPT_MAXMEM = 64 * 1024 * 1024
_LEGACY_SHA256 = re.compile(r"[0-9a-f]{64}")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=_SCRYPT_MAXMEM, dklen=32
    )


def hash_password(password: str) -> str:
    """A salted scrypt hash: "scrypt$N$r$p$<salt>$<hash>" (base64)."""
    salt = os.urandom(16)
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")  # noqa: E731
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str | None) -> tuple[bool, bool]:
    """Return (matches, needs_rehash).

    needs_rehash is True only when the password matched and the stored hash
    is weaker than what hash_password makes now (old SHA-256, or older scrypt
    settings), so the caller can replace it.
    """
    stored = stored or ""
    if _LEGACY_SHA256.fullmatch(stored):
        legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
        matches = hmac.compare_digest(legacy, stored)
        return matches, matches
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False, False
        n, r, p = int(n), int(r), int(p)
        actual = _scrypt(password, base64.b64decode(salt), n, r, p)
        matches = hmac.compare_digest(actual, base64.b64decode(digest))
    except (ValueError, TypeError):  # not a hash we made, or corrupted
        return False, False
    return matches, matches and (n, r, p) != (SCRYPT_N, SCRYPT_R, SCRYPT_P)


# --- Secrets (OAuth tokens) -----------------------------------------------------

PREFIX = "enc:v1:"
KEY_ENV = "HEALTHIFY_ENCRYPTION_KEY"


class SecretUnreadable(Exception):
    """A stored secret can't be decrypted (missing or wrong key).

    The message never includes the secret or its ciphertext.
    """


def _keys() -> list[Fernet]:
    """The configured keys, newest first. Empty if HEALTHIFY_ENCRYPTION_KEY
    isn't set. Raises ValueError if it's set but malformed."""
    raw = [key.strip() for key in os.getenv(KEY_ENV, "").split(",") if key.strip()]
    try:
        return [Fernet(key) for key in raw]
    except (ValueError, TypeError):
        raise ValueError(f"{KEY_ENV} isn't a valid Fernet key (or comma-separated list of them).") from None


def encryption_enabled() -> bool:
    return bool(_keys())


def is_encrypted(stored: str | None) -> bool:
    return bool(stored) and stored.startswith(PREFIX)


def encrypt_secret(plaintext: str | None) -> str:
    """Encrypt for storage. Blank stays blank; without a key, returns the value as is."""
    keys = _keys()
    if not plaintext or not keys:
        return plaintext or ""
    return PREFIX + keys[0].encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(stored: str | None) -> str:
    """Decrypt a stored value. Values saved before encryption (no prefix) are
    returned as they are."""
    if not is_encrypted(stored):
        return stored or ""
    keys = _keys()
    try:
        if not keys:
            raise InvalidToken
        return MultiFernet(keys).decrypt(stored[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        raise SecretUnreadable(f"A stored token can't be decrypted with the configured {KEY_ENV}.") from None


def _reencrypt(stored: str | None) -> str:
    """Encrypt plaintext, or move a value under an older key to the newest key."""
    if not stored:
        return stored or ""
    if not is_encrypted(stored):
        return encrypt_secret(stored)
    keys = _keys()
    token = stored[len(PREFIX):].encode("ascii")
    try:
        keys[0].decrypt(token)
        return stored  # already under the newest key
    except InvalidToken:
        pass
    try:
        return PREFIX + MultiFernet(keys).rotate(token).decode("ascii")
    except InvalidToken:
        raise SecretUnreadable("A stored token can't be decrypted with any configured key.") from None


def encrypt_stored_tokens() -> int:
    """Encrypt plaintext tokens/verifiers and rotate old-key ones. Returns rows changed.

    Safe to run any number of times. Rows no key can read are left alone;
    those users are asked to reconnect Google when the app next reads them.
    """
    if not encryption_enabled():
        return 0
    from backend.db import connect

    changed = 0
    with connect("encrypt stored Google tokens") as conn:
        for row in conn.execute(
            "SELECT user_id, access_token, refresh_token FROM google_connections FOR UPDATE"
        ).fetchall():
            try:
                access, refresh = _reencrypt(row["access_token"]), _reencrypt(row["refresh_token"])
            except SecretUnreadable:
                log.warning("Google tokens for %s can't be decrypted; leaving them.", row["user_id"])
                continue
            if (access, refresh) != (row["access_token"], row["refresh_token"]):
                conn.execute(
                    "UPDATE google_connections SET access_token = %s, refresh_token = %s WHERE user_id = %s",
                    (access, refresh, row["user_id"]),
                )
                changed += 1
        for row in conn.execute("SELECT state, code_verifier FROM oauth_pending FOR UPDATE").fetchall():
            try:
                verifier = _reencrypt(row["code_verifier"])
            except SecretUnreadable:
                continue  # pending requests expire within 10 minutes anyway
            if verifier != row["code_verifier"]:
                conn.execute(
                    "UPDATE oauth_pending SET code_verifier = %s WHERE state = %s",
                    (verifier, row["state"]),
                )
                changed += 1
    return changed


# --- TLS to the database --------------------------------------------------------

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", ""}


def tls_kwargs(url: str) -> dict[str, str]:
    """{"sslmode": "require"} unless the URL sets sslmode itself or the
    database is local (CI's Postgres service and local Docker have no TLS)."""
    from psycopg.conninfo import conninfo_to_dict

    try:
        params = conninfo_to_dict(url)
    except Exception:  # let psycopg report a malformed URL itself
        return {}
    hosts = {host.strip() for host in str(params.get("host", "")).split(",")}
    if "sslmode" in params or hosts <= _LOCAL_HOSTS:
        return {}
    return {"sslmode": "require"}


# --- Startup -------------------------------------------------------------------

def startup() -> None:
    """Check the key and encrypt any plaintext tokens. Called once when the app starts.

    auth_controller, token_store and db call the helpers above directly, so
    this only validates configuration and migrates old rows.
    """
    _keys()  # a malformed key should fail loudly here, not at first sign-in
    if not encryption_enabled():
        log.warning(
            "%s isn't set: Google tokens are NOT encrypted at rest. Generate a key with "
            "Fernet.generate_key() and add it to .env and Render.",
            KEY_ENV,
        )
        return
    from backend.db import DatabaseError, MissingDatabaseURL

    try:
        changed = encrypt_stored_tokens()
        if changed:
            log.info("Encrypted Google tokens in %d row(s).", changed)
    except (DatabaseError, MissingDatabaseURL):
        # Never block startup over this; plaintext rows stay readable and
        # are encrypted on the next start that reaches the database.
        log.warning("Couldn't encrypt stored tokens at startup; will retry next start.")
