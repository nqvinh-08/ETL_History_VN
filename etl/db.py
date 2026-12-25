"""Lớp kết nối PostgreSQL thống nhất cho toàn bộ pipeline ETL (sử dụng schema từ sql/init.sql và sql/migrations/)."""
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence, Tuple


class DatabaseClient:
    """Wrapper kết nối PostgreSQL với transaction an toàn và auto-migration."""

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
        if self.init_sql_path and self.init_sql_path.exists():
            sql_text = self.init_sql_path.read_text(encoding="utf-8")
            with self.transaction():
                self._conn.execute(sql_text)
        migrations_dir = self.init_sql_path.parent / "migrations" if self.init_sql_path else None
        if migrations_dir and migrations_dir.exists():
            for mig in sorted(migrations_dir.glob("*.sql")):
                mig_sql = mig.read_text(encoding="utf-8")
                with self.transaction():
                    self._conn.execute(mig_sql)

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
