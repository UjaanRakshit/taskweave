"""Password hashing, API-key generation, and token hashing.

Passwords use argon2id. API-key secrets and session tokens are random and stored
only as sha256 hashes; the raw secret is shown to the user once and never kept.
"""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

_hasher = PasswordHasher()

API_KEY_PREFIX_LEN = 8


def hash_password(password: str) -> str:
    """Return an argon2id hash of the password."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Return True if the password matches the hash."""
    try:
        return _hasher.verify(password_hash, password)
    except Argon2Error:
        return False


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_secret, prefix, key_hash) for a new API key.

    raw_secret is returned to the caller once; only prefix and key_hash are
    persisted. prefix is used to look the key up cheaply before hashing.
    """
    raw = "tw_" + secrets.token_urlsafe(32)
    prefix = raw[:API_KEY_PREFIX_LEN]
    return raw, prefix, sha256_hex(raw)
