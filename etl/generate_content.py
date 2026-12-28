"""Sinh một bản nháp từ bằng chứng của đúng một chương; không tự xuất bản."""
import argparse
from pathlib import Path
import sys
from typing import Sequence

from etl.content import ContentDraftService, GeminiAPIClient
from etl.evidence import SourcePassage, load_source_passages, select_figure_evidence


def select_chapter_passages(
    passages: Sequence[SourcePassage],
    chapter: str,
    target_type: str,
    target_label: str,
) -> list[SourcePassage]:
    chapter_passages = [
        passage for passage in passages
        if (passage.chapter_heading or "").strip().casefold() == chapter.strip().casefold()
    ]
    if target_type == "figure":
        chapter_passages = select_figure_evidence(chapter_passages, target_label)
    if not chapter_passages:
        raise ValueError(f"Không tìm thấy bằng chứng thuộc chương {chapter!r} cho mục tiêu đã chọn.")
    return chapter_passages


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Tạo một bản nháp có citation từ một chương.")
    parser.add_argument("--db-url", required=True, help="Kết nối tới database đích; không mặc định vào suviet.")
    parser.add_argument("--target-type", choices=("event", "figure"), required=True)
    parser.add_argument("--target-key", required=True)
    parser.add_argument("--target-label", required=True)
    parser.add_argument("--chapter", required=True, help="Tên chương phải khớp với chapter_heading đã nạp.")
    parser.add_argument("--allow-network", action="store_true", help="Bật gọi Gemini cho lần chạy này.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.allow_network:
        raise SystemExit("Cần xác nhận gọi API bằng --allow-network; mặc định không có request mạng.")

    import psycopg

    with psycopg.connect(args.db_url, connect_timeout=3) as con:
        database_name = con.execute("select current_database()").fetchone()[0]
    if database_name == "suviet":
        raise SystemExit("Từ chối thao tác trên database suviet; dùng database test hoặc được chỉ định.")

    project_root = Path(__file__).resolve().parent.parent
    from etl.db import DatabaseClient

    db = DatabaseClient(args.db_url, project_root / "sql" / "init.sql")
    try:
        db.ensure_schema()
        passages = select_chapter_passages(
            load_source_passages(db),
            args.chapter,
            args.target_type,
            args.target_label,
        )
        generator = GeminiAPIClient.from_environment(project_root, allow_network=True)
        draft_id = ContentDraftService(db, generator).generate_and_store(
            args.target_type,
            args.target_key,
            args.target_label,
            args.chapter,
            passages,
        )
        print(f"Draft id={draft_id} status=needs_review evidence_count={len(passages)}")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
