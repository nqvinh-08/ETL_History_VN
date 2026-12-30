from dataclasses import replace
from unittest.mock import patch

import jwt
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.security import (
    decode_access_token,
    hash_password,
    hash_refresh_token,
    issue_access_token,
    verify_password,
)


def test_password_hashing_does_not_store_plaintext():
    encoded = hash_password("a-strong-admin-password")

    assert encoded != "a-strong-admin-password"
    assert encoded.startswith("$argon2id$")
    assert verify_password("a-strong-admin-password", encoded)
    assert not verify_password("wrong-password", encoded)


def test_password_policy_rejects_short_passwords():
    try:
        hash_password("short")
    except ValueError as error:
        assert "12" in str(error)
    else:
        raise AssertionError("Expected the minimum password length to be enforced.")


def test_argon2id_password_verification_handles_malformed_hashes_and_max_length():
    encoded = hash_password("a-strong-admin-password")

    assert encoded.startswith("$argon2id$")
    assert not verify_password("a-strong-admin-password", "not-a-password-hash")
    assert not verify_password("a-strong-admin-password", "$argon2id$broken")
    with pytest.raises(ValueError, match="1024"):
        hash_password("x" * 1025)


def test_access_tokens_are_signed_and_typed():
    configured = replace(settings, jwt_secret_key="x" * 40)
    user = {"id": 4, "role": "editor"}

    with patch("app.security.settings", configured):
        token = issue_access_token(user)
        payload = decode_access_token(token)

    assert payload["sub"] == "4"
    assert payload["role"] == "editor"
    assert payload["type"] == "access"


def test_access_token_rejects_wrong_type_expiration_and_short_signing_key():
    configured = replace(settings, jwt_secret_key="x" * 40)
    with patch("app.security.settings", configured):
        wrong_type = jwt.encode(
            {"sub": "4", "role": "editor", "type": "refresh", "iat": 1, "exp": 4_102_444_800},
            configured.jwt_secret_key,
            algorithm="HS256",
        )
        with pytest.raises(HTTPException) as wrong_type_error:
            decode_access_token(wrong_type)
        assert wrong_type_error.value.status_code == 401

        expired = jwt.encode(
            {"sub": "4", "role": "editor", "type": "access", "iat": 1, "exp": 1},
            configured.jwt_secret_key,
            algorithm="HS256",
        )
        with pytest.raises(HTTPException) as expired_error:
            decode_access_token(expired)
        assert expired_error.value.status_code == 401

    with patch("app.security.settings", replace(settings, jwt_secret_key=" " * 40)):
        with pytest.raises(HTTPException) as short_key_error:
            issue_access_token({"id": 4, "role": "editor"})
    assert short_key_error.value.status_code == 503
    assert "JWT_SECRET_KEY" in short_key_error.value.detail


def test_jwt_signature_is_not_accepted_under_another_secret():
    with patch("app.security.settings", replace(settings, jwt_secret_key="a" * 40)):
        token = issue_access_token({"id": 4, "role": "editor"})
    with patch("app.security.settings", replace(settings, jwt_secret_key="b" * 40)):
        with pytest.raises(HTTPException) as error:
            decode_access_token(token)
    assert error.value.status_code == 401


def test_access_tokens_require_role_claim_and_known_role():
    configured = replace(settings, jwt_secret_key="a" * 40)
    with patch("app.security.settings", configured):
        missing_role = jwt.encode(
            {"sub": "4", "type": "access", "iat": 1, "exp": 4_102_444_800},
            configured.jwt_secret_key,
            algorithm="HS256",
        )
        with pytest.raises(HTTPException) as missing_error:
            decode_access_token(missing_role)
        assert missing_error.value.status_code == 401

        invalid_role = jwt.encode(
            {"sub": "4", "role": "owner", "type": "access", "iat": 1, "exp": 4_102_444_800},
            configured.jwt_secret_key,
            algorithm="HS256",
        )
        with pytest.raises(HTTPException) as role_error:
            decode_access_token(invalid_role)
        assert role_error.value.status_code == 401


def test_refresh_token_storage_uses_only_a_digest():
    digest = hash_refresh_token("opaque-refresh-token")

    assert len(digest) == 64
    assert digest != "opaque-refresh-token"
