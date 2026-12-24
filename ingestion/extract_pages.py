"""Wrapper tương thích ngược: chạy ETL cho 1 file hoặc thư mục PDF (không phụ thuộc CSV)."""
from pathlib import Path
import sys

from etl.config import ETLConfig
from etl.pipeline import run_etl


def main(target: str) -> None:
    path = Path(target).resolve()
    config = ETLConfig()
    if path.is_file():
        run_etl(config, single_file=path)
    else:
        config.pdf_dir = path
        run_etl(config)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Dùng: python ingestion/extract_pages.py <file.pdf|thu_muc_pdf>", file=sys.stderr)
        sys.exit(1)
    main(sys.argv[1])
