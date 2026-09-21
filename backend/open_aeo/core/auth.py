"""Password hashing and credential (API key / invite token) generation — the
primitives core/identity.py's request-time resolution and api/auth_routes.py's
endpoints are built on. See core/models.py's ApiKey/Invite docstrings for why
API keys and invite tokens are SHA-256 hashed while passwords are bcrypt
hashed — different threat models, different tools.
"""

import hashlib
import secrets

import bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        # A malformed/legacy hash (or None coerced to "") — never a match, but
        # also never a 500 over a bad stored value.
        return False


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str]:
    """Returns (raw_key, key_hash). raw_key is shown to the caller exactly
    once and never stored; key_hash is what ApiKey.key_hash persists."""
    raw = "tk_" + secrets.token_urlsafe(32)
    return raw, _hash_token(raw)


def generate_invite_token() -> tuple[str, str]:
    """Returns (raw_token, token_hash) — same shape as generate_api_key, for
    the same reason (Invite.token_hash never stores the raw value either)."""
    raw = secrets.token_urlsafe(32)
    return raw, _hash_token(raw)


def hash_api_key(raw_key: str) -> str:
    """The lookup-side counterpart to generate_api_key — hash a presented
    X-API-Key header value the same way, to compare against stored key_hash."""
    return _hash_token(raw_key)


def hash_invite_token(raw_token: str) -> str:
    return _hash_token(raw_token)
