import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = PROJECT_ROOT / "sql" / "migrations"


def test_required_migrations_exist_in_order():
    names = [path.name for path in sorted(MIGRATIONS.glob("*.sql"))]

    assert names[:5] == [
        "001_historical_knowledge_db.sql",
        "002_fix_etl_data_quality.sql",
        "003_stage4_evidence_and_content_drafts.sql",
        "004_aliases_and_review.sql",
        "005_web_admin_security.sql",
    ]


def test_migration_005_defines_backend_auth_contract():
    sql = (MIGRATIONS / "005_web_admin_security.sql").read_text().lower()

    for table in ("app.admin_users", "app.admin_refresh_tokens", "app.admin_audit_logs"):
        assert re.search(rf"create table if not exists {re.escape(table)}", sql)

    assert "alter table app.events" in sql
    assert "admin_archived_at" in sql
    assert "alter table app.figures" in sql
    assert "admin_overrides" in sql
    assert "admin_override_status" in sql
    assert "alter table app.places" in sql


def test_migration_005_is_idempotent_for_objects_it_adds():
    sql = (MIGRATIONS / "005_web_admin_security.sql").read_text().lower()

    assert sql.count("add column if not exists") >= 5
    assert sql.count("create table if not exists") == 3
    assert sql.count("create index if not exists") >= 3


def test_migration_009_adds_auditable_content_workflow_history():
    sql = (MIGRATIONS / "009_content_workflow_history.sql").read_text().lower()

    assert "add column if not exists submitted_by" in sql
    assert "create table if not exists app.content_draft_workflow_history" in sql
    for state in ("draft", "submitted", "in review", "approved", "rejected", "published", "archived"):
        assert state in sql
    assert "on delete cascade" in sql
    assert "create index if not exists" in sql
    for command in ("drop table", "truncate", "drop database", "delete from"):
        assert command not in sql


def test_migration_010_adds_optional_unique_admin_email():
    sql = (MIGRATIONS / "010_admin_user_email.sql").read_text().lower()

    assert "add column if not exists email varchar(254)" in sql
    assert "create unique index if not exists" in sql
    assert "lower(email)" in sql
    assert "where email is not null" in sql
    for command in ("drop table", "truncate", "drop database", "delete from"):
        assert command not in sql


def test_migration_005_has_no_destructive_database_commands():
    sql = (MIGRATIONS / "005_web_admin_security.sql").read_text().lower()

    for command in ("drop table", "truncate", "drop database", "delete from"):
        assert command not in sql


def test_backend_auth_references_match_migration_005_contract():
    backend = "\n".join(
        path.read_text()
        for path in (
            PROJECT_ROOT / "backend" / "app" / "api" / "admin.py",
            PROJECT_ROOT / "backend" / "app" / "security.py",
            PROJECT_ROOT / "backend" / "app" / "cli.py",
        )
    )

    for table in ("app.admin_users", "app.admin_refresh_tokens", "app.admin_audit_logs"):
        assert table in backend


def test_frontend_nginx_has_baseline_security_headers_and_csp():
    nginx = (PROJECT_ROOT / "frontend" / "nginx.conf").read_text()

    assert "Content-Security-Policy" in nginx
    assert "frame-ancestors 'none'" in nginx
    assert "X-Content-Type-Options nosniff" in nginx
    assert "Referrer-Policy" in nginx
