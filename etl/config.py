"""Cấu hình cho pipeline ETL."""
from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Dict, Any
import yaml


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
        _load_dotenv(self.project_root / ".env")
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
                pg_host = os.environ.get("PGHOST", "localhost")
                pg_port = os.environ.get("PGPORT", "5432")
                pg_user = os.environ.get("PGUSER", "postgres")
                pg_pass = os.environ.get("PGPASSWORD", "postgres")
                pg_db = os.environ.get("PGDATABASE", "suviet")
                self.db_url = (
                    f"host={pg_host} port={pg_port} user={pg_user} "
                    f"password={pg_pass} dbname={pg_db}"
                )

        # Đọc metadata tùy chọn (nếu người dùng có file data/sources_metadata.yml)
        meta_file = self.project_root / "data" / "sources_metadata.yml"
        if meta_file.exists():
            with open(meta_file, encoding="utf-8") as f:
                loaded = yaml.safe_load(f) or {}
            if isinstance(loaded, dict):
                self.metadata_overrides = loaded
