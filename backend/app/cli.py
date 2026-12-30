"""Safe one-time admin bootstrap; password is entered interactively, never logged."""

import argparse
import getpass
import os
from pathlib import Path
import re

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.core.config import settings
from app.security import hash_password


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _write_cli_audit(
    connection: psycopg.Connection,
    action: str,
    user_id: int,
    username: str,
    after: dict,
) -> None:
    connection.execute(
        "insert into app.admin_audit_logs"
        "(actor_id,action,entity_type,entity_key,after_data) "
        "values (null,%s,'admin_user',%s,%s)",
        (action, str(user_id), Jsonb({"username": username, **after})),
    )


def _check_database_confirmation(connection: psycopg.Connection, confirmed_name: str) -> None:
    actual_name = connection.execute(
        "select current_database() as database_name"
    ).fetchone()["database_name"]
    if actual_name != confirmed_name:
        raise SystemExit(
            f"Database hiện tại là {actual_name!r}, không khớp --confirm-database."
        )


def migrate(confirmed_name: str) -> None:
    if not settings.database_url:
        raise SystemExit("Thiếu DB_URL hoặc các biến PG*; không thể kết nối PostgreSQL.")
    with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
        _check_database_confirmation(connection, confirmed_name)

    from etl.db import DatabaseClient

    client = DatabaseClient(settings.database_url, PROJECT_ROOT / "sql" / "init.sql")
    try:
        client.ensure_schema()
    finally:
        client.close()
    print(f"Đã áp dụng các script schema vào database {confirmed_name!r}.")


def _normalize_email(email: str | None) -> str | None:
    if email is None:
        return None
    normalized = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
        raise SystemExit("Email quản trị không đúng định dạng.")
    return normalized


def create_admin(
    username: str,
    display_name: str,
    confirmed_name: str,
    email: str | None = None,
) -> None:
    if not settings.database_url:
        raise SystemExit("Thiếu DB_URL hoặc các biến PG*; không thể kết nối PostgreSQL.")
    with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
        _check_database_confirmation(connection, confirmed_name)
    password = getpass.getpass("Mật khẩu mới (tối thiểu 12 ký tự): ")
    confirmation = getpass.getpass("Nhập lại mật khẩu: ")
    if password != confirmation:
        raise SystemExit("Hai mật khẩu không khớp.")
    encoded = hash_password(password)
    normalized_email = _normalize_email(email)
    try:
        with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
            table_exists = connection.execute(
                "select to_regclass('app.admin_users') is not null as exists"
            ).fetchone()["exists"]
            if not table_exists:
                raise SystemExit(
                    "Chưa có app.admin_users. Hãy chạy migration 005 trong một lần bảo trì đã được duyệt."
                )
            has_email = connection.execute(
                "select exists(select 1 from information_schema.columns "
                "where table_schema='app' and table_name='admin_users' and column_name='email') as has_email"
            ).fetchone()["has_email"]
            if not has_email:
                raise SystemExit("Thiếu migration 010_admin_user_email.sql.")
            with connection.transaction():
                count = connection.execute(
                    "select count(*) as total from app.admin_users"
                ).fetchone()["total"]
                role = "super_admin" if count == 0 else "admin"
                created = connection.execute(
                    "insert into app.admin_users"
                    "(username,display_name,email,password_hash,role) "
                    "values (%s,%s,%s,%s,%s) returning id",
                    (username.strip().lower(), display_name.strip(), normalized_email, encoded, role),
                ).fetchone()
                _write_cli_audit(
                    connection,
                    "bootstrap_create",
                    created["id"],
                    username.strip().lower(),
                    {"role": role, "is_active": True},
                )
    except psycopg.Error:
        raise SystemExit("Không thể tạo tài khoản quản trị; kiểm tra DB/migration và quyền kết nối.") from None
    print(f"Đã tạo tài khoản quản trị {username.strip().lower()} với vai trò {role}.")


