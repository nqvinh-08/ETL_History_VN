"""Load: nạp dữ liệu lịch sử có cấu trúc vào PostgreSQL/SQLite, chống trùng lặp và phát hiện mâu thuẫn."""
import csv
from dataclasses import asdict
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from typing import Dict, Tuple

from etl.db import DatabaseClient
from etl.evidence import extract_source_passages
from etl.transform.classifier import TransformedBundle, classify_event_match
from etl.transform.ie_extractor import ExtractedDynasty, ExtractedFigure, ExtractedPlace
from etl.validate import ValidationReport


def _clip(val: str | None, max_len: int) -> str | None:
    if val is None:
        return None
    s = val.strip()
    return s[:max_len] if len(s) > max_len else s


def _normalize_alias(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", normalized)).strip()


class DatabaseLoader:
    """Nạp dữ liệu vào schema raw và app với transaction, UPSERT và kiểm soát xung đột."""

    def __init__(self, db: DatabaseClient, seeds_dir: Path | None = None) -> None:
        self.db = db
        self.seeds_dir = seeds_dir

    def _chapter_ranges_for_document(self, bundle: TransformedBundle) -> list[tuple[int, int, str]]:
        if self.seeds_dir is None:
            return []
        chapters_path = self.seeds_dir / "chapters.csv"
        if not chapters_path.exists():
            return []

        ranges = []
        with chapters_path.open(encoding="utf-8", newline="") as chapters_file:
            for row in csv.DictReader(chapters_file):
                file_pattern = (row.get("file_name_pattern") or "").strip()
                if not file_pattern or not fnmatch.fnmatchcase(
                    bundle.document.metadata.file_name.casefold(), file_pattern.casefold()
                ):
                    continue
                ranges.append((
                    int(row["first_page"]),
                    int(row["last_page"]),
                    row["chapter_name"].strip(),
                ))
        return ranges

    def seed_periods(self, seeds_dir: Path | None = None) -> int:
        """Nạp bảng app.periods bằng Python (từ dbt/seeds/periods.csv nếu có, fallback 12 thời kỳ chuẩn)."""
        default_periods = [
            (1, "Văn Lang - Âu Lạc", -700, -180, 1),
            (2, "Bắc thuộc (đến trước Vạn Xuân)", -179, 540, 2),
            (3, "Vạn Xuân", 541, 602, 3),
            (4, "Đô hộ Tùy - Đường", 603, 904, 4),
            (5, "Giành quyền tự chủ", 905, 1000, 5),
            (6, "Tiền Lê - Lý", 1001, 1225, 6),
            (7, "Nhà Trần - Hồ", 1226, 1407, 7),
            (8, "Kháng chiến chống Minh và Lê sơ", 1407, 1527, 8),
            (9, "Nam Bắc triều - Trịnh Nguyễn phân tranh", 1527, 1788, 9),
            (10, "Tây Sơn - Nhà Nguyễn (trước 1858)", 1771, 1858, 10),
            (11, "Chống thực dân Pháp", 1858, 1945, 11),
            (12, "Việt Nam hiện đại", 1945, 2025, 12),
        ]
        rows = default_periods
        csv_path = (seeds_dir / "periods.csv") if seeds_dir else None
        if csv_path and csv_path.exists():
            loaded_rows = []
            with open(csv_path, encoding="utf-8", newline="") as f:
                for rec in csv.DictReader(f):
                    loaded_rows.append((
                        int(rec["id"]),
                        rec["name"].strip(),
                        int(rec["start_year"]),
                        int(rec["end_year"]),
                        int(rec["sort_order"]),
                    ))
            if loaded_rows:
                rows = loaded_rows

        with self.db.transaction():
            for pid, name, sy, ey, so in rows:
                self.db.execute(
                    "insert into app.periods(id, name, start_year, end_year, sort_order) "
                    "values (%s, %s, %s, %s, %s) on conflict (id) do update set "
                    "name = excluded.name, start_year = excluded.start_year, "
                    "end_year = excluded.end_year, sort_order = excluded.sort_order",
                    (pid, name, sy, ey, so),
                )
        return len(rows)

    def is_file_unchanged(self, file_hash: str) -> bool:
        row = self.db.fetchone(
            "select id from raw.pdf_documents where file_hash = %s and status = 'completed'",
            (file_hash,),
        )
        return row is not None

    def mark_file_failed(self, file_path: str, file_name: str, file_hash: str | None, error_msg: str) -> None:
        """Ghi nhận trạng thái failed + tăng retry_count để hỗ trợ --retry-failed."""
        with self.db.transaction():
            row = self.db.fetchone("select id, retry_count from raw.pdf_documents where file_path = %s", (file_path,))
            if row is not None:
                self.db.execute(
                    "update raw.pdf_documents set status = 'failed', retry_count = retry_count + 1, "
                    "last_error = %s, last_processed_at = now() where id = %s",
                    (error_msg[:1000], row[0]),
                )
            else:
                fallback_hash = file_hash or f"failed:{file_name}:{abs(hash(file_path))}"
                self.db.execute(
                    "insert into raw.pdf_documents(file_name, file_path, file_hash, adapter_name, status, retry_count, last_error) "
                    "values (%s, %s, %s, 'unknown', 'failed', 1, %s) on conflict (file_hash) do update set "
                    "status = 'failed', retry_count = raw.pdf_documents.retry_count + 1, last_error = excluded.last_error",
                    (file_name, file_path, fallback_hash, error_msg[:1000]),
                )

    def get_failed_file_paths(self) -> list[str]:
        rows = self.db.fetchall("select file_path from raw.pdf_documents where status = 'failed'")
        return [str(r[0]) for r in rows]

    def _record_conflict(
        self,
        entity_type: str,
        entity_key: str,
        field_name: str,
        existing_val: str,
        incoming_val: str,
        existing_source_id: int | None,
        incoming_source_id: int,
        printed_page: int | None,
        file_page: int | None,
        note: str,
    ) -> None:
        self.db.execute(
            "insert into app.extraction_conflicts("
            "entity_type, entity_key, field_name, existing_value, incoming_value, "
            "existing_source_id, incoming_source_id, printed_page, file_page, status, note) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'needs_review', %s)",
            (
                _clip(entity_type, 28), _clip(entity_key, 115), _clip(field_name, 55), existing_val, incoming_val,
                existing_source_id, incoming_source_id, printed_page, file_page, note,
            ),
        )

    def _upsert_source(self, bundle: TransformedBundle) -> Tuple[int, bool]:
        """Tạo hoặc cập nhật nguồn theo file_path/file_hash (không gộp 2 PDF khác nhau trùng title)."""
        meta = bundle.document.metadata
        existing_doc = self.db.fetchone(
            "select source_id from raw.pdf_documents where file_hash = %s or file_path = %s limit 1",
            (meta.file_hash, meta.file_path),
        )
        if existing_doc is not None and existing_doc[0] is not None:
            source_id = int(existing_doc[0])
            self.db.execute(
                "update app.sources set title = %s, "
                "authors = coalesce(authors, %s), publisher = coalesce(publisher, %s), "
                "edition = coalesce(edition, %s), published_year = coalesce(published_year, %s), "
                "url = coalesce(url, %s), file_hash = %s, processing_status = 'completed' "
                "where id = %s",
                (meta.title, meta.authors, meta.publisher, meta.edition, meta.published_year, meta.url, meta.file_hash, source_id),
            )
            return source_id, True

        existing_src = self.db.fetchone("select id from app.sources where file_hash = %s", (meta.file_hash,))
        if existing_src is not None:
            return int(existing_src[0]), True

        self.db.execute(
            "insert into app.sources(title, authors, publisher, edition, published_year, url, file_hash, processing_status) "
            "values (%s, %s, %s, %s, %s, %s, %s, 'completed')",
            (meta.title, meta.authors, meta.publisher, meta.edition, meta.published_year, meta.url, meta.file_hash),
        )
        row = self.db.fetchone("select id from app.sources where file_hash = %s", (meta.file_hash,))
        assert row is not None
        return int(row[0]), False

    def _cleanup_stale_source_data(self, source_id: int) -> None:
        """Dọn dữ liệu chưa verified của source_id khi nạp lại file đã sửa; giữ nguyên mọi bản ghi verified."""
        self.db.execute(
            "delete from app.event_timelines where source_id = %s and coalesce(verification_status, 'needs_review') != 'verified'",
            (source_id,),
        )
        self.db.execute(
            "delete from app.event_version_sources where source_id = %s and verified = false",
            (source_id,),
        )
        self.db.execute(
            "delete from app.figure_sources where source_id = %s and coalesce(verification_status, 'needs_review') != 'verified'",
            (source_id,),
        )
        self.db.execute(
            "delete from app.dynasty_sources where source_id = %s and coalesce(verification_status, 'needs_review') != 'verified'",
            (source_id,),
        )
        self.db.execute(
            "delete from app.place_sources where source_id = %s and coalesce(verification_status, 'needs_review') != 'verified'",
            (source_id,),
        )
        self.db.execute(
            "delete from app.figure_aliases where source_id = %s and verification_status != 'verified'",
            (source_id,),
        )
        self.db.execute(
            "delete from app.event_aliases where source_id = %s and verification_status != 'verified'",
            (source_id,),
        )
        self.db.execute(
            "delete from app.event_versions where status = 'draft' and coalesce(verification_status, 'needs_review') != 'verified' "
            "and id not in (select event_version_id from app.event_version_sources)"
        )
        self.db.execute(
            "delete from app.events where id not in (select event_id from app.event_versions)"
        )
        self.db.execute(
            "delete from app.figures where coalesce(verification_status, 'needs_review') != 'verified' "
            "and id not in (select figure_id from app.figure_sources) "
            "and id not in (select figure_id from app.event_version_figures)"
        )
        self.db.execute(
            "delete from app.dynasties where coalesce(verification_status, 'needs_review') != 'verified' "
            "and id not in (select dynasty_id from app.dynasty_sources) "
            "and id not in (select dynasty_id from app.event_version_dynasties)"
        )
        self.db.execute(
            "delete from app.places where coalesce(verification_status, 'needs_review') != 'verified' "
            "and id not in (select place_id from app.place_sources) "
            "and id not in (select place_id from app.event_version_places)"
        )

    def _upsert_pdf_document(self, bundle: TransformedBundle, source_id: int) -> int:
        doc = bundle.document
        meta = doc.metadata
        existing = self.db.fetchone("select id from raw.pdf_documents where file_hash = %s", (meta.file_hash,))
        if existing is None:
            existing = self.db.fetchone("select id from raw.pdf_documents where file_path = %s", (meta.file_path,))

        if existing is not None:
            doc_id = int(existing[0])
            self.db.execute(
                "update raw.pdf_documents set file_name=%s, file_path=%s, file_hash=%s, file_size=%s, "
                "source_id=%s, title=%s, authors=%s, publisher=%s, published_year=%s, "
                "page_count=%s, adapter_name=%s, status='completed', last_error=null, last_processed_at=now() "
                "where id=%s",
                (
                    meta.file_name, meta.file_path, meta.file_hash, meta.file_size, source_id,
                    meta.title, meta.authors, meta.publisher, meta.published_year,
                    meta.page_count, doc.adapter_name, doc_id,
                ),
            )
            return doc_id

        self.db.execute(
            "insert into raw.pdf_documents(file_name, file_path, file_hash, file_size, source_id, "
            "title, authors, publisher, published_year, page_count, adapter_name, status) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'completed')",
            (
                meta.file_name, meta.file_path, meta.file_hash, meta.file_size, source_id,
                meta.title, meta.authors, meta.publisher, meta.published_year,
                meta.page_count, doc.adapter_name,
            ),
        )
        row = self.db.fetchone("select id from raw.pdf_documents where file_hash = %s", (meta.file_hash,))
        assert row is not None
        return int(row[0])

    def _upsert_figure(self, fig: ExtractedFigure, source_id: int) -> int:
        bio_text = " ".join(fig.biography_snippets) if fig.biography_snippets else None
        aliases_text = "; ".join(fig.aliases) if fig.aliases else None
        titles_text = "; ".join(fig.titles_positions) if fig.titles_positions else None

        existing = self.db.fetchone(
            "select id, birth_year, death_year, biography, verification_status from app.figures where name = %s",
            (fig.name,),
        )
        if existing is None:
            self.db.execute(
                "insert into app.figures("
                "name, birth_name, courtesy_name, aliases, birth_year, death_year, hometown, "
                "biography, titles_positions, dynasty_or_period, verification_status) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'needs_review')",
                (
                    _clip(fig.name, 145), _clip(fig.birth_name, 145), _clip(fig.courtesy_name, 145), aliases_text,
                    fig.birth_year, fig.death_year, _clip(fig.hometown, 195),
                    bio_text, titles_text, _clip(fig.dynasty_or_period, 195),
                ),
            )
            row = self.db.fetchone("select id from app.figures where name = %s", (fig.name,))
            assert row is not None
            fig_id = int(row[0])
        else:
            fig_id = int(existing[0])
            ex_birth, ex_death, ex_bio, ver_status = existing[1], existing[2], existing[3], existing[4]

            # Phát hiện mâu thuẫn năm sinh/năm mất giữa các tài liệu
            if ex_birth is not None and fig.birth_year is not None and ex_birth != fig.birth_year:
                self._record_conflict(
                    "figure", fig.name, "birth_year", str(ex_birth), str(fig.birth_year),
                    None, source_id, None, None, f"Mâu thuẫn năm sinh nhân vật {fig.name}",
                )
            if ex_death is not None and fig.death_year is not None and ex_death != fig.death_year:
                self._record_conflict(
                    "figure", fig.name, "death_year", str(ex_death), str(fig.death_year),
                    None, source_id, None, None, f"Mâu thuẫn năm mất nhân vật {fig.name}",
                )

            if ver_status != "verified":
                merged_bio = ex_bio or ""
                if bio_text and bio_text not in merged_bio:
                    merged_bio = f"{merged_bio}\n{bio_text}".strip()
                self.db.execute(
                    "update app.figures set "
                    "birth_name = coalesce(birth_name, %s), "
                    "courtesy_name = coalesce(courtesy_name, %s), "
                    "aliases = coalesce(aliases, %s), "
                    "birth_year = coalesce(birth_year, %s), "
                    "death_year = coalesce(death_year, %s), "
                    "hometown = coalesce(hometown, %s), "
                    "titles_positions = coalesce(titles_positions, %s), "
                    "dynasty_or_period = coalesce(dynasty_or_period, %s), "
                    "biography = %s "
                    "where id = %s",
                    (
                        _clip(fig.birth_name, 145), _clip(fig.courtesy_name, 145), aliases_text,
                        fig.birth_year, fig.death_year, _clip(fig.hometown, 195),
                        titles_text, _clip(fig.dynasty_or_period, 195), merged_bio or None, fig_id,
                    ),
                )

        for printed_page, file_page, quote in fig.citations:
            self.db.execute(
                "insert into app.figure_sources(figure_id, source_id, printed_page, file_page, quote_text, verification_status) "
                "values (%s, %s, %s, %s, %s, 'needs_review') on conflict do nothing",
                (fig_id, source_id, printed_page, file_page, quote),
            )
        for alias in fig.aliases:
            normalized = _normalize_alias(alias)
            if normalized and normalized != _normalize_alias(fig.name):
                self.db.execute(
                    "insert into app.figure_aliases "
                    "(figure_id, alias_name, normalized_name, source_id) "
                    "values (%s, %s, %s, %s) on conflict do nothing",
                    (fig_id, alias, normalized, source_id),
                )
        return fig_id

    def _upsert_dynasty(self, dyn: ExtractedDynasty, source_id: int) -> int:
        existing = self.db.fetchone(
            "select id, verification_status from app.dynasties where name = %s",
            (dyn.name,),
        )
        if existing is None:
            self.db.execute(
                "insert into app.dynasties(name, start_year, end_year, founder, capital, founding_context, ending_context) "
                "values (%s, %s, %s, %s, %s, %s, %s)",
                (
                    _clip(dyn.name, 145), dyn.start_year, dyn.end_year,
                    _clip(dyn.founder, 145), _clip(dyn.capital, 145),
                    dyn.founding_context, dyn.ending_context,
                ),
            )
            row = self.db.fetchone("select id from app.dynasties where name = %s", (_clip(dyn.name, 145),))
            assert row is not None
            dyn_id = int(row[0])
        else:
            dyn_id = int(existing[0])
            if existing[1] != "verified":
                self.db.execute(
                    "update app.dynasties set "
                    "start_year = coalesce(start_year, %s), end_year = coalesce(end_year, %s), "
                    "founder = coalesce(founder, %s), capital = coalesce(capital, %s), "
                    "founding_context = coalesce(founding_context, %s), "
                    "ending_context = coalesce(ending_context, %s) where id = %s",
                    (
                        dyn.start_year, dyn.end_year,
                        _clip(dyn.founder, 145), _clip(dyn.capital, 145),
                        dyn.founding_context, dyn.ending_context, dyn_id,
                    ),
                )

        for printed_page, file_page, quote in dyn.citations:
            self.db.execute(
                "insert into app.dynasty_sources(dynasty_id, source_id, printed_page, file_page, quote_text) "
                "values (%s, %s, %s, %s, %s) on conflict do nothing",
                (dyn_id, source_id, printed_page, file_page, quote),
            )
        return dyn_id

    def _upsert_place(self, plc: ExtractedPlace, source_id: int) -> int:
        desc = " ".join(plc.historical_descriptions) if plc.historical_descriptions else None
        existing = self.db.fetchone(
            "select id, verification_status from app.places where source_name = %s",
            (plc.name,),
        )
        if existing is None:
            self.db.execute(
                "insert into app.places(source_name, historical_description) values (%s, %s)",
                (plc.name, desc),
            )
            row = self.db.fetchone("select id from app.places where source_name = %s", (plc.name,))
            assert row is not None
            plc_id = int(row[0])
        else:
            plc_id = int(existing[0])
            if existing[1] != "verified" and desc:
                self.db.execute(
                    "update app.places set historical_description = coalesce(historical_description, %s) where id = %s",
                    (desc, plc_id),
                )

        for alias_name, name_type in plc.aliases:
            self.db.execute(
                "insert into app.place_names(place_id, name, name_type) values (%s, %s, %s) on conflict do nothing",
                (plc_id, alias_name, name_type),
            )

        for printed_page, file_page, quote in plc.citations:
            self.db.execute(
                "insert into app.place_sources(place_id, source_id, printed_page, file_page, quote_text) "
                "values (%s, %s, %s, %s, %s) on conflict do nothing",
                (plc_id, source_id, printed_page, file_page, quote),
            )
        return plc_id

    def load_bundle(self, bundle: TransformedBundle, report: ValidationReport) -> Tuple[int, int]:
        """Nạp toàn bộ trang thô, nhân vật, triều đại, địa danh, sự kiện & diễn biến trong 1 transaction."""
        loaded_count = 0
        skipped_count = bundle.records_skipped + report.rejected_count

        with self.db.transaction():
            source_id, is_reload = self._upsert_source(bundle)
            if is_reload:
                self._cleanup_stale_source_data(source_id)
            doc_id = self._upsert_pdf_document(bundle, source_id)

            self.db.execute("delete from raw.document_pages where document_id = %s", (doc_id,))
            for page in bundle.document.pages:
                tables_json = json.dumps([asdict(t) for t in page.tables], ensure_ascii=False) if page.tables else None
                self.db.execute(
                    "insert into raw.document_pages(document_id, file_page, printed_page, printed_page_label, "
                    "body, footnotes, tables_json) values (%s, %s, %s, %s, %s, %s, %s)",
                    (doc_id, page.file_page, page.printed_page, page.printed_page_label, page.body, page.footnotes, tables_json),
                )

            chapter_ranges = self._chapter_ranges_for_document(bundle)
            for passage in extract_source_passages(
                bundle.document, chapter_ranges=chapter_ranges
            ):
                self.db.execute(
                    "insert into raw.source_passages "
                    "(document_id, source_file_hash, file_page, printed_page, chapter_heading, "
                    "section_heading, passage_no, text, text_hash) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "on conflict (document_id, source_file_hash, file_page, passage_no, text_hash) "
                    "do update set printed_page = excluded.printed_page, "
                    "chapter_heading = excluded.chapter_heading, section_heading = excluded.section_heading",
                    (
                        doc_id, passage.source_file_hash, passage.file_page, passage.printed_page,
                        passage.chapter_heading, passage.section_heading, passage.passage_no,
                        passage.text, hashlib.sha256(passage.text.encode("utf-8")).hexdigest(),
                    ),
                )

            fig_ids_by_name: Dict[str, int] = {f.name: self._upsert_figure(f, source_id) for f in bundle.figures}
            dyn_ids_by_name: Dict[str, int] = {d.name: self._upsert_dynasty(d, source_id) for d in bundle.dynasties}
            plc_ids_by_name: Dict[str, int] = {p.name: self._upsert_place(p, source_id) for p in bundle.places}

            for ev in report.valid_events:
                target_code = ev.event_code
                has_conflict = bool(ev.uncertain_match_note)
                conflict_note = ev.uncertain_match_note

                # Kiểm tra sự kiện cùng start_year đã có trong CSDL để gộp hoặc đưa vào chờ duyệt
                existing_same_year = self.db.fetchall(
                    "select e.code, v.id, v.title, v.event_type "
                    "from app.event_versions v join app.events e on e.id = v.event_id "
                    "where v.start_year = %s",
                    (ev.start_year,),
                )
                uncertain_target: tuple[str, str, int | None] | None = None
                for ex_code, ex_vid, ex_title, ex_type in existing_same_year:
                    if ex_code == target_code:
                        break
                    ex_places = {
                        r[0] for r in self.db.fetchall(
                            "select p.source_name from app.event_version_places evp "
                            "join app.places p on p.id = evp.place_id where evp.event_version_id = %s",
                            (ex_vid,),
                        )
                    }
                    ex_figures = {
                        r[0] for r in self.db.fetchall(
                            "select f.name from app.event_version_figures evf "
                            "join app.figures f on f.id = evf.figure_id where evf.event_version_id = %s",
                            (ex_vid,),
                        )
                    }
                    match_kind = classify_event_match(
                        str(ex_title or ""), str(ex_type or ""), ex_places, ex_figures,
                        ev.title, ev.event_type, ev.place_names, ev.figure_names,
                    )
                    if match_kind == "merge":
                        target_code = str(ex_code)
                        uncertain_target = None
                        break
                    if match_kind == "uncertain" and uncertain_target is None:
                        src_row = self.db.fetchone(
                            "select source_id from app.event_version_sources where event_version_id = %s limit 1",
                            (ex_vid,),
                        )
                        uncertain_target = (str(ex_code), str(ex_title or ""), int(src_row[0]) if src_row else None)

                if uncertain_target is not None:
                    ex_code, ex_title, ex_src_id = uncertain_target
                    has_conflict = True
                    conflict_note = f"Nghi ngờ trùng sự kiện cùng năm với '{ex_title}' ({ex_code}); cần duyệt gộp."
                    self._record_conflict(
                        "event", target_code, "possible_duplicate",
                        ex_title, ev.title,
                        ex_src_id, source_id,
                        ev.citations[0].printed_page if ev.citations else None,
                        ev.citations[0].file_page if ev.citations else None,
                        conflict_note,
                    )
                elif ev.uncertain_match_note:
                    self._record_conflict(
                        "event", target_code, "possible_duplicate",
                        ev.uncertain_match_note, ev.title,
                        None, source_id,
                        ev.citations[0].printed_page if ev.citations else None,
                        ev.citations[0].file_page if ev.citations else None,
                        ev.uncertain_match_note,
                    )

                # Kiểm tra mâu thuẫn niên đại nếu cùng tiêu đề nhưng khác start_year từ nguồn khác
                conflict_row = self.db.fetchone(
                    "select v.start_year, s.source_id from app.event_versions v "
                    "left join app.event_version_sources s on s.event_version_id = v.id "
                    "where lower(v.title) = lower(%s) and v.start_year != %s limit 1",
                    (ev.title, ev.start_year),
                )
                if conflict_row is not None:
                    has_conflict = True
                    conflict_note = f"Mâu thuẫn năm ({conflict_row[0]} vs {ev.start_year}) giữa các tài liệu."
                    self._record_conflict(
                        "event", target_code, "start_year",
                        str(conflict_row[0]), str(ev.start_year),
                        conflict_row[1], source_id,
                        ev.citations[0].printed_page if ev.citations else None,
                        ev.citations[0].file_page if ev.citations else None,
                        conflict_note,
                    )

                self.db.execute("insert into app.events(code) values (%s) on conflict (code) do nothing", (target_code,))
                ev_row = self.db.fetchone("select id from app.events where code = %s", (target_code,))
                assert ev_row is not None
                event_id = int(ev_row[0])

                canonical_title = self.db.fetchone(
                    "select title from app.event_versions where event_id = %s and version_no = 1",
                    (event_id,),
                )
                if canonical_title is not None and _normalize_alias(str(canonical_title[0])) != _normalize_alias(ev.title):
                    self.db.execute(
                        "insert into app.event_aliases "
                        "(event_id, alias_name, normalized_name, source_id) "
                        "values (%s, %s, %s, %s) on conflict do nothing",
                        (event_id, ev.title, _normalize_alias(ev.title), source_id),
                    )

                ver_row = self.db.fetchone(
                    "select id, status, verification_status from app.event_versions where event_id = %s and version_no = 1",
                    (event_id,),
                )
                if ver_row is None:
                    self.db.execute(
                        "insert into app.event_versions("
                        "event_id, version_no, status, title, event_type, summary, content, location_text, "
                        "context, root_cause, direct_cause, objectives, forces, direct_result, "
                        "long_term_impact, historical_significance, historical_lessons, "
                        "start_year, start_month, start_day, end_year, end_month, end_day, "
                        "date_text, date_certainty, verification_status, has_conflict, conflict_note) "
                        "values (%s, 1, 'draft', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                        "%s, %s, %s, %s, %s, %s, %s, %s, 'needs_review', %s, %s)",
                        (
                            event_id, _clip(ev.title, 250), _clip(ev.event_type, 55), ev.summary, ev.content, ev.location_text,
                            ev.context, ev.root_cause, ev.direct_cause, ev.objectives, ev.forces,
                            ev.direct_result, ev.long_term_impact, ev.historical_significance, ev.historical_lessons,
                            ev.start_year, ev.start_month, ev.start_day, ev.end_year, ev.end_month, ev.end_day,
                            _clip(ev.date_text, 115), ev.date_certainty, bool(has_conflict), conflict_note,
                        ),
                    )
                    ver_row = self.db.fetchone(
                        "select id, status, verification_status from app.event_versions where event_id = %s and version_no = 1",
                        (event_id,),
                    )
                    assert ver_row is not None
                    version_id = int(ver_row[0])
                else:
                    version_id, ver_status, ver_check = int(ver_row[0]), str(ver_row[1]), str(ver_row[2] or "")
                    if ver_status != "draft" or ver_check == "verified":
                        skipped_count += 1
                        continue
                    self.db.execute(
                        "update app.event_versions set "
                        "event_type = coalesce(event_type, %s), "
                        "summary = case when length(%s) > length(coalesce(summary, '')) then %s else summary end, "
                        "content = case when length(%s) > length(coalesce(content, '')) then %s else content end, "
                        "location_text = coalesce(location_text, %s), "
                        "context = coalesce(context, %s), root_cause = coalesce(root_cause, %s), "
                        "direct_cause = coalesce(direct_cause, %s), objectives = coalesce(objectives, %s), "
                        "forces = coalesce(forces, %s), direct_result = coalesce(direct_result, %s), "
                        "long_term_impact = coalesce(long_term_impact, %s), "
                        "historical_significance = coalesce(historical_significance, %s), "
                        "historical_lessons = coalesce(historical_lessons, %s) "
                        "where id = %s and status = 'draft'",
                        (
                            ev.event_type, ev.summary, ev.summary, ev.content, ev.content, ev.location_text,
                            ev.context, ev.root_cause, ev.direct_cause, ev.objectives, ev.forces,
                            ev.direct_result, ev.long_term_impact, ev.historical_significance, ev.historical_lessons,
                            version_id,
                        ),
                    )

                # Nạp diễn biến theo mốc thời gian (app.event_timelines)
                for st in ev.timelines:
                    self.db.execute(
                        "insert into app.event_timelines("
                        "event_version_id, sequence_no, time_text, start_year, start_month, start_day, end_year, "
                        "location, details, raw_excerpt, normalized_summary, participants, key_actions, forces, "
                        "stage_result, source_id, printed_page, file_page, verification_status) "
                        "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'needs_review') "
                        "on conflict do nothing",
                        (
                            version_id, st.sequence_no, _clip(st.time_text, 145), st.start_year, st.start_month, st.start_day,
                            st.end_year, _clip(st.location, 250), st.details, st.raw_excerpt, st.normalized_summary,
                            ", ".join(st.participants) if st.participants else None,
                            st.key_actions, st.forces, st.stage_result,
                            source_id, st.printed_page, st.file_page,
                        ),
                    )

                for fname in ev.figure_names:
                    fid = fig_ids_by_name.get(fname)
                    if fid is not None:
                        self.db.execute(
                            "insert into app.event_version_figures(event_version_id, figure_id) values (%s, %s) on conflict do nothing",
                            (version_id, fid),
                        )

                for pname in ev.place_names:
                    pid = plc_ids_by_name.get(pname)
                    if pid is not None:
                        self.db.execute(
                            "insert into app.event_version_places(event_version_id, place_id) values (%s, %s) on conflict do nothing",
                            (version_id, pid),
                        )

                for dname in ev.dynasty_names:
                    did = dyn_ids_by_name.get(dname)
                    if did is not None:
                        self.db.execute(
                            "insert into app.event_version_dynasties(event_version_id, dynasty_id) values (%s, %s) on conflict do nothing",
                            (version_id, did),
                        )

                for cit in ev.citations:
                    source_quote = (cit.source_quote or "").strip()
                    passages = self.db.fetchall(
                        "select id,text from raw.source_passages "
                        "where document_id=%s and file_page=%s order by passage_no",
                        (doc_id, cit.file_page),
                    )
                    passage = next(
                        (row for row in passages if source_quote and source_quote in (row[1] or "")),
                        None,
                    )
                    if passage is not None:
                        self.db.execute(
                            "insert into app.event_version_sources"
                            "(event_version_id,source_id,printed_page,file_page,verified,passage_id,source_quote) "
                            "values (%s,%s,%s,%s,false,%s,%s) on conflict do nothing",
                            (version_id, source_id, cit.printed_page, cit.file_page, passage[0], source_quote),
                        )

                loaded_count += 1

        return loaded_count, skipped_count
