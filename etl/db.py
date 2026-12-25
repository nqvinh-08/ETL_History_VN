"""Lớp trừu tượng kết nối CSDL hỗ trợ PostgreSQL (production) và SQLite (local/test)."""
from contextlib import contextmanager
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator, Optional, Sequence, Tuple


SQLITE_SCHEMA_SQL = """
create table if not exists app_sources (
  id integer primary key autoincrement,
  title text not null,
  authors text,
  publisher text,
  edition text,
  published_year integer,
  url text,
  usage_scope text default 'citation_only',
  source_type text default 'book',
  reliability_tier text default 'unverified',
  file_hash text unique,
  ingested_at text default (datetime('now')),
  processing_status text default 'completed'
);

create table if not exists app_periods (
  id integer primary key,
  name text not null unique,
  start_year integer not null,
  end_year integer not null,
  sort_order integer not null
);

create table if not exists app_places (
  id integer primary key autoincrement,
  source_name text not null unique,
  latitude real,
  longitude real,
  location_note text,
  region text,
  historical_description text,
  verification_status text default 'needs_review'
);

create table if not exists app_place_names (
  id integer primary key autoincrement,
  place_id integer not null references app_places(id) on delete cascade,
  name text not null,
  name_type text not null check (name_type in ('old', 'current', 'alias')),
  period_note text,
  unique (place_id, name, name_type)
);

create table if not exists app_place_sources (
  place_id integer not null references app_places(id) on delete cascade,
  source_id integer not null references app_sources(id) on delete cascade,
  printed_page integer,
  file_page integer not null default 1,
  quote_text text,
  verification_status text not null default 'needs_review',
  primary key (place_id, source_id, file_page)
);

create table if not exists app_figures (
  id integer primary key autoincrement,
  name text not null unique,
  description text,
  birth_name text,
  courtesy_name text,
  aliases text,
  birth_year integer,
  death_year integer,
  hometown text,
  origin text,
  family_background text,
  biography text,
  titles_positions text,
  dynasty_or_period text,
  historical_role text,
  contributions text,
  verification_status text default 'needs_review'
);

create table if not exists app_figure_sources (
  figure_id integer not null references app_figures(id) on delete cascade,
  source_id integer not null references app_sources(id) on delete cascade,
  printed_page integer,
  file_page integer not null default 1,
  quote_text text,
  verification_status text not null default 'needs_review',
  primary key (figure_id, source_id, file_page)
);

create table if not exists app_dynasties (
  id integer primary key autoincrement,
  name text not null unique,
  start_year integer,
  end_year integer,
  founder text,
  rulers text,
  capital text,
  founding_context text,
  ending_context text,
  verification_status text not null default 'needs_review',
  created_at text not null default (datetime('now'))
);

create table if not exists app_dynasty_sources (
  dynasty_id integer not null references app_dynasties(id) on delete cascade,
  source_id integer not null references app_sources(id) on delete cascade,
  printed_page integer,
  file_page integer not null default 1,
  quote_text text,
  verification_status text not null default 'needs_review',
  primary key (dynasty_id, source_id, file_page)
);

create table if not exists app_events (
  id integer primary key autoincrement,
  code text not null unique,
  is_featured integer not null default 0,
  created_at text not null default (datetime('now'))
);

create table if not exists app_event_versions (
  id integer primary key autoincrement,
  event_id integer not null references app_events(id) on delete cascade,
  version_no integer not null,
  status text not null check (status in ('draft','pending','published','hidden')),
  title text not null,
  other_names text,
  event_type text,
  summary text,
  content text,
  location_text text,
  context text,
  root_cause text,
  direct_cause text,
  objectives text,
  forces text,
  direct_result text,
  long_term_impact text,
  historical_significance text,
  historical_lessons text,
  parent_event_id integer references app_events(id),
  start_year integer,
  start_month integer,
  start_day integer,
  end_year integer,
  end_month integer,
  end_day integer,
  date_text text,
  date_certainty text check (date_certainty in ('exact','approximate','unknown')),
  verification_status text default 'needs_review',
  has_conflict integer not null default 0,
  conflict_note text,
  created_at text not null default (datetime('now')),
  published_at text,
  unique (event_id, version_no)
);

create table if not exists app_event_timelines (
  id integer primary key autoincrement,
  event_version_id integer not null references app_event_versions(id) on delete cascade,
  sequence_no integer not null,
  time_text text,
  start_year integer,
  start_month integer,
  start_day integer,
  end_year integer,
  location text,
  details text not null,
  raw_excerpt text,
  normalized_summary text,
  participants text,
  participant_roles text,
  key_actions text,
  forces text,
  stage_result text,
  source_id integer references app_sources(id),
  printed_page integer,
  file_page integer,
  verification_status text not null default 'needs_review',
  unique (event_version_id, sequence_no, source_id, file_page)
);

create table if not exists app_event_relations (
  id integer primary key autoincrement,
  source_event_id integer not null references app_events(id) on delete cascade,
  target_event_id integer not null references app_events(id) on delete cascade,
  relation_type text not null check (relation_type in ('parent_of', 'precedes', 'causes', 'related_to')),
  evidence_text text,
  source_id integer references app_sources(id),
  printed_page integer,
  file_page integer,
  unique (source_event_id, target_event_id, relation_type)
);

create table if not exists app_extraction_conflicts (
  id integer primary key autoincrement,
  entity_type text not null,
  entity_key text not null,
  field_name text not null,
  existing_value text,
  incoming_value text,
  existing_source_id integer references app_sources(id),
  incoming_source_id integer references app_sources(id),
  printed_page integer,
  file_page integer,
  status text not null default 'needs_review',
  note text,
  created_at text not null default (datetime('now'))
);

create table if not exists app_event_version_places (
  event_version_id integer references app_event_versions(id) on delete cascade,
  place_id integer references app_places(id),
  name_in_source text,
  primary key (event_version_id, place_id)
);

create table if not exists app_event_version_figures (
  event_version_id integer references app_event_versions(id) on delete cascade,
  figure_id integer references app_figures(id),
  role_note text,
  primary key (event_version_id, figure_id)
);

create table if not exists app_event_version_dynasties (
  event_version_id integer not null references app_event_versions(id) on delete cascade,
  dynasty_id integer not null references app_dynasties(id) on delete cascade,
  primary key (event_version_id, dynasty_id)
);

create table if not exists app_event_version_sources (
  event_version_id integer references app_event_versions(id) on delete cascade,
  source_id integer references app_sources(id),
  printed_page integer,
  file_page integer not null default 1,
  verified integer not null default 0,
  primary key (event_version_id, source_id, file_page)
);

create table if not exists raw_pdf_documents (
  id integer primary key autoincrement,
  file_name text not null,
  file_path text not null,
  file_hash text not null unique,
  file_size integer not null default 0,
  source_id integer references app_sources(id),
  title text,
  authors text,
  publisher text,
  published_year integer,
  page_count integer not null default 0,
  adapter_name text not null,
  status text not null default 'processed',
  retry_count integer not null default 0,
  last_error text,
  last_processed_at text not null default (datetime('now')),
  created_at text not null default (datetime('now'))
);

create table if not exists raw_document_pages (
  id integer primary key autoincrement,
  document_id integer not null references raw_pdf_documents(id) on delete cascade,
  file_page integer not null,
  printed_page integer,
  printed_page_label text,
  body text not null,
  footnotes text,
  tables_json text,
  loaded_at text not null default (datetime('now')),
  unique (document_id, file_page)
);

create table if not exists raw_etl_runs (
  id integer primary key autoincrement,
  started_at text not null default (datetime('now')),
  finished_at text,
  status text not null default 'running',
  total_files integer not null default 0,
  processed_files integer not null default 0,
  skipped_files integer not null default 0,
  failed_files integer not null default 0,
  records_extracted integer not null default 0,
  records_loaded integer not null default 0,
  records_skipped integer not null default 0,
  error_summary text
);

create table if not exists raw_etl_file_logs (
  id integer primary key autoincrement,
  run_id integer not null references raw_etl_runs(id) on delete cascade,
  file_name text not null,
  file_path text not null,
  file_hash text,
  file_size integer not null default 0,
  adapter_name text,
  started_at text not null default (datetime('now')),
  finished_at text,
  status text not null,
  pages_total integer not null default 0,
  pages_extracted integer not null default 0,
  tables_extracted integer not null default 0,
  records_extracted integer not null default 0,
  records_loaded integer not null default 0,
  records_skipped integer not null default 0,
  error_stage text,
  error_message text
);
"""


