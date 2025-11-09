"""Password hashing and API-key helper unit tests (no DB)."""

from __future__ import annotations

from common.security import (
    generate_api_key,
    hash_password,
    sha256_hex,
    verify_password,
)


def test_password_hash_is_argon2id_and_verifies() -> None:
    h = hash_password("supersecret123")
    assert h.startswith("$argon2id$")
    assert "supersecret123" not in h
    assert verify_password(h, "supersecret123") is True
    assert verify_password(h, "wrong") is False


def test_password_hashes_are_salted() -> None:
    assert hash_password("same") != hash_password("same")


def test_generate_api_key_shape() -> None:
    raw, prefix, key_hash = generate_api_key()
    assert raw.startswith("tw_")
    assert prefix == raw[:8]
    assert key_hash == sha256_hex(raw)
    assert key_hash != raw
