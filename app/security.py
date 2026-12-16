"""Password hashing and signed bearer-token helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time

_PASSWORD_ITERATIONS = 310_000
_SECRET_KEY = os.getenv("PRICEPILOT_SECRET_KEY", "development-only-change-me").encode("utf-8")
_TOKEN_LIFETIME_SECONDS = 12 * 60 * 60


def hash_password(password: str) -> tuple[str, str]:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PASSWORD_ITERATIONS,
    )
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, expected_hash: str) -> bool:
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        _PASSWORD_ITERATIONS,
    ).hex()
    return hmac.compare_digest(digest, expected_hash)


def create_access_token(user_id: int) -> str:
    expires_at = int(time.time()) + _TOKEN_LIFETIME_SECONDS
    payload = f"{user_id}:{expires_at}".encode("utf-8")
    encoded = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    signature = hmac.new(_SECRET_KEY, encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def verify_access_token(token: str) -> int | None:
    try:
        encoded, supplied_signature = token.split(".", 1)
        expected_signature = hmac.new(
            _SECRET_KEY,
            encoded.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            return None
        padded = encoded + "=" * (-len(encoded) % 4)
        user_id_text, expires_text = base64.urlsafe_b64decode(padded).decode("utf-8").split(":")
        if int(expires_text) <= int(time.time()):
            return None
        return int(user_id_text)
    except (ValueError, TypeError, UnicodeDecodeError):
        return None
