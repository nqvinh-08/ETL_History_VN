"""Kiểm thử toàn diện Historical Knowledge Database ETL trên PostgreSQL test database riêng (không phụ thuộc CSV/Seeds)."""
import json
import os
import shutil
from pathlib import Path
import tempfile
import unittest

import cairo
from psycopg.conninfo import conninfo_to_dict

from etl.config import ETLConfig
from etl.content import ContentDraftService
from etl.db import DatabaseClient
from etl.extract import ExtractedDocument, build_document_chunks
from etl.extract.adapters import AdapterRegistry
from etl.extract.base import DocumentMetadata, ExtractedPage
from etl.evidence import SourcePassage, load_source_passages
from etl.pipeline import run_etl
from etl.review import verify_event_version


def _get_pg_test_url() -> str | None:
    url = os.environ.get("TEST_DB_URL", "").strip()
    if not url:
        return None
    try:
        connection_info = conninfo_to_dict(url)
    except Exception as exc:
        raise RuntimeError("TEST_DB_URL is not valid PostgreSQL connection information.") from exc
    if (
        connection_info.get("dbname") != "su_viet"
        or connection_info.get("host") not in {"127.0.0.1", "localhost", "::1"}
        or str(connection_info.get("port") or "5432") == "5432"
    ):
        raise RuntimeError(
            "ETL integration tests require the isolated su_viet database on a local non-5432 port."
        )
    try:
        import psycopg
        with psycopg.connect(url, connect_timeout=2) as con:
            if con.execute("select current_database()").fetchone()[0] != "su_viet":
                raise RuntimeError("The ETL test database name did not match su_viet.")
        return url
    except psycopg.OperationalError:
        return None


def _require_fresh_pg_test_database(db_url: str) -> None:
    import psycopg
    with psycopg.connect(db_url) as con:
        existing_schemas = con.execute(
            "select schema_name from information_schema.schemata "
            "where schema_name in ('app','raw') order by schema_name"
        ).fetchall()
    if existing_schemas:
        raise RuntimeError(
            "ETL integration tests require a new disposable database; refusing to remove existing schemas."
        )


