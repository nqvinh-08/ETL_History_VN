"""Tests tái hiện và kiểm chứng các sửa lỗi sau Giai đoạn 3 (trên branch fix/quality-and-postgres-schema)."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cairo

from etl import extract as etl_extract
from etl.extract import extract_pdf_document
from etl.extract.adapters import GenericHistoryBookAdapter
from etl.extract.base import DocumentMetadata, ExtractedTable
from etl.transform.classifier import transform_document


def _create_tabular_pdf(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    surface = cairo.PDFSurface(str(path), 595, 842)
    ctx = cairo.Context(surface)
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(11)
    lines = [
        "Năm          Sự kiện lịch sử                        Địa điểm",
        "năm 938      Chiến thắng Bạch Đằng                   sông Bạch Đằng",
        "năm 1010     Vua Lý Thái Tổ dời đô về Thăng Long     Thăng Long",
    ]
    y = 60
    for line in lines:
        ctx.move_to(45, y)
        ctx.show_text(line)
        y += 22
    ctx.show_page()
    surface.finish()


class TestPostStage3Fixes(unittest.TestCase):
    def test_01_tabular_adapter_plus_bbox_does_not_drop_text_or_duplicate_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "tabular.pdf"
            _create_tabular_pdf(pdf_path)

            # Giả lập bbox chỉ nhận diện được 1 bảng nhỏ (thiếu dòng 1010), trong khi TabularTimelineAdapter
            # đã đánh dấu tất cả các dòng là consumed -> dòng 1010 không được phép mất khỏi cả body lẫn tables!
            partial_bbox = {
                1: [
                    ExtractedTable(
                        file_page=1,
                        headers=["Năm", "Sự kiện lịch sử", "Địa điểm"],
                        rows=[["năm 938", "Chiến thắng Bạch Đằng", "sông Bạch Đằng"]],
                        raw_lines=["năm 938 | Chiến thắng Bạch Đằng | sông Bạch Đằng"],
                    )
                ]
            }
            with patch.object(etl_extract, "extract_bbox_tables_per_page", return_value=partial_bbox):
                doc = extract_pdf_document(pdf_path)

            page = doc.pages[0]
            combined_text = page.body + " " + " ".join(" ".join(r) for t in page.tables for r in t.rows)
            self.assertIn("938", combined_text)
            self.assertIn("1010", combined_text)
            self.assertIn("Thăng Long", combined_text)

            # Kiểm tra sự kiện từ bảng và từ body không bị tạo trùng
            bundle = transform_document(doc)
            ev_938 = [e for e in bundle.events if e.start_year == 938]
            self.assertEqual(len(ev_938), 1)

    def test_03_printed_page_26_on_tap_2_1_page_25(self) -> None:
        raw_page_25 = "\n".join([
            "LỊCH SỬ VIỆT NAM - TẬP 2",
            "Năm Hàm Thông thứ 9 (868), vua Đường Ý Tông lấy Cao Biền làm tướng.",
            "1. Cao Hùng Trưng, An Nam chí nguyên, quyển 2, sđd, tr. 30.",
            "26",
        ])
        meta = DocumentMetadata("tap2.pdf", "/tmp/tap2.pdf", "h3", 100, 1, "Tap 2")
        pages = GenericHistoryBookAdapter().parse_pages([raw_page_25], meta)
        self.assertEqual(pages[0].printed_page, 26)
        self.assertEqual(pages[0].printed_page_label, "26")

    def test_04_running_header_and_footnotes_separated_on_tap_2_1_page_60(self) -> None:
        # Mô phỏng cấu trúc thực tế trang 58..61 của tap-2-1: running header xen kẽ + chú thích cuối trang bắt đầu bằng "I. Hiện trạng..."
        raw_pages = [
            "Chương II. Nhà Ngô và nhà Đinh (939 - 980)\n\nNội dung trang 58 tiếp tục.\n59",
            "LỊCH SỬ VIỆT NAM - TẬP 2\n\nNội dung trang 59.\n60",
            "\n".join([
                "                           Chương II. Nhà Ngô và nhà Đinh (939 - 980)",
                "",
                "đến đâu, khoét hào đến đó, thành đắp đến đâu, lũy xây đến đó.",
                "Mỗi vòng thành đều có hào nước bao quanh bên ngoài và tỏa đi khắp nơi.1",
                "",
                "I. Hiện trạng thành cổ không còn nhiều, đã bị lấn chiếm để ở.",
                "   Cuộc khai quật tại khu vực Cổ Loa năm 2005 xác định 3 lớp đất.",
                "61",
            ]),
            "LỊCH SỬ VIỆT NAM - TẬP 2\n\nNội dung trang 61.\n62",
        ]
        meta = DocumentMetadata("tap2.pdf", "/tmp/tap2.pdf", "h4", 100, 4, "Tap 2")
        pages = GenericHistoryBookAdapter().parse_pages(raw_pages, meta)
        p60 = pages[2]
        self.assertNotIn("Chương II. Nhà Ngô và nhà Đinh", p60.body)
        self.assertNotIn("Hiện trạng thành cổ", p60.body)
        self.assertIn("Hiện trạng thành cổ", p60.footnotes)
        self.assertEqual(p60.printed_page, 61)


if __name__ == "__main__":
    unittest.main(verbosity=2)
