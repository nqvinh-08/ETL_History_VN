"""Kiểm thử toàn diện Historical Knowledge Database ETL (không phụ thuộc CSV/Seeds)."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

import cairo

from etl.config import ETLConfig
from etl.pipeline import run_etl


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
        self.db_path = self.root / "hkdb_test.db"
        self.db_url = f"sqlite:///{self.db_path}"
        self.project_root = Path(__file__).resolve().parent.parent

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _config(self) -> ETLConfig:
        return ETLConfig(
            project_root=self.project_root,
            pdf_dir=self.pdf_dir,
            db_url=self.db_url,
            seeds_dir=self.root / "nonexistent_seeds",  # Chứng minh không phụ thuộc CSV/seeds
            output_dir=self.root / "output",
            log_dir=self.root / "logs",
        )

    def test_full_historical_knowledge_pipeline(self) -> None:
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

        con = sqlite3.connect(self.db_path)

        # 1. Kiểm tra nhân vật Ngô Quyền có hồ sơ đầy đủ, gộp từ 2 tài liệu nhưng KHÔNG trùng
        ngo_quyen = con.execute(
            "select id, birth_year, death_year, hometown, titles_positions from app_figures where name = 'Ngô Quyền'"
        ).fetchone()
        self.assertIsNotNone(ngo_quyen)
        self.assertIn(ngo_quyen[1], (897, 898))
        self.assertEqual(ngo_quyen[2], 944)
        self.assertEqual(ngo_quyen[3], "Đường Lâm")
        self.assertIn("Tướng quân", ngo_quyen[4])

        # Kiểm tra Ngô Quyền có trích dẫn từ cả 2 nguồn
        nq_sources = con.execute(
            "select count(distinct source_id) from app_figure_sources where figure_id = ?", (ngo_quyen[0],)
        ).fetchone()[0]
        self.assertEqual(nq_sources, 2)

        # Kiểm tra phát hiện mâu thuẫn năm sinh (897 vs 898) được ghi vào app_extraction_conflicts
        conflicts = con.execute(
            "select entity_type, entity_key, field_name, existing_value, incoming_value "
            "from app_extraction_conflicts where entity_key = 'Ngô Quyền'"
        ).fetchall()
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(set(conflicts[0][3:]), {"897", "898"})

        # 2. Kiểm tra sự kiện Bạch Đằng năm 938 có phân loại, bối cảnh, kết quả, và nhiều mốc diễn biến (timelines)
        ev_938 = con.execute(
            "select v.id, v.event_type, v.forces, v.direct_result, v.long_term_impact "
            "from app_event_versions v where v.start_year = 938"
        ).fetchone()
        self.assertIsNotNone(ev_938)
        self.assertIn(ev_938[1], ("trận đánh", "kháng chiến"))
        self.assertIsNotNone(ev_938[2])
        self.assertIsNotNone(ev_938[3])
        self.assertIsNotNone(ev_938[4])

        timeline_cnt = con.execute(
            "select count(*) from app_event_timelines where event_version_id = ?", (ev_938[0],)
        ).fetchone()[0]
        self.assertGreaterEqual(timeline_cnt, 3)

        # 3. Kiểm tra 1 nhân vật (Ngô Quyền) tham gia nhiều sự kiện (938 và 939)
        nq_events = con.execute(
            "select count(*) from app_event_version_figures where figure_id = ?", (ngo_quyen[0],)
        ).fetchone()[0]
        self.assertGreaterEqual(nq_events, 2)

        # 4. Kiểm tra triều đại Nhà Lý (1009 - 1225) và địa danh đổi tên Đại La -> Hà Nội
        nha_ly = con.execute(
            "select start_year, end_year, capital from app_dynasties where name = 'Nhà Lý'"
        ).fetchone()
        self.assertIsNotNone(nha_ly)
        self.assertEqual(nha_ly[:2], (1009, 1225))

        place_alias = con.execute(
            "select p.source_name, pn.name, pn.name_type "
            "from app_place_names pn join app_places p on p.id = pn.place_id "
            "where p.source_name = 'Đại La'"
        ).fetchone()
        self.assertIsNotNone(place_alias)
        self.assertEqual(place_alias[1:], ("Hà Nội", "current"))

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

        con.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
