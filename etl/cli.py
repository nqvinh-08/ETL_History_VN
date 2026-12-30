"""CLI entrypoint cho hệ thống ETL Historical Knowledge Database."""
import argparse
import json
from pathlib import Path
import sys

from etl.config import ETLConfig
from etl.pipeline import export_documents, run_etl


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Hệ thống ETL trích xuất tri thức lịch sử Việt Nam từ nhiều file PDF.")
    p.add_argument("--pdf-dir", type=Path, default=Path("data/pdf"), help="Thư mục chứa các file PDF (mặc định: data/pdf)")
    p.add_argument("--file", type=Path, default=None, help="Chỉ xử lý 1 file cụ thể")
    p.add_argument("--db-url", type=str, default="", help="Chuỗi kết nối PostgreSQL hoặc sqlite:///path.db")
    p.add_argument("--force", action="store_true", help="Ép xử lý lại cả các file có checksum không đổi")
    p.add_argument("--retry-failed", action="store_true", help="Chạy lại các tài liệu đã thất bại ở các lần trước")
    p.add_argument("--export-only", action="store_true", help="Trích xuất và export JSON, không khởi tạo/kết nối database")
    p.add_argument("--export-dir", type=Path, default=None, help="Thư mục export-only")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    config = ETLConfig(
        pdf_dir=args.pdf_dir,
        db_url=args.db_url or ("postgresql://export-only/export-only" if args.export_only else ""),
    )
    if args.export_only:
        summary = export_documents(
            config=config,
            single_file=args.file,
            export_dir=args.export_dir,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    summary = run_etl(
        config=config,
        single_file=args.file,
        force=args.force,
        retry_failed=args.retry_failed,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["failed_files"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