def seed_admin(confirmed_name: str) -> None:
    if not settings.database_url:
        raise SystemExit("Thiếu DB_URL hoặc các biến PG*; không thể kết nối PostgreSQL.")
    password = os.environ.get("ADMIN_BOOTSTRAP_PASSWORD", "").strip()
    if not password:
        password = os.environ.get("ADMIN_PASSWORD", "")
    if not password:
        raise SystemExit(
            "Cần đặt ADMIN_BOOTSTRAP_PASSWORD trong môi trường; không truyền password qua tham số CLI."
        )
    try:
        with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
            _check_database_confirmation(connection, confirmed_name)
            table_exists = connection.execute(
                "select to_regclass('app.admin_users') is not null as exists"
            ).fetchone()["exists"]
            if not table_exists:
                raise SystemExit(
                    "Chưa có app.admin_users. Hãy áp dụng migration 005 sau khi được phê duyệt."
                )
            has_email = connection.execute(
                "select exists(select 1 from information_schema.columns "
                "where table_schema='app' and table_name='admin_users' and column_name='email') as has_email"
            ).fetchone()["has_email"]
            if not has_email:
                raise SystemExit("Thiếu migration 010_admin_user_email.sql.")
            with connection.transaction():
                connection.execute(
                    "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    ("suviet:seed-admin:admin",),
                )
                existing = connection.execute(
                    "select id from app.admin_users where lower(username)=lower(%s) "
                    "or lower(email)=lower(%s) "
                    "for update",
                    ("admin", "admin@suviet.local"),
                ).fetchone()
                if existing is not None:
                    print(
                        f"Tài khoản admin đã tồn tại (id={existing['id']}); "
                        "giữ nguyên và không thay đổi password."
                    )
                    return
                created = connection.execute(
                    "insert into app.admin_users"
                    "(username,display_name,email,password_hash,role,is_active) "
                    "values (%s,%s,%s,%s,'admin',true) "
                    "on conflict (username) do nothing returning id",
                    (
                        "admin",
                        "Sử Việt Administrator",
                        "admin@suviet.local",
                        hash_password(password),
                    ),
                ).fetchone()
                if created is None:
                    print("Tài khoản admin đã tồn tại; không thay đổi password.")
                    return
                _write_cli_audit(
                    connection,
                    "seed_create",
                    created["id"],
                    "admin",
                    {"role": "admin", "is_active": True},
                )
    except psycopg.Error:
        raise SystemExit(
            "Không thể seed tài khoản quản trị; kiểm tra database, migration và quyền kết nối."
        ) from None
    print(f"Đã tạo tài khoản admin (id={created['id']}).")


def set_admin_password(username: str, confirmed_name: str) -> None:
    if not settings.database_url:
        raise SystemExit("Thiếu DB_URL hoặc các biến PG*; không thể kết nối PostgreSQL.")
    password = getpass.getpass("Mật khẩu mới (tối thiểu 12 ký tự): ")
    confirmation = getpass.getpass("Nhập lại mật khẩu: ")
    if password != confirmation:
        raise SystemExit("Hai mật khẩu không khớp.")
    encoded = hash_password(password)
    try:
        with psycopg.connect(settings.database_url, row_factory=dict_row) as connection:
            _check_database_confirmation(connection, confirmed_name)
            with connection.transaction():
                updated = connection.execute(
                    "update app.admin_users set password_hash=%s, updated_at=now() "
                    "where lower(username)=lower(%s) returning id,username",
                    (encoded, username.strip()),
                ).fetchone()
                if updated is None:
                    raise SystemExit("Không tìm thấy tài khoản quản trị.")
                connection.execute(
                    "update app.admin_refresh_tokens set revoked_at=coalesce(revoked_at,now()) "
                    "where user_id=%s and revoked_at is null",
                    (updated["id"],),
                )
                _write_cli_audit(
                    connection,
                    "password_reset",
                    updated["id"],
                    updated["username"],
                    {"password_updated": True, "refresh_tokens_revoked": True},
                )
    except psycopg.Error:
        raise SystemExit(
            "Không thể đổi mật khẩu quản trị; kiểm tra database, migration và quyền kết nối."
        ) from None
    print(f"Đã đổi password cho tài khoản quản trị id={updated['id']}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap tài khoản quản trị Sử Việt.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    migration = subparsers.add_parser("migrate", help="Áp dụng schema sau khi xác nhận database.")
    migration.add_argument("--confirm-database", required=True)
    create = subparsers.add_parser("create-admin")
    create.add_argument("--username", required=True)
    create.add_argument("--display-name", required=True)
    create.add_argument("--email")
    create.add_argument("--confirm-database", required=True)
    seed = subparsers.add_parser(
        "seed-admin",
        help="Tạo tài khoản development admin nếu chưa tồn tại (password từ ADMIN_PASSWORD).",
    )
    seed.add_argument("--confirm-database", required=True)
    change_password = subparsers.add_parser(
        "set-admin-password",
        help="Đổi password quản trị bằng prompt tương tác.",
    )
    change_password.add_argument("--username", required=True)
    change_password.add_argument("--confirm-database", required=True)
    args = parser.parse_args()
    if args.command == "migrate":
        migrate(args.confirm_database)
    elif args.command == "create-admin":
        create_admin(args.username, args.display_name, args.confirm_database, args.email)
    elif args.command == "seed-admin":
        seed_admin(args.confirm_database)
    elif args.command == "set-admin-password":
        set_admin_password(args.username, args.confirm_database)


if __name__ == "__main__":
    main()
