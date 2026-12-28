"""Công cụ tối thiểu để xem hàng chờ và xác minh thủ công sự kiện."""
import argparse
import os
import sys
from typing import Any


def verify_event_version(db: Any, version_id: int) -> None:
    row = db.fetchone(
        "select v.id, v.title, v.summary, v.content, v.start_year, v.end_year, "
        "v.date_text, v.period_text, v.has_conflict "
        "from app.event_versions v where v.id = %s",
        (version_id,),
    )
    if row is None:
        raise ValueError(f"Không tìm thấy event_version id={version_id}.")

    _, title, summary, content, start_year, end_year, date_text, period_text, has_conflict = row
    if not title or not (summary or content):
        raise ValueError("Không thể xác minh: thiếu tiêu đề hoặc nội dung/tóm tắt.")
    if start_year is not None and end_year is not None and start_year > end_year:
        raise ValueError("Không thể xác minh: start_year lớn hơn end_year.")
    if start_year is None and not (date_text or period_text):
        raise ValueError("Không thể xác minh: thiếu năm, thời kỳ và mô tả thời gian.")
    for year_label, event_year in (("start_year", start_year), ("end_year", end_year)):
        if event_year is None:
            continue
        matching_period = db.fetchone(
            "select 1 from app.periods where %s between start_year and end_year limit 1",
            (event_year,),
        )
        if matching_period is None:
            raise ValueError(
                f"Không thể xác minh: {year_label}={event_year} chưa khớp thời kỳ nào trong app.periods."
            )
    if has_conflict:
        raise ValueError("Không thể xác minh: sự kiện còn mâu thuẫn chưa xử lý.")

    source_counts = db.fetchone(
        "select count(*), count(*) filter (where exists ("
        "select 1 from raw.pdf_documents d "
        "join raw.document_pages p on p.document_id = d.id "
        "where d.source_id = s.source_id and p.file_page = s.file_page)) "
        "from app.event_version_sources s where s.event_version_id = %s",
        (version_id,),
    )
    if source_counts is None or source_counts[0] == 0 or source_counts[1] != source_counts[0]:
        raise ValueError("Không thể xác minh: thiếu nguồn hoặc trang PDF đối chiếu được.")

    with db.transaction():
        db.execute(
            "update app.event_version_sources set verified = true where event_version_id = %s",
            (version_id,),
        )
        db.execute(
            "update app.event_timelines set verification_status = 'verified' "
            "where event_version_id = %s",
            (version_id,),
        )
        db.execute(
            "update app.event_versions set status = 'published', "
            "verification_status = 'verified', published_at = coalesce(published_at, now()) "
            "where id = %s",
            (version_id,),
        )


def verify_figure(db: Any, figure_id: int) -> None:
    row = db.fetchone(
        "select id, name, birth_year, death_year, biography, historical_role, contributions "
        "from app.figures where id = %s",
        (figure_id,),
    )
    if row is None:
        raise ValueError(f"Không tìm thấy figure id={figure_id}.")
    _, name, birth_year, death_year, biography, historical_role, contributions = row
    if birth_year is not None and death_year is not None and birth_year > death_year:
        raise ValueError("Không thể xác minh: năm sinh lớn hơn năm mất.")
    if not (biography or historical_role or contributions):
        raise ValueError("Không thể xác minh: thiếu tiểu sử, vai trò hoặc đóng góp.")

    source_counts = db.fetchone(
        "select count(*), count(*) filter (where exists ("
        "select 1 from raw.pdf_documents d "
        "join raw.document_pages p on p.document_id = d.id "
        "where d.source_id = s.source_id and p.file_page = s.file_page)) "
        "from app.figure_sources s where s.figure_id = %s",
        (figure_id,),
    )
    if source_counts is None or source_counts[0] == 0 or source_counts[1] != source_counts[0]:
        raise ValueError(f"Không thể xác minh nhân vật {name!r}: thiếu nguồn/trang hợp lệ.")

    with db.transaction():
        db.execute(
            "update app.figure_sources set verification_status = 'verified' where figure_id = %s",
            (figure_id,),
        )
        db.execute(
            "update app.figures set verification_status = 'verified' where id = %s",
            (figure_id,),
        )


