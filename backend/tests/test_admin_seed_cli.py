from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import cli


class FakeConnection:
    def __init__(self, *, existing=None, table_exists=True, database="test_db"):
        self.database = database
        self.table_exists = table_exists
        self.existing = existing
        self.inserted = None
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=()):
        self.queries.append((query, params))
        if "select current_database()" in query:
            return Mock(fetchone=lambda: {"database_name": self.database})
        if "to_regclass('app.admin_users')" in query:
            return Mock(fetchone=lambda: {"exists": self.table_exists})
        if "information_schema.columns" in query:
            return Mock(fetchone=lambda: {"has_email": True})
        if "pg_advisory_xact_lock" in query:
            return Mock(fetchone=lambda: None)
        if "returning id,username" in query and "update app.admin_users" in query:
            return Mock(fetchone=lambda: {"id": 7, "username": "admin"})
        if "where lower(username)=lower(%s)" in query:
            return Mock(fetchone=lambda: self.existing)
        if "insert into app.admin_users" in query:
            if self.inserted is not None:
                return Mock(fetchone=lambda: None)
            self.inserted = {
                "id": 7,
                "username": params[0],
                "display_name": params[1],
                "email": params[2],
                "password_hash": params[3],
            }
            return Mock(fetchone=lambda: {"id": 7})
        if "select count(*)" in query:
            return Mock(fetchone=lambda: {"total": 0})
        if "insert into app.admin_audit_logs" in query or "update app.admin_refresh_tokens" in query:
            return Mock()
        raise AssertionError(f"Unexpected query: {query}")

    def transaction(self):
        return nullcontext()


def test_seed_requires_environment_password_without_connecting(monkeypatch):
    connect = Mock()
    monkeypatch.setattr(cli.psycopg, "connect", connect)
    monkeypatch.delenv("ADMIN_BOOTSTRAP_PASSWORD", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)

    with pytest.raises(SystemExit, match="ADMIN_BOOTSTRAP_PASSWORD"):
        cli.seed_admin("test_db")

    connect.assert_not_called()


def test_seed_creates_admin_with_hash_and_is_idempotent(monkeypatch, capsys):
    connection = FakeConnection()
    hash_password = Mock(return_value="$argon2id$mock-hash")
    monkeypatch.setattr(cli, "settings", SimpleNamespace(database_url="postgresql://test"))
    monkeypatch.setattr(cli.psycopg, "connect", lambda *_args, **_kwargs: connection)
    monkeypatch.setattr(cli, "hash_password", hash_password)
    monkeypatch.setenv("ADMIN_PASSWORD", "long-development-password")

    cli.seed_admin("test_db")
    hash_password.assert_called_once_with("long-development-password")
    assert connection.inserted == {
        "id": 7,
        "username": "admin",
        "display_name": "Sử Việt Administrator",
        "email": "admin@suviet.local",
        "password_hash": "$argon2id$mock-hash",
    }
    insert_query = next(query for query, _params in connection.queries if "insert into" in query)
    insert_params = next(params for query, params in connection.queries if "insert into" in query)
    assert "'admin',true" in insert_query
    assert "on conflict (username) do nothing" in insert_query
    assert "long-development-password" not in repr(insert_params)
    _, audit_params = next(
        (query, params)
        for query, params in connection.queries
        if "insert into app.admin_audit_logs" in query
    )
    assert "seed_create" in audit_params
    assert "long-development-password" not in repr(audit_params)
    assert "id=7" in capsys.readouterr().out

    connection.existing = {"id": 7}
    hash_password = Mock(side_effect=AssertionError("existing admin password must not be changed"))
    monkeypatch.setattr(cli, "hash_password", hash_password)
    cli.seed_admin("test_db")
    hash_password.assert_not_called()
    assert sum("insert into app.admin_users" in query for query, _ in connection.queries) == 1
    assert "không thay đổi password" in capsys.readouterr().out
    assert sum("insert into app.admin_audit_logs" in query for query, _ in connection.queries) == 1


def test_seed_requires_migration_table_and_confirmed_database(monkeypatch):
    connection = FakeConnection(table_exists=False)
    monkeypatch.setattr(cli, "settings", SimpleNamespace(database_url="postgresql://test"))
    monkeypatch.setattr(cli.psycopg, "connect", lambda *_args, **_kwargs: connection)
    monkeypatch.setenv("ADMIN_PASSWORD", "long-development-password")

    with pytest.raises(SystemExit, match="migration 005"):
        cli.seed_admin("test_db")

    assert not any("insert into app.admin_users" in query for query, _ in connection.queries)

    with pytest.raises(SystemExit, match="không khớp"):
        cli.seed_admin("other_db")


def test_set_admin_password_revokes_refresh_tokens_and_audits_without_secrets(monkeypatch):
    connection = FakeConnection()
    monkeypatch.setattr(cli, "settings", SimpleNamespace(database_url="postgresql://test"))
    monkeypatch.setattr(cli.psycopg, "connect", lambda *_args, **_kwargs: connection)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: "replacement-development-password")

    cli.set_admin_password("admin", "test_db")

    assert any("update app.admin_refresh_tokens" in query for query, _ in connection.queries)
    audit_params = next(
        params for query, params in connection.queries if "insert into app.admin_audit_logs" in query
    )
    assert audit_params[0] == "password_reset"
    assert "replacement-development-password" not in repr(connection.queries)