class DatabaseClient:
    """Wrapper thống nhất cho PostgreSQL và SQLite với transaction an toàn."""

    def __init__(self, db_url: str, init_sql_path: Optional[Path] = None) -> None:
        self.db_url = db_url
        self.init_sql_path = init_sql_path
        self.backend = "sqlite" if self._is_sqlite(db_url) else "postgres"
        self._conn: Any = None

    @staticmethod
    def _is_sqlite(db_url: str) -> bool:
        return db_url.startswith("sqlite:///") or db_url == ":memory:" or db_url.endswith(".db") or db_url.endswith(".sqlite")

    def connect(self) -> None:
        if self._conn is not None:
            return
        if self.backend == "sqlite":
            path = self.db_url
            if path.startswith("sqlite:///"):
                path = path[len("sqlite:///"):]
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(path)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")
        else:
            import psycopg
            self._conn = psycopg.connect(self.db_url)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def ensure_schema(self) -> None:
        self.connect()
        if self.backend == "sqlite":
            self._conn.executescript(SQLITE_SCHEMA_SQL)
            self._conn.commit()
        else:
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
            if self.backend == "sqlite":
                self._conn.execute("BEGIN")
            yield
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def _adapt_sql(self, sql: str) -> str:
        if self.backend == "postgres":
            return sql
        # Chuyển schema.table -> schema_table và %s -> ? cho SQLite
        adapted = re.sub(r"\b(raw|app)\.([a-zA-Z_][a-zA-Z0-9_]*)", r"\1_\2", sql)
        adapted = adapted.replace("now()", "datetime('now')")
        adapted = adapted.replace("%s", "?")
        return adapted

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Any:
        self.connect()
        adapted = self._adapt_sql(sql)
        cur = self._conn.cursor()
        cur.execute(adapted, params)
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
