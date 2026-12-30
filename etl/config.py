"""Cấu hình cho pipeline ETL."""
from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Dict, Any, Mapping

from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict, make_conninfo
import yaml


_PG_CONNECTION_FIELDS = {
    "host": "PGHOST",
    "port": "PGPORT",
    "user": "PGUSER",
    "password": "PGPASSWORD",
    "dbname": "PGDATABASE",
}


def validate_db_url_pg_settings(
    db_url: str,
    environ: Mapping[str, str] | None = None,
) -> None:
    """Reject ETL/dbt invocations whose connection settings target different databases."""
    settings = os.environ if environ is None else environ
    try:
        db_settings = conninfo_to_dict(db_url)
    except ProgrammingError as exc:
        raise ValueError("DB_URL is not valid PostgreSQL connection information.") from exc

    mismatches = [
        variable
        for field_name, variable in _PG_CONNECTION_FIELDS.items()
        if db_settings.get(field_name) != settings.get(variable)
    ]
    if mismatches:
        raise ValueError(
            "DB_URL and PG* settings must describe the same connection; "
            f"mismatched variables: {', '.join(mismatches)}."
        )


def _load_dotenv(env_path: Path) -> None:
    """Nạp biến môi trường từ file .env nếu chưa được set trong shell."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def load_environment(project_root: Path) -> None:
    """Load project environment variables without constructing a database config."""
    if os.environ.get("PYTHON_DOTENV_DISABLED") == "1":
        return
    _load_dotenv(Path(project_root).resolve() / ".env")


@dataclass
class ETLConfig:
    """Tham số cấu hình tập trung cho ETL."""
    project_root: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent)
    pdf_dir: Path = field(default_factory=lambda: Path("data/pdf"))
    db_url: str = ""
    seeds_dir: Path = field(default_factory=lambda: Path("dbt/seeds"))
    output_dir: Path = field(default_factory=lambda: Path("output"))
    log_dir: Path = field(default_factory=lambda: Path("logs"))
    chunk_min_words: int = 1500
    chunk_max_words: int = 2500
    chunk_overlap_words: int = 200
    metadata_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.project_root = Path(self.project_root).resolve()
        load_environment(self.project_root)
        if not self.pdf_dir.is_absolute():
            self.pdf_dir = (self.project_root / self.pdf_dir).resolve()
        if not self.seeds_dir.is_absolute():
            self.seeds_dir = (self.project_root / self.seeds_dir).resolve()
        if not self.output_dir.is_absolute():
            self.output_dir = (self.project_root / self.output_dir).resolve()
        if not self.log_dir.is_absolute():
            self.log_dir = (self.project_root / self.log_dir).resolve()

        if not self.db_url:
            env_url = os.environ.get("DB_URL", "").strip()
            if env_url:
                self.db_url = env_url
            else:
                missing = [
                    name for name in _PG_CONNECTION_FIELDS.values()
                    if not os.environ.get(name, "").strip()
                ]
                if missing:
                    raise ValueError(
                        "Set DB_URL or complete PostgreSQL settings; missing: "
                        + ", ".join(missing)
                    )
                self.db_url = make_conninfo(
                    **{
                        field_name: os.environ[variable]
                        for field_name, variable in _PG_CONNECTION_FIELDS.items()
                    }
                )

        # Đọc metadata tùy chọn (nếu người dùng có file data/sources_metadata.yml)
        meta_file = self.project_root / "data" / "sources_metadata.yml"
        if meta_file.exists():
            with open(meta_file, encoding="utf-8") as f:
                loaded = yaml.safe_load(f) or {}
            if isinstance(loaded, dict):
                self.metadata_overrides = loaded
