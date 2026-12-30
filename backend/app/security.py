"""Password hashing, JWT access tokens, rotating opaque refresh tokens and RBAC."""

from datetime import UTC, datetime, timedelta
import hashlib
import secrets
from typing import Any

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings
from app.db import get_db

password_hasher = PasswordHash((Argon2Hasher(),))
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Mật khẩu quản trị phải có ít nhất 12 ký tự.")
    if len(password) > 1024:
        raise ValueError("Mật khẩu quản trị không được dài quá 1024 ký tự.")
    return password_hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return password_hasher.verify(password, encoded)
    except (PwdlibError, ValueError, TypeError):
        return False


def _require_signing_key() -> str:
    secret = settings.jwt_secret_key
    if not secret.strip() or len(secret.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=503,
            detail="Cấu hình JWT_SECRET_KEY không hợp lệ: cần ít nhất 32 bytes entropy.",
        )
    return secret


def validate_signing_key(secret: str) -> str:
    if not secret.strip() or len(secret.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET_KEY phải có ít nhất 32 bytes.")
    return secret


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_access_token(user: dict[str, Any]) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user["id"]),
        "role": user["role"],
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, _require_signing_key(), algorithm="HS256")


def issue_refresh_token() -> tuple[str, datetime]:
    token = secrets.token_urlsafe(48)
    expiry = datetime.now(UTC) + timedelta(days=settings.refresh_token_days)
    return token, expiry


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            _require_signing_key(),
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "type", "role"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token không hợp lệ hoặc đã hết hạn.") from None
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Token không có quyền truy cập.")
    if payload.get("role") not in ("super_admin", "admin", "editor", "viewer"):
        raise HTTPException(status_code=401, detail="Token không có vai trò hợp lệ.")
    return payload


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    connection=Depends(get_db),
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Cần đăng nhập quản trị.")
    payload = decode_access_token(credentials.credentials)
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Token không hợp lệ.") from None
    user = connection.execute(
        "select id, username, display_name, role, is_active "
        "from app.admin_users where id = %s",
        (user_id,),
    ).fetchone()
    if user is None or not user["is_active"]:
        raise HTTPException(status_code=401, detail="Tài khoản không hoạt động.")
    return user


def require_roles(*roles: str):
    def dependency(user: dict[str, Any] = Depends(get_current_admin)) -> dict[str, Any]:
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Bạn không có quyền thực hiện thao tác này.")
        return user

    return dependency


READ_ROLES = ("super_admin", "admin", "editor")
WRITE_ROLES = ("super_admin", "admin", "editor")
ADMIN_ROLES = ("super_admin", "admin")
SUPER_ADMIN_ROLE = ("super_admin",)