def create_pdf(path: Path, pages: list[list[str]], title: str = "", author: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    surface = cairo.PDFSurface(str(path), 595, 842)
    if title:
        surface.set_metadata(cairo.PDFMetadata.TITLE, title)
    if author:
        surface.set_metadata(cairo.PDFMetadata.AUTHOR, author)

    ctx = cairo.Context(surface)
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(11)

    for page_lines in pages:
        y = 50
        for line in page_lines:
            ctx.move_to(45, y)
            ctx.show_text(line)
            y += 20
        ctx.show_page()
    surface.finish()


class TestHistoricalKnowledgeETL(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pdf_dir = self.root / "data" / "pdf"
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        self.db_url = _get_pg_test_url() or ""
        self.project_root = Path(__file__).resolve().parent.parent
        shutil.copy(
            self.project_root / "dbt" / "seeds" / "chapters.csv",
            self.root / "chapters.csv",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _require_pg(self) -> None:
        if not self.db_url:
            self.skipTest("Bỏ qua test DB vì thiếu TEST_DB_URL hoặc PostgreSQL test server chưa chạy.")
        _require_fresh_pg_test_database(self.db_url)

    def _connect(self):
        import psycopg
        return psycopg.connect(self.db_url)

    def _config(self) -> ETLConfig:
        return ETLConfig(
            project_root=self.project_root,
            pdf_dir=self.pdf_dir,
            db_url=self.db_url,
            seeds_dir=self.root,
            output_dir=self.root / "output",
            log_dir=self.root / "logs",
        )

    def test_full_historical_knowledge_pipeline(self) -> None:
        self._require_pg()
        # Tài liệu 1: Sách nhiều chương, nhân vật, triều đại, địa danh đổi tên, sự kiện nhiều giai đoạn
        create_pdf(
            self.pdf_dir / "tap_1_bach_dang.pdf",
            title="Đại Việt Sử Ký - Tập 1",
            author="Viện Sử học",
            pages=[
                [
                    "CHƯƠNG I. NGÔ QUYỀN VÀ CHIẾN THẮNG BẠCH ĐẰNG",
                    "Tướng quân Ngô Quyền (897 - 944), quê ở Đường Lâm.",
                    "Năm 938, chiến thắng Bạch Đằng diễn ra tại sông Bạch Đằng.",
                    "Trước tình thế quân Nam Hán tiến vào, lực lượng thủy quân đóng cọc gỗ.",
                    "Kết quả đại phá quân xâm lược, mở ra thời kỳ độc lập tự chủ.",
                    "215",
                ],
                [
                    "CHƯƠNG II. NHÀ LÝ VÀ DỜI ĐÔ",
                    "Năm 939, Vua Ngô Quyền xưng vương và đóng đô ở Cổ Loa.",
                    "Nhà Lý (1009 - 1225) do Vua Lý Thái Tổ sáng lập, dời đô về Đại La nay là Hà Nội.",
                    "216",
                ],
            ],
        )

        # Tài liệu 2: Bảng niên biểu + cùng nhắc nhân vật Ngô Quyền và sự kiện Bạch Đằng + có mâu thuẫn năm sinh
        create_pdf(
            self.pdf_dir / "nien_bieu_bo_sung.pdf",
            title="Niên biểu Lịch sử Tổng hợp",
            pages=[
                [
                    "Năm          Sự kiện lịch sử                        Địa điểm",
                    "năm 1288     Chiến thắng Bạch Đằng chống quân Nguyên   sông Bạch Đằng",
                    "năm 1945     Chủ tịch Hồ Chí Minh đọc Tuyên ngôn Độc lập   Hà Nội",
                ],
                [
                    "Tướng quân Ngô Quyền sinh năm 898 trong một dòng họ hào trưởng tại Đường Lâm.",
                ],
            ],
        )

        # Tài liệu 3: File lỗi 0 bytes để kiểm tra cô lập lỗi & retry
        bad_pdf = self.pdf_dir / "tai_lieu_loi.pdf"
        bad_pdf.write_bytes(b"")

        # --- LẦN CHẠY 1 ---
        res1 = run_etl(self._config())
        self.assertEqual(res1["total_files"], 3)
        self.assertEqual(res1["processed_files"], 2)
        self.assertEqual(res1["failed_files"], 1)

        con = self._connect()

        # 1. Kiểm tra nhân vật Ngô Quyền có hồ sơ đầy đủ, gộp từ 2 tài liệu nhưng KHÔNG trùng
        ngo_quyen = con.execute(
            "select id, birth_year, death_year, hometown, titles_positions from app.figures where name = 'Ngô Quyền'"
        ).fetchone()
        self.assertIsNotNone(ngo_quyen)
        self.assertIn(ngo_quyen[1], (897, 898))
        self.assertEqual(ngo_quyen[2], 944)
        self.assertEqual(ngo_quyen[3], "Đường Lâm")
        self.assertIn("Tướng quân", ngo_quyen[4])

        # Kiểm tra Ngô Quyền có trích dẫn từ cả 2 nguồn
        nq_sources = con.execute(
            "select count(distinct source_id) from app.figure_sources where figure_id = %s", (ngo_quyen[0],)
        ).fetchone()[0]
        self.assertEqual(nq_sources, 2)

        # Kiểm tra phát hiện mâu thuẫn năm sinh (897 vs 898) được ghi vào app.extraction_conflicts
        conflicts = con.execute(
            "select entity_type, entity_key, field_name, existing_value, incoming_value "
            "from app.extraction_conflicts where entity_key = 'Ngô Quyền'"
        ).fetchall()
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(set(conflicts[0][3:]), {"897", "898"})

        # 2. Kiểm tra sự kiện Bạch Đằng năm 938 có phân loại, bối cảnh, kết quả, và nhiều mốc diễn biến (timelines)
        ev_938 = con.execute(
            "select v.id, v.event_type, v.forces, v.direct_result, v.long_term_impact "
            "from app.event_versions v where v.start_year = 938"
        ).fetchone()
        self.assertIsNotNone(ev_938)
        self.assertIn(ev_938[1], ("trận đánh", "kháng chiến"))
        self.assertIsNotNone(ev_938[2])
        self.assertIsNotNone(ev_938[3])
        self.assertIsNotNone(ev_938[4])

        timeline_cnt = con.execute(
            "select count(*) from app.event_timelines where event_version_id = %s", (ev_938[0],)
        ).fetchone()[0]
        self.assertGreaterEqual(timeline_cnt, 3)

        # 3. Kiểm tra 1 nhân vật (Ngô Quyền) tham gia nhiều sự kiện (938 và 939)
        nq_events = con.execute(
            "select count(*) from app.event_version_figures where figure_id = %s", (ngo_quyen[0],)
        ).fetchone()[0]
        self.assertGreaterEqual(nq_events, 2)

        # Bằng chứng body được lưu theo trang, không gộp hai PDF trùng tiêu đề.
        passage_rows = con.execute(
            "select count(*), count(distinct document_id) from raw.source_passages"
        ).fetchone()
        self.assertGreater(passage_rows[0], 0)
        self.assertEqual(passage_rows[1], 2)

        evidence_row = con.execute(
            "select id, document_id, source_file_hash, file_page, printed_page, chapter_heading, "
            "section_heading, passage_no, text from raw.source_passages where text like '%Năm 938%' limit 1"
        ).fetchone()
        self.assertIsNotNone(evidence_row)
        passage = SourcePassage(*evidence_row)

        class StubGenerator:
            provider = "offline-test"
            model = "test-model"

            def __init__(self) -> None:
                self.calls = 0

            def generate_json(self, _prompt: str, _target_type: str) -> dict:
                self.calls += 1
                return {
                    "start_year": 938,
                    "end_year": None,
                    "period_text": None,
                    "date_text": "Năm 938",
                    "sections": {
                        "context": [{
                            "text": "Nguồn ghi sự kiện vào năm 938.",
                            "citations": [{"evidence_id": passage.id, "quote": "Năm 938"}],
                        }],
                        "causes": [],
                        "developments": [],
                        "results": [],
                        "significance": [],
                    },
                }

        draft_db = DatabaseClient(self.db_url, self.project_root / "sql" / "init.sql")
        generator = StubGenerator()
        loaded_passages = load_source_passages(draft_db)
        self.assertGreaterEqual(len(loaded_passages), passage_rows[0])
        self.assertTrue(any(item.source_title for item in loaded_passages))
        drafts = ContentDraftService(draft_db, generator)
        draft_id = drafts.generate_and_store(
            "event", "EV_TEST_STAGE4", "Sự kiện kiểm tra", passage.chapter_heading, [passage]
        )
        self.assertEqual(
            drafts.generate_and_store(
                "event", "EV_TEST_STAGE4", "Sự kiện kiểm tra", passage.chapter_heading, [passage]
            ),
            draft_id,
        )
        self.assertEqual(generator.calls, 1)
        draft_status = draft_db.fetchone(
            "select status, content_json from app.content_drafts where id = %s", (draft_id,)
        )
        self.assertEqual(draft_status[0], "needs_review")
        self.assertNotIn("citations", json.dumps(draft_status[1], ensure_ascii=False))
        citation = draft_db.fetchone(
            "select evidence_id, start_char, end_char "
            "from app.content_draft_claim_sources cs "
            "join app.content_draft_claims c on c.id = cs.claim_id "
            "where c.draft_id = %s",
            (draft_id,),
        )
        self.assertEqual(citation[0], passage.id)
        self.assertEqual(passage.text[citation[1]:citation[2]], "Năm 938")
        draft_db.close()

        # 4. Kiểm tra triều đại Nhà Lý (1009 - 1225) và địa danh đổi tên Đại La -> Hà Nội
        nha_ly = con.execute(
            "select start_year, end_year, capital from app.dynasties where name = 'Nhà Lý'"
        ).fetchone()
        self.assertIsNotNone(nha_ly)
        self.assertEqual(nha_ly[:2], (1009, 1225))

        place_alias = con.execute(
            "select p.source_name, pn.name, pn.name_type "
            "from app.place_names pn join app.places p on p.id = pn.place_id "
            "where p.source_name = 'Đại La'"
        ).fetchone()
        self.assertIsNotNone(place_alias)
        self.assertEqual(place_alias[1:], ("Hà Nội", "current"))
        con.close()

        # --- LẦN CHẠY 2: Sửa file lỗi và chạy --retry-failed ---
        create_pdf(
            bad_pdf,
            title="Tài liệu đã khôi phục",
            pages=[["Năm 1428, Vua Lê Lợi lên ngôi lập ra nhà Hậu Lê tại Thăng Long."]],
        )
        res_retry = run_etl(self._config(), retry_failed=True)
        self.assertEqual(res_retry["total_files"], 1)
        self.assertEqual(res_retry["processed_files"], 1)
        self.assertEqual(res_retry["failed_files"], 0)

        # --- LẦN CHẠY 3: Chạy lại bình thường -> bỏ qua tất cả do checksum không đổi ---
        res3 = run_etl(self._config())
        self.assertEqual(res3["skipped_files"], 3)
        self.assertEqual(res3["processed_files"], 0)

    def test_manual_review_publishes_only_page_backed_event(self) -> None:
        self._require_pg()
        create_pdf(
            self.pdf_dir / "review_event.pdf",
            title="Nguồn kiểm tra duyệt",
            pages=[["Năm 938, chiến thắng Bạch Đằng diễn ra tại sông Bạch Đằng."]],
        )
        result = run_etl(self._config())
        self.assertEqual(result["failed_files"], 0)

        with self._connect() as con:
            version_id = con.execute(
                "select id from app.event_versions where start_year = 938"
            ).fetchone()[0]

        db = DatabaseClient(self.db_url, self.project_root / "sql" / "init.sql")
        verify_event_version(db, version_id)
        published = db.fetchone(
            "select status, verification_status from app.event_versions where id = %s",
            (version_id,),
        )
        citations_verified = db.fetchone(
            "select bool_and(verified) from app.event_version_sources where event_version_id = %s",
            (version_id,),
        )
        migrations_applied = db.fetchone("select count(*) from raw.schema_migrations")
        db.close()
        self.assertEqual(published, ("published", "verified"))
        self.assertEqual(citations_verified, (True,))
        self.assertEqual(migrations_applied, (6,))

    def test_extract_chunking_by_chapter_reign_limits_and_overlap(self) -> None:
        # Tạo 1 chương dài (~4.200 từ) và 2 mục đời vua để kiểm tra chia chunk 1.500-2.500 từ + overlap
        long_sentence = (
            "Năm 1010, Vua Lý Thái Tổ ban Chiếu dời đô từ Hoa Lư ra thành Đại La và đổi tên thành Thăng Long "
            "nhằm mở mang cơ nghiệp lâu dài cho muôn đời con cháu."
        )  # 32 từ
        # 135 câu * 32 từ = ~4.320 từ -> sẽ tách thành 2-3 chunks trong khoảng 1.500-2.500 từ + overlap
        chap1_sentences = [f"CHƯƠNG I. NHÀ LÝ DỰNG NƯỚC"] + [
            f"Đoạn {i}: {long_sentence}" for i in range(1, 136)
        ]
        # Chia đều qua 3 trang
        p1_raw = "\n".join(chap1_sentences[:46])
        p2_raw = "\n".join(chap1_sentences[46:91])
        p3_raw = "\n".join(chap1_sentences[91:])

        p4_raw = (
            "Đời vua Lý Thái Tông (1028 - 1054)\n"
            "Năm 1042, Vua Lý Thái Tông ban hành bộ luật Hình thư đầu tiên của nước Đại Cồ Việt.\n"
            "Đời vua Lý Thánh Tông (1054 - 1072)\n"
            "Năm 1054, Vua Lý Thánh Tông đặt quốc hiệu là Đại Việt."
        )

        pages = [
            ExtractedPage(file_page=1, printed_page=10, printed_page_label="10", body=" ".join(p1_raw.splitlines()), raw_text=p1_raw),
            ExtractedPage(file_page=2, printed_page=11, printed_page_label="11", body=" ".join(p2_raw.splitlines()), raw_text=p2_raw),
            ExtractedPage(file_page=3, printed_page=12, printed_page_label="12", body=" ".join(p3_raw.splitlines()), raw_text=p3_raw),
            ExtractedPage(file_page=4, printed_page=13, printed_page_label="13", body=" ".join(p4_raw.splitlines()), raw_text=p4_raw),
        ]

        chunks = build_document_chunks(pages, min_words=1500, max_words=2500, overlap_words=200)

        # Chương I phải được tách thành nhiều chunks (tất cả <= 2500 từ) và 2 đời vua ở trang 4 là 2 chunks riêng
        chap1_chunks = [
            c for c in chunks
            if c.section_heading == "CHƯƠNG I. NHÀ LÝ DỰNG NƯỚC" and c.reign_or_dynasty is None
        ]
        reign_chunks = [c for c in chunks if c.reign_or_dynasty is not None]

        self.assertGreaterEqual(len(chap1_chunks), 2)
        for ch in chap1_chunks[:-1]:
            self.assertGreaterEqual(ch.word_count, 1500)
            self.assertLessEqual(ch.word_count, 2500)
        self.assertLessEqual(chap1_chunks[-1].word_count, 2500)

        # Kiểm tra overlap giữa chunk liên tiếp trong cùng chương
        self.assertEqual(chap1_chunks[0].overlap_word_count, 0)
        self.assertGreater(chap1_chunks[1].overlap_word_count, 0)
        self.assertLessEqual(chap1_chunks[1].overlap_word_count, 250)
        # Câu đầu của chunk 2 phải xuất hiện ở cuối chunk 1
        first_sent_c2 = chap1_chunks[1].text.split(". ")[0]
        self.assertIn(first_sent_c2, chap1_chunks[0].text)

        # Kiểm tra tách theo đời vua trên cùng 1 trang
        self.assertEqual(len(reign_chunks), 2)
        self.assertEqual(reign_chunks[0].reign_or_dynasty, "Đời vua Lý Thái Tông (1028 - 1054)")
        self.assertEqual(reign_chunks[1].reign_or_dynasty, "Đời vua Lý Thánh Tông (1054 - 1072)")

        # Kiểm tra ánh xạ vị trí ký tự về đúng trang PDF gốc
        mid_offset = len(chap1_chunks[0].text) // 2
        fp, pp = chap1_chunks[0].locate_page(mid_offset)
        self.assertIn(fp, (1, 2))
        self.assertIn(pp, (10, 11))

    def test_01_double_space_prose_not_treated_as_table_or_dropped(self) -> None:
        raw_pages = [
            "\n".join([
                "CHƯƠNG I. KHÁNG CHIẾN CHỐNG QUÂN NAM HÁN",
                "Năm 938,  Ngô Quyền  chỉ huy  thủy quân  đóng cọc  trên sông Bạch Đằng.",
                "Quân giặc  thấy nước  triều lên  bèn kéo  thuyền chiến  vào cửa sông.",
                "Khi thủy triều  rút xuống,  quân ta  phản công  mạnh mẽ  đánh tan  địch.",
            ])
        ]
        meta = DocumentMetadata(
            file_name="prose.pdf", file_path="/tmp/prose.pdf",
            file_hash="h1", file_size=100, page_count=1, title="Prose Test",
        )
        reg = AdapterRegistry()
        adapter = reg.select_adapter(raw_pages, meta)
        pages = adapter.parse_pages(raw_pages, meta)
        self.assertEqual(adapter.name, "generic_history_book")
        self.assertEqual(len(pages[0].tables), 0)
        self.assertIn("Ngô Quyền chỉ huy thủy quân đóng cọc", pages[0].body)
        self.assertIn("Quân giặc thấy nước triều lên", pages[0].body)
        self.assertIn("Khi thủy triều rút xuống", pages[0].body)

    def test_02_missing_printed_page_is_null_and_per_page_ocr(self) -> None:
        # 2a. Không lấy số trang file làm số trang in khi thiếu (để NULL)
        raw_pages = ["Năm 938, Ngô Quyền đánh bại quân Nam Hán trên sông Bạch Đằng."]
        meta = DocumentMetadata(
            file_name="nopage.pdf", file_path="/tmp/nopage.pdf",
            file_hash="h2", file_size=100, page_count=1, title="No Printed Page",
        )
        adapter = AdapterRegistry().select_adapter(raw_pages, meta)
        pages = adapter.parse_pages(raw_pages, meta)
        self.assertIsNone(pages[0].printed_page)
        self.assertIsNone(pages[0].printed_page_label)

        # 2b. OCR theo từng trang đối với PDF lai (trang 1 có text, trang 2 rỗng/scan)
        from unittest.mock import patch
        from etl.extract import pdf_reader

        dummy_pdf = self.pdf_dir / "hybrid_scan.pdf"
        create_pdf(dummy_pdf, pages=[["Trang 1 có text sẵn."], [""]])
        ocr_calls = []

        def fake_ocr_page(_path: Path, page_num: int) -> str:
            ocr_calls.append(page_num)
            return f"Nội dung OCR trang {page_num}"

        with patch.object(pdf_reader, "_extract_pdftotext_pages", return_value=["Trang 1 có text sẵn.", ""]), \
             patch.object(pdf_reader, "_ocr_single_page", side_effect=fake_ocr_page):
            _, extracted_raw = pdf_reader.read_document_raw(dummy_pdf)

        self.assertEqual(ocr_calls, [2])
        self.assertEqual(extracted_raw[0], "Trang 1 có text sẵn.")
        self.assertEqual(extracted_raw[1], "Nội dung OCR trang 2")

    def test_03_quantities_and_page_ranges_not_parsed_as_years(self) -> None:
        from etl.transform.normalizer import parse_historical_dates

        self.assertEqual(parse_historical_dates("Huy động khoảng 10 - 15 vạn người tham gia."), [])
        self.assertEqual(parse_historical_dates("Xem thêm Đại Việt sử ký toàn thư, tr. 25-27."), [])
        self.assertEqual(parse_historical_dates("Tham khảo trang 12-18 và mục 3-4."), [])

        # Các khoảng năm hợp lệ vẫn phải nhận diện đúng
        d1 = parse_historical_dates("Cuộc kháng chiến chống Pháp (1945 - 1954).")
        self.assertEqual(len(d1), 1)
        self.assertEqual((d1[0].start_year, d1[0].end_year), (1945, 1954))

        d2 = parse_historical_dates("Năm 40 - 43, Hai Bà Trưng khởi nghĩa.")
        self.assertEqual(len(d2), 1)
        self.assertEqual((d2[0].start_year, d2[0].end_year), (40, 43))

        d3 = parse_historical_dates("Nước Âu Lạc tồn tại từ 179 - 111 TCN.")
        self.assertEqual(len(d3), 1)
        self.assertEqual((d3[0].start_year, d3[0].end_year), (-179, -111))

    def test_04_figure_attributes_isolation_title_dedup_and_vietnamese_accents(self) -> None:
        from etl.transform.ie_extractor import ExtractedFigure, extract_figures_from_sentence

        figures_map: dict[str, ExtractedFigure] = {}
        # 4a. Không gán năm sinh, năm mất, quê của người khác cho nhân vật
        s1 = "Tướng quân Ngô Quyền (897 - 944), quê ở Đường Lâm, đánh bại Tướng Lưu Hoằng Tháo."
        names1 = extract_figures_from_sentence(s1, 10, 1, figures_map)
        self.assertIn("Ngô Quyền", names1)
        self.assertIn("Lưu Hoằng Tháo", names1)
        self.assertEqual(figures_map["Ngô Quyền"].birth_year, 897)
        self.assertEqual(figures_map["Ngô Quyền"].death_year, 944)
        self.assertEqual(figures_map["Ngô Quyền"].hometown, "Đường Lâm")
        self.assertIsNone(figures_map["Lưu Hoằng Tháo"].birth_year)
        self.assertIsNone(figures_map["Lưu Hoằng Tháo"].death_year)
        self.assertIsNone(figures_map["Lưu Hoằng Tháo"].hometown)

        # 4b. Không tạo trùng "Vua Lê Đại Hành" với "Lê Đại Hành"
        s2 = "Vua Lê Đại Hành lên ngôi năm 980, sau đó Lê Đại Hành đánh bại quân Tống."
        extract_figures_from_sentence(s2, 12, 2, figures_map)
        self.assertIn("Lê Đại Hành", figures_map)
        self.assertNotIn("Vua Lê Đại Hành", figures_map)
        self.assertIn("Vua", figures_map["Lê Đại Hành"].titles_positions)

        # 4c. Nhận đúng tên có chữ hoa mang dấu tiếng Việt như "Trần Ích Tắc"
        s3 = "Quân ta đánh bại Tướng Trần Ích Tắc trong cuộc kháng chiến."
        names3 = extract_figures_from_sentence(s3, 15, 3, figures_map)
        self.assertIn("Trần Ích Tắc", names3)
        self.assertIn("Trần Ích Tắc", figures_map)

    def test_05_merge_variant_events_and_queue_uncertain_for_review(self) -> None:
        self._require_pg()
        # Hai tài liệu viết cùng 1 sự kiện (năm 938, Bạch Đằng, Ngô Quyền) theo 2 cách khác nhau -> phải gộp thành 1 event
        create_pdf(
            self.pdf_dir / "nguon_a.pdf",
            title="Sử ký A",
            pages=[[
                "Năm 938, chiến thắng Bạch Đằng diễn ra tại sông Bạch Đằng do Tướng quân Ngô Quyền chỉ huy.",
                "Năm 1426, nghĩa quân Lam Sơn thắng trận Tốt Động tại Tốt Động.",
            ]],
        )
        create_pdf(
            self.pdf_dir / "nguon_b.pdf",
            title="Sử ký B",
            pages=[[
                "Năm 938, trận đánh trên sông Bạch Đằng của Tướng quân Ngô Quyền đánh bại quân Nam Hán.",
                "Năm 1426, nghĩa quân Lam Sơn thắng lớn ở vùng đồng bằng tại Chúc Động.",
            ]],
        )

        res = run_etl(self._config())
        self.assertEqual(res["processed_files"], 2)

        con = self._connect()
        # 5a. Sự kiện năm 938 viết theo 2 cách phải được gộp thành 1 event với 2 nguồn trích dẫn
        ev_938_cnt = con.execute(
            "select count(*) from app.event_versions where start_year = 938"
        ).fetchone()[0]
        self.assertEqual(ev_938_cnt, 1)

        src_cnt = con.execute(
            "select count(distinct s.source_id) from app.event_version_sources s "
            "join app.event_versions v on v.id = s.event_version_id where v.start_year = 938"
        ).fetchone()[0]
        self.assertEqual(src_cnt, 2)
        alias_cnt = con.execute(
            "select count(*) from app.event_aliases a "
            "join app.events e on e.id = a.event_id where e.code = ("
            "select e2.code from app.events e2 join app.event_versions v2 on v2.event_id = e2.id "
            "where v2.start_year = 938 limit 1)"
        ).fetchone()[0]
        self.assertGreaterEqual(alias_cnt, 1)

        # 5b. Ca không chắc (cùng năm 1426, cùng loại trận đánh, nhưng khác địa danh Tốt Động vs Chúc Động) -> đưa vào chờ duyệt
        conflicts_1426 = con.execute(
            "select status, field_name from app.extraction_conflicts where entity_type = 'event' and field_name = 'possible_duplicate'"
        ).fetchall()
        self.assertGreaterEqual(len(conflicts_1426), 1)
        self.assertEqual(conflicts_1426[0][0], "needs_review")
        con.close()

    def test_06_reload_modified_file_cleans_stale_preserves_verified_and_separates_duplicate_titles(self) -> None:
        self._require_pg()
        # 6a. Hai PDF khác nhau nhưng trùng tiêu đề không bị gộp nguồn
        pdf_a = self.pdf_dir / "tap_trung_1.pdf"
        pdf_b = self.pdf_dir / "tap_trung_2.pdf"
        create_pdf(pdf_a, title="Lịch sử Việt Nam", pages=[["Năm 938, chiến thắng Bạch Đằng diễn ra tại sông Bạch Đằng."]])
        create_pdf(pdf_b, title="Lịch sử Việt Nam", pages=[["Năm 1010, Vua Lý Thái Tổ dời đô về Thăng Long."]])

        res1 = run_etl(self._config())
        self.assertEqual(res1["processed_files"], 2)

        con = self._connect()
        src_count = con.execute("select count(*) from app.sources where title = 'Lịch sử Việt Nam'").fetchone()[0]
        self.assertEqual(src_count, 2)

        # Đánh dấu sự kiện năm 938 là verified và sự kiện năm 939 (sắp tạo) ở file sửa
        # Thêm 1 sự kiện tạm (năm 1111) vào pdf_a, chạy lại, rồi sửa pdf_a xóa năm 1111 và giữ năm 938 (đã verified)
        con.execute("update app.event_versions set verification_status = 'verified', status = 'published' where start_year = 938")
        con.commit()
        con.close()

        # Sửa pdf_a: thêm sự kiện 1111 (chưa verified)
        create_pdf(
            pdf_a,
            title="Lịch sử Việt Nam",
            pages=[[
                "Năm 938, chiến thắng Bạch Đằng bị viết khác đi trong bản sửa.",
                "Năm 1111, khởi nghĩa tạm thời ở bản cũ tại Cổ Loa.",
            ]],
        )
        run_etl(self._config())

        con = self._connect()
        # Bản ghi verified năm 938 KHÔNG bị ghi đè nội dung cũ
        row_938 = con.execute("select summary, status, verification_status from app.event_versions where start_year = 938").fetchone()
        self.assertIsNotNone(row_938)
        self.assertEqual(row_938[1], "published")
        self.assertEqual(row_938[2], "verified")
        self.assertNotIn("bị viết khác đi", row_938[0])
        self.assertEqual(con.execute("select count(*) from app.event_versions where start_year = 1111").fetchone()[0], 1)
        con.close()

        # Sửa pdf_a lần nữa: xóa sự kiện 1111 -> nạp lại phải dọn sạch sự kiện 1111 cũ (không để sót)
        create_pdf(
            pdf_a,
            title="Lịch sử Việt Nam",
            pages=[["Năm 938, chiến thắng Bạch Đằng diễn ra tại sông Bạch Đằng."]],
        )
        run_etl(self._config())

        con = self._connect()
        self.assertEqual(con.execute("select count(*) from app.event_versions where start_year = 1111").fetchone()[0], 0)
        # Nguồn của pdf_a và pdf_b vẫn tách biệt (tổng 2 nguồn)
        self.assertEqual(con.execute("select count(*) from app.sources where title = 'Lịch sử Việt Nam'").fetchone()[0], 2)
        con.close()

    def test_07_periods_seeded_by_python_and_publish_disabled(self) -> None:
        from ingestion import publish
        self._require_pg()

        create_pdf(
            self.pdf_dir / "periods_check.pdf",
            title="Kiểm tra Periods",
            pages=[["Năm 938, Ngô Quyền đại phá quân Nam Hán trên sông Bạch Đằng."]],
        )
        run_etl(self._config())
        con = self._connect()
        cnt = con.execute("select count(*) from app.periods").fetchone()[0]
        self.assertEqual(cnt, 12)
        con.close()
        self.assertEqual(publish.main(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
