from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from app.api import admin
from app.core.config import settings
from app.schemas import LoginRequest, UserUpdate
from app.security import get_current_admin, issue_access_token, require_roles


SUPER_ADMIN = {
    "id": 1,
    "username": "root",
    "display_name": "Root",
    "role": "super_admin",
    "is_active": True,
}


def _request() -> Request:
    return Request({"type": "http", "headers": [], "client": ("127.0.0.1", 54321)})


class ScriptedConnection:
    def __init__(self, *, before=None, remaining_super_admins=1):
        self.before = before or {
            "id": 2,
            "username": "editor",
            "display_name": "Editor",
            "role": "editor",
            "is_active": True,
        }
        self.remaining_super_admins = remaining_super_admins
        self.queries: list[tuple[str, tuple]] = []
        self.updated = False
        self.refresh_tokens_revoked = False
        self.audit_params = None

    def transaction(self):
        return nullcontext()

    def execute(self, query, params=()):
        params = tuple(params)
        self.queries.append((query, params))
        if "pg_advisory_xact_lock" in query:
            return Mock()
        if "select role,is_active from app.admin_users" in query:
            return Mock(fetchone=lambda: {"role": "super_admin", "is_active": True})
        if "select id,username,display_name,email,role,is_active from app.admin_users" in query:
            return Mock(fetchone=lambda: self.before)
        if "select count(*) as total from app.admin_users" in query:
            return Mock(fetchone=lambda: {"total": self.remaining_super_admins})
        if "update app.admin_users set" in query:
            self.updated = True
            updated = dict(self.before)
            set_clause = query.split(" set ", 1)[1].split(", updated_at", 1)[0]
            columns = [assignment.split("=", 1)[0] for assignment in set_clause.split(",")]
            for column, value in zip(columns, params[:-1], strict=True):
                updated[column] = value
            return Mock(fetchone=lambda: updated)
        if "update app.admin_refresh_tokens" in query:
            self.refresh_tokens_revoked = True
            return Mock()
        if "insert into app.admin_audit_logs" in query:
            self.audit_params = params
            return Mock()
        raise AssertionError(f"Unexpected query: {query}")


def test_admin_user_change_preserves_last_super_admin():
    connection = ScriptedConnection(
        before={
            "id": 2,
            "username": "root2",
            "display_name": "Root 2",
            "role": "super_admin",
            "is_active": True,
        },
        remaining_super_admins=0,
    )

    with pytest.raises(HTTPException) as error:
        admin.update_admin_user(
            2,
            UserUpdate(is_active=False),
            _request(),
            connection,
            SUPER_ADMIN,
        )

    assert error.value.status_code == 409
    assert not connection.updated
    assert not connection.refresh_tokens_revoked


def test_role_change_revokes_refresh_tokens_and_is_audited():
    connection = ScriptedConnection()

    updated = admin.update_admin_user(
        2,
        UserUpdate(role="viewer"),
        _request(),
        connection,
        SUPER_ADMIN,
    )

    assert updated["role"] == "viewer"
    assert connection.refresh_tokens_revoked
    assert connection.audit_params[1] == "role_change"


def test_display_name_update_does_not_revoke_sessions_and_audit_redacts_secrets():
    connection = ScriptedConnection()
    result = admin._redact_audit_data(
        {
            "password_hash": "private",
            "nested": {
                "refresh_token": "private",
                "tokenHash": "digest",
                "accessToken": "jwt",
                "api_key": "secret",
            },
            "name": "safe",
        }
    )

    assert result == {"nested": {}, "name": "safe"}
    admin.update_admin_user(
        2,
        UserUpdate(display_name="Updated"),
        _request(),
        connection,
        SUPER_ADMIN,
    )

    assert result == {"nested": {}, "name": "safe"}
    assert not connection.refresh_tokens_revoked
    assert connection.audit_params[1] == "update"


def test_only_super_admin_passes_super_admin_dependency():
    dependency = require_roles("super_admin")

    assert dependency(user=SUPER_ADMIN) == SUPER_ADMIN
    with pytest.raises(HTTPException) as error:
        dependency(user={**SUPER_ADMIN, "role": "admin"})
    assert error.value.status_code == 403


def test_login_returns_access_and_refresh_tokens_without_user_secrets(monkeypatch):
    configured = replace(settings, jwt_secret_key="x" * 40)
    monkeypatch.setattr("app.security.settings", configured)
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = {
        **SUPER_ADMIN,
        "password_hash": admin.hash_password("a-strong-admin-password"),
    }

    result = admin.login(
        LoginRequest(username="root", password="a-strong-admin-password"),
        _request(),
        connection,
    )

    assert result["token_type"] == "bearer"
    assert result["user"] == {key: SUPER_ADMIN[key] for key in ("id", "username", "display_name", "role")}
    assert "password_hash" not in result["user"]
    assert result["access_token"]
    assert result["refresh_token"]
    assert "a-strong-admin-password" not in repr(connection.execute.call_args_list)


def test_login_rejects_bad_password_and_malformed_stored_hash():
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = {
        **SUPER_ADMIN,
        "password_hash": "malformed-hash",
    }

    with pytest.raises(HTTPException) as error:
        admin.login(
            LoginRequest(username="root", password="a-strong-admin-password"),
            _request(),
            connection,
        )

    assert error.value.status_code == 401
    assert "không đúng" in error.value.detail
    assert connection.execute.call_count == 1


def test_access_token_role_is_ignored_in_favor_of_live_database_role():
    configured = replace(settings, jwt_secret_key="x" * 40)
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr("app.security.settings", configured)
        token = issue_access_token({"id": 1, "role": "super_admin"})
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {
            "id": 1,
            "username": "root",
            "display_name": "Root",
            "role": "viewer",
            "is_active": True,
        }
        current = get_current_admin(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
            connection,
        )

    assert current["role"] == "viewer"
    with pytest.raises(HTTPException) as error:
        require_roles("super_admin")(user=current)
    assert error.value.status_code == 403
