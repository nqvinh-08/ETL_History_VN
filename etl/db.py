"""Lớp kết nối PostgreSQL thống nhất cho toàn bộ pipeline ETL (sử dụng schema từ sql/init.sql và sql/migrations/)."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence, Tuple


class DatabaseClient:
    """Wrapper PostgreSQL; raw.schema_migrations lưu checksum các script đã áp dụng."""

    def __init__(self, db_url: str, init_sql_path: Optional[Path] = None) -> None:
        self.db_url = db_url
        self.init_sql_path = init_sql_path
        self.backend = "postgres"
        self._conn: Any = None

    def connect(self) -> None:
        if self._conn is not None:
            return
        import psycopg
        self._conn = psycopg.connect(self.db_url)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def ensure_schema(self) -> None:
        self.connect()
        with self.transaction():
            self._conn.execute("create schema if not exists raw")
            self._conn.execute(
                "create table if not exists raw.schema_migrations ("
                "migration_name text primary key, checksum varchar(64) not null, "
                "applied_at timestamptz not null default now())"
            )

        if self.init_sql_path and self.init_sql_path.exists():
            sql_text = self.init_sql_path.read_text(encoding="utf-8")
            self._apply_schema_script(self.init_sql_path.name, sql_text)
        migrations_dir = self.init_sql_path.parent / "migrations" if self.init_sql_path else None
        if migrations_dir and migrations_dir.exists():
            for mig in sorted(migrations_dir.glob("*.sql")):
                mig_sql = mig.read_text(encoding="utf-8")
                self._apply_schema_script(mig.name, mig_sql)

    def _apply_schema_script(self, name: str, sql_text: str) -> None:
        """Apply each bootstrap/migration once and reject edits to an applied script."""
        checksum = hashlib.sha256(sql_text.encode("utf-8")).hexdigest()
        with self.transaction():
            self._conn.execute("select pg_advisory_xact_lock(hashtext(%s))", ("etl-schema-migrations",))
            row = self._conn.execute(
                "select checksum from raw.schema_migrations where migration_name = %s",
                (name,),
            ).fetchone()
            if row is not None:
                if row[0] != checksum:
                    raise RuntimeError(
                        f"Schema script {name!r} changed after application; add a new migration instead."
                    )
                return

            self._conn.execute(sql_text)
            self._conn.execute(
                "insert into raw.schema_migrations(migration_name, checksum) values (%s, %s)",
                (name, checksum),
            )

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Context manager bảo đảm commit khi thành công và rollback khi có lỗi."""
        self.connect()
        try:
            yield
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Any:
        self.connect()
        cur = self._conn.cursor()
        cur.execute(sql, params)
        return cur

    def fetchone(self, sql: str, params: Sequence[Any] = ()) -> Optional[Tuple[Any, ...]]:
        cur = self.execute(sql, params)
        row = cur.fetchone()
        if row is None:
            return None
        return tuple(row)

    def fetchall(self, sql: str, params: Sequence[Any] = ()) -> list[Tuple[Any, ...]]:
        cur = self.execute(sql, params)
        return [tuple(r) for r in cur.fetchall()]
