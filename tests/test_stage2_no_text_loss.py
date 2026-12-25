"""Tests tái hiện lỗi Giai đoạn 2: Không mất văn bản (layout table, font corruption, câu <20 / >800, log nội dung bị loại)."""
import logging
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cairo

from etl.extract import extract_pdf_document, pdf_reader
from etl.transform.classifier import transform_document
from etl.transform.normalizer import split_sentences


def _create_layout_pdf(path: Path) -> None:
    """Tạo PDF có cả văn xuôi khoảng trắng đôi lẫn bảng 2 cột căn tọa độ rõ ràng."""
    path.parent.mkdir(parents=True, exist_ok=True)
    surface = cairo.PDFSurface(str(path), 595, 842)
    ctx = cairo.Context(surface)
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(11)

    # Đoạn văn xuôi có khoảng trắng đôi
    ctx.move_to(45, 60)
    ctx.show_text("Năm 938,  Ngô Quyền  đánh bại  quân Nam Hán  tại sông Bạch Đằng.")
    ctx.move_to(45, 80)
    ctx.show_text("Chiến thắng  này  mở ra  thời kỳ  độc lập  tự chủ  lâu dài.")

    # Bảng 2 cột căn tọa độ X rõ ràng (x=45 và x=220)
    rows = [
        ("Năm", "Sự kiện lịch sử"),
        ("938", "Chiến thắng Bạch Đằng"),
        ("1010", "Lý Thái Tổ dời đô về Thăng Long"),
    ]
    y = 140
    for col1, col2 in rows:
        ctx.move_to(45, y)
        ctx.show_text(col1)
        ctx.move_to(220, y)
        ctx.show_text(col2)
        y += 22

    ctx.show_page()
    surface.finish()


class TestStage2NoTextLoss(unittest.TestCase):
    def test_bbox_layout_detects_real_table_and_preserves_prose(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "layout_sample.pdf"
            _create_layout_pdf(pdf_path)

            doc = extract_pdf_document(pdf_path)
            self.assertEqual(len(doc.pages), 1)
            page = doc.pages[0]

            # Phải nhận diện được đúng 1 bảng 2 cột từ tọa độ layout
            self.assertEqual(len(page.tables), 1)
            self.assertEqual(page.tables[0].headers, ["Năm", "Sự kiện lịch sử"])
            self.assertGreaterEqual(len(page.tables[0].rows), 2)

            # Văn xuôi khoảng trắng đôi phải còn nguyên trong body
            self.assertIn("Ngô Quyền đánh bại quân Nam Hán", page.body)
            self.assertIn("Chiến thắng này mở ra thời kỳ độc lập tự chủ", page.body)

    def test_font_corruption_detection_and_per_page_ocr_fallback(self) -> None:
        from etl.extract.pdf_reader import detect_font_corruption

        corrupt_text = "N\ufffdm 938, Ng\ue001 Quy\ufffdn \ufffd\ufffdnh b\ufffdi qu\ufffdn Nam H\ufffdn."
        report = detect_font_corruption(corrupt_text)
        self.assertTrue(report["is_corrupted"])
        self.assertGreater(report["bad_char_count"], 0)

        clean_text = "Năm 938, Ngô Quyền đánh bại quân Nam Hán trên sông Bạch Đằng."
        self.assertFalse(detect_font_corruption(clean_text)["is_corrupted"])

        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "bad_font.pdf"
            _create_layout_pdf(pdf_path)

            with patch.object(pdf_reader, "_extract_pdftotext_pages", return_value=[corrupt_text]), \
                 patch.object(pdf_reader, "_ocr_single_page", return_value=clean_text) as mock_ocr:
                meta, raw_pages, font_warnings = pdf_reader.read_document_raw_with_diagnostics(pdf_path)

            mock_ocr.assert_called_once_with(pdf_path, 1)
            self.assertEqual(raw_pages[0], clean_text)
            self.assertGreaterEqual(len(font_warnings), 1)

    def test_split_sentences_keeps_short_and_long_sentences(self) -> None:
        short_s = "Năm 938, thắng."  # 15 ký tự (< 20)
        long_s = "Năm 1010, " + " ".join(["Vua Lý Thái Tổ dời đô về thành Đại La."] * 1)
        very_long_s = "Năm 1288, " + "quân dân nhà Trần " * 60 + "đại thắng trên sông Bạch Đằng."  # > 1000 ký tự (> 800)

        sents = split_sentences(f"{short_s} {long_s} {very_long_s}")
        self.assertIn(short_s, sents)
        self.assertIn(very_long_s, sents)

    def test_dropped_content_is_logged_with_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "drops.pdf"
            surface = cairo.PDFSurface(str(pdf_path), 595, 842)
            ctx = cairo.Context(surface)
            ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            ctx.set_font_size(11)
            for p_idx in range(1, 4):
                ctx.move_to(45, 50)
                ctx.show_text("LỊCH SỬ VIỆT NAM - TẬP 1")
                ctx.move_to(45, 90)
                ctx.show_text(f"Trang này nói về sự kiện số {p_idx} nhưng không có mốc năm.")
                ctx.show_page()
            surface.finish()

            doc = extract_pdf_document(pdf_path)
            # Header lặp trên 3 trang bị loại phải được ghi nhận trong dropped_logs
            self.assertTrue(any("running_header" in d.reason for d in doc.dropped_logs))

            bundle = transform_document(doc)
            # Câu không có mốc năm bị bỏ qua ở bước tạo sự kiện phải được ghi vào dropped_logs
            self.assertTrue(any("no_historical_date" in d.reason for d in bundle.dropped_logs))


if __name__ == "__main__":
    unittest.main(verbosity=2)
