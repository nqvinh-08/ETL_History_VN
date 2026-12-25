"""Tests tái hiện lỗi Giai đoạn 3: Sửa trích xuất sai (niên đại, nhân vật, địa danh thực tế)."""
import unittest

from etl.transform.ie_extractor import (
    ExtractedFigure,
    ExtractedPlace,
    extract_figures_from_sentence,
    extract_places_from_sentence,
)
from etl.transform.normalizer import parse_historical_dates


class TestStage3FixExtraction(unittest.TestCase):
    def test_quantities_and_page_references_never_parsed_as_years(self) -> None:
        self.assertEqual(parse_historical_dates("Huy động 10 - 15 vạn người xây thành."), [])
        self.assertEqual(parse_historical_dates("An Nam chí nguyên, quyển 2, sđd, tr. 25-27."), [])
        self.assertEqual(parse_historical_dates("Lũy cao 4m - 5m, chân rộng 20m - 30m."), [])

        # Niên hiệu + năm trong ngoặc: "Năm Hàm Thông thứ 9 (868)"
        d_reign = parse_historical_dates("Năm Hàm Thông thứ 9 (868), vua Đường Ý Tông lấy Cao Biền làm tướng.")
        self.assertTrue(any(d.start_year == 868 for d in d_reign))

    def test_figure_attribute_isolation_title_dedup_and_vietnamese_accents(self) -> None:
        figures_map: dict[str, ExtractedFigure] = {}

        # Không gán năm sinh/mất/quê của người khác cho nhân vật cùng câu
        s1 = "Tướng quân Ngô Quyền (897 - 944), quê ở Đường Lâm, đánh bại Tướng Lưu Hoằng Tháo."
        extract_figures_from_sentence(s1, 10, 1, figures_map)
        self.assertEqual(figures_map["Ngô Quyền"].birth_year, 897)
        self.assertEqual(figures_map["Ngô Quyền"].death_year, 944)
        self.assertEqual(figures_map["Ngô Quyền"].hometown, "Đường Lâm")
        self.assertIsNone(figures_map["Lưu Hoằng Tháo"].birth_year)
        self.assertIsNone(figures_map["Lưu Hoằng Tháo"].death_year)
        self.assertIsNone(figures_map["Lưu Hoằng Tháo"].hometown)

        # Không tạo trùng Vua Lê Đại Hành và Lê Đại Hành
        s2 = "Vua Lê Đại Hành lên ngôi năm 980, sau đó Lê Đại Hành đánh tan quân Tống."
        extract_figures_from_sentence(s2, 12, 2, figures_map)
        self.assertIn("Lê Đại Hành", figures_map)
        self.assertNotIn("Vua Lê Đại Hành", figures_map)

        # Nhận đúng tên có chữ hoa mang dấu tiếng Việt như Trần Ích Tắc
        s3 = "Tướng Trần Ích Tắc đầu hàng quân Nguyên."
        extract_figures_from_sentence(s3, 15, 3, figures_map)
        self.assertIn("Trần Ích Tắc", figures_map)

        # Chức danh viết thường ("vua Đường Ý Tông") và động từ sử học ("tiến cử")
        s4 = "Năm Hàm Thông thứ 9 (868), vua Đường Ý Tông lấy Cao Biền làm Hữu Kim ngô đại tướng quân; Cao Biền tiến cử Cao Tầm cai quản An Nam."
        names4 = extract_figures_from_sentence(s4, 25, 25, figures_map)
        self.assertIn("Đường Ý Tông", names4)
        self.assertIn("Cao Biền", names4)
        self.assertIn("Cao Tầm", names4)

    def test_places_from_real_history_text(self) -> None:
        places_map: dict[str, ExtractedPlace] = {}
        s1 = "Xảy ra biến động lớn trong phủ thành Tổng Bình và khu vực sông Hoàng, Đầm Cả."
        found = extract_places_from_sentence(s1, 25, 25, places_map)
        self.assertIn("Tổng Bình", found)
        self.assertIn("Sông Hoàng", found)
        self.assertIn("Đầm Cả", found)


if __name__ == "__main__":
    unittest.main(verbosity=2)
