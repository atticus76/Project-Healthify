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
import functools
import hashlib
import hmac
import logging
import os
import re
import threading
from typing import Any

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


# --- Wiring it into the existing modules -------------------------------------------

_install_lock = threading.Lock()
_installed = False


def install() -> None:
    """Turn on NFR-03 protections for this process. Safe to call more than once."""
    global _installed
    with _install_lock:
        if _installed:
            return
        _keys()  # a malformed key should fail loudly here, not at first sign-in
        _install_tls()
        _install_passwords()
        _install_token_encryption()
        _installed = True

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


def _install_tls() -> None:
    from backend import db

    original = db.ConnectionPool

    class TLSConnectionPool(original):  # type: ignore[misc, valid-type]
        def __init__(self, conninfo: str = "", *args: Any, **options: Any) -> None:
            options["kwargs"] = {**tls_kwargs(conninfo), **(options.get("kwargs") or {})}
            super().__init__(conninfo, *args, **options)

    db.ConnectionPool = TLSConnectionPool


def _install_passwords() -> None:
    from backend import account_controller, auth_controller as auth

    def check_login(conn, identifier: str, password: str) -> str | None:
        # Same lookup as auth_controller._check_login, with a real password check.
        if "@" in identifier:
            query, key = "SELECT username, password_hash FROM users WHERE email = %s", auth._email_key(identifier)
        else:
            query, key = "SELECT username, password_hash FROM users WHERE username = %s", auth._username_key(identifier)
        row = conn.execute(query, (key,)).fetchone()
        if row is None:
            return None
        matches, needs_rehash = verify_password(password, row["password_hash"])
        if not matches:
            return None
        if needs_rehash:  # upgrade old SHA-256 hashes, in the same transaction
            conn.execute(
                "UPDATE users SET password_hash = %s WHERE username = %s AND password_hash = %s",
                (hash_password(password), row["username"], row["password_hash"]),
            )
        return row["username"]

    def change_password(username: str, current_password: str, new_password: str) -> tuple[bool, str]:
        validation_error = auth._valid_password(new_password)
        if validation_error:
            return False, validation_error
        with auth.connect("change password") as conn:
            row = conn.execute(
                "SELECT password_hash FROM users WHERE username = %s", (auth._username_key(username),)
            ).fetchone()
            if row is None or not verify_password(current_password, row["password_hash"])[0]:
                return False, "The current password is incorrect."
            conn.execute(
                "UPDATE users SET password_hash = %s WHERE username = %s",
                (hash_password(new_password), auth._username_key(username)),
            )
        return True, "Password changed successfully."

    auth._hash_password = hash_password  # used when registering
    auth._check_login = check_login  # used by sign_in and authenticate
    auth.change_password = change_password
    account_controller.hash_password = hash_password  # the old /account page


def _install_token_encryption() -> None:
    from backend import google_oauth, token_store

    save_pending, pop_pending = token_store.save_pending, token_store.pop_pending
    save_connection, get_connection = token_store.save_connection, token_store.get_connection
    update_access_token, revoke_token = token_store.update_access_token, google_oauth.revoke_token

    @functools.wraps(save_pending)
    def save_pending_encrypted(state: str, code_verifier: str, user_id: str) -> None:
        save_pending(state, encrypt_secret(code_verifier), user_id)

    @functools.wraps(pop_pending)
    def pop_pending_decrypted(state: str) -> dict[str, Any] | None:
        row = pop_pending(state)
        if row is None:
            return None
        try:
            return {**row, "code_verifier": decrypt_secret(row["code_verifier"])}
        except SecretUnreadable:
            log.warning("Pending Google connection for %s can't be decrypted; ignoring it.", row["user_id"])
            return None

    @functools.wraps(save_connection)
    def save_connection_encrypted(user_id: str, tokens: dict[str, Any]) -> None:
        save_connection(user_id, {
            **tokens,
            "access_token": encrypt_secret(tokens["access_token"]),
            "refresh_token": encrypt_secret(tokens["refresh_token"]),
        })

    @functools.wraps(get_connection)
    def get_connection_decrypted(user_id: str) -> dict[str, Any] | None:
        row = get_connection(user_id)
        if row is None:
            return None
        try:
            return {
                **row,
                "access_token": decrypt_secret(row["access_token"]),
                "refresh_token": decrypt_secret(row["refresh_token"]),
            }
        except SecretUnreadable:
            log.warning("Google tokens for %s can't be decrypted; asking them to reconnect.", user_id)
            token_store.mark_reconnect_required(user_id)
            return {**row, "access_token": "", "refresh_token": "", "status": token_store.STATUS_RECONNECT}

    @functools.wraps(update_access_token)
    def update_access_token_encrypted(user_id: str, access_token: str, expires_at: int) -> None:
        update_access_token(user_id, encrypt_secret(access_token), expires_at)

    @functools.wraps(revoke_token)
    def revoke_nonblank_token(token: str) -> None:
        if token:  # blank when the stored token couldn't be decrypted
            revoke_token(token)

    token_store.save_pending = save_pending_encrypted
    token_store.pop_pending = pop_pending_decrypted
    token_store.save_connection = save_connection_encrypted
    token_store.get_connection = get_connection_decrypted
    token_store.update_access_token = update_access_token_encrypted
    google_oauth.revoke_token = revoke_nonblank_token