def verify_content_draft(db: Any, draft_id: int) -> None:
    draft = db.fetchone(
        "select status from app.content_drafts where id = %s",
        (draft_id,),
    )
    if draft is None:
        raise ValueError(f"Không tìm thấy content_draft id={draft_id}.")
    if draft[0] == "rejected":
        raise ValueError("Không thể xác minh bản nháp đã bị từ chối.")

    claims = db.fetchall(
        "select id from app.content_draft_claims where draft_id = %s order by section, sequence_no",
        (draft_id,),
    )
    if not claims:
        raise ValueError("Không thể xác minh bản nháp không có ý/câu nào.")

    for (claim_id,) in claims:
        citations = db.fetchall(
            "select p.text, cs.start_char, cs.end_char "
            "from app.content_draft_claim_sources cs "
            "join raw.source_passages p on p.id = cs.evidence_id "
            "where cs.claim_id = %s",
            (claim_id,),
        )
        if not citations:
            raise ValueError(f"Không thể xác minh claim id={claim_id}: thiếu citation.")
        if any(start < 0 or end <= start or end > len(text) for text, start, end in citations):
            raise ValueError(f"Không thể xác minh claim id={claim_id}: citation offset ngoài đoạn nguồn.")
        if any(not text[start:end].strip() for text, start, end in citations):
            raise ValueError(f"Không thể xác minh claim id={claim_id}: citation không có quote.")

    with db.transaction():
        db.execute(
            "update app.content_drafts set status = 'verified' where id = %s",
            (draft_id,),
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Xem hàng chờ và xác minh thủ công sự kiện.")
    parser.add_argument("--db-url", default=os.environ.get("REVIEW_DB_URL", ""))
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list-events", help="Liệt kê sự kiện cần duyệt.")
    actions.add_parser("list-figures", help="Liệt kê nhân vật cần duyệt.")
    actions.add_parser("list-drafts", help="Liệt kê các bản nháp nội dung cần duyệt.")
    verify = actions.add_parser("verify-event", help="Xác minh và xuất bản một event_version.")
    verify.add_argument("version_id", type=int)
    verify_figure_parser = actions.add_parser("verify-figure", help="Xác minh một nhân vật.")
    verify_figure_parser.add_argument("figure_id", type=int)
    verify_draft_parser = actions.add_parser("verify-draft", help="Xác minh citation của một bản nháp.")
    verify_draft_parser.add_argument("draft_id", type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.db_url:
        raise SystemExit("Cần truyền --db-url hoặc đặt REVIEW_DB_URL; không dùng mặc định suviet.")

    import psycopg

    with psycopg.connect(args.db_url, connect_timeout=3) as con:
        database_name = con.execute("select current_database()").fetchone()[0]
    if database_name == "suviet":
        raise SystemExit("Từ chối thao tác trên database suviet; dùng database test hoặc được chỉ định.")

    from etl.db import DatabaseClient
    from pathlib import Path

    project_root = Path(__file__).resolve().parent.parent
    db = DatabaseClient(args.db_url, project_root / "sql" / "init.sql")
    try:
        db.ensure_schema()
        if args.action == "list-events":
            rows = db.fetchall(
                "select id, title, start_year, verification_status, has_conflict "
                "from app.event_versions where status = 'draft' "
                "order by start_year nulls last, id"
            )
            for row in rows:
                print("\t".join("" if value is None else str(value) for value in row))
        elif args.action == "list-figures":
            rows = db.fetchall(
                "select id, name, birth_year, death_year, verification_status "
                "from app.figures where verification_status != 'verified' order by name"
            )
            for row in rows:
                print("\t".join("" if value is None else str(value) for value in row))
        elif args.action == "list-drafts":
            rows = db.fetchall(
                "select id, target_type, target_key, source_chapter, provider, model "
                "from app.content_drafts where status = 'needs_review' order by id"
            )
            for row in rows:
                print("\t".join("" if value is None else str(value) for value in row))
        elif args.action == "verify-figure":
            verify_figure(db, args.figure_id)
            print(f"Đã xác minh figure id={args.figure_id}.")
        elif args.action == "verify-draft":
            verify_content_draft(db, args.draft_id)
            print(f"Đã xác minh content_draft id={args.draft_id}.")
        else:
            verify_event_version(db, args.version_id)
            print(f"Đã xác minh event_version id={args.version_id}.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
