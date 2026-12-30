"""Tests tái hiện lỗi dữ liệu ETL ngắn/rác (mục lục, tài liệu tham khảo) và tách vụn/trùng sự kiện cùng năm."""
import unittest

from etl.extract.base import DocumentMetadata, ExtractedDocument, ExtractedPage, ExtractedTable
from etl.transform.classifier import transform_document


class TestETLQualityAndDedup(unittest.TestCase):
    def _make_doc(self, pages: list[ExtractedPage]) -> ExtractedDocument:
        return ExtractedDocument(
            metadata=DocumentMetadata(
                file_name="test.pdf",
                file_path="/tmp/test.pdf",
                file_hash="hash_test",
                file_size=100,
                page_count=len(pages),
                title="Lịch sử Việt Nam Test",
            ),
            adapter_name="generic_history_book",
            pages=pages,
        )

    def test_bibliography_and_catalog_tables_do_not_create_junk_events(self) -> None:
        pages = [
            ExtractedPage(
                file_page=1,
                printed_page=10,
                printed_page_label="10",
                body="TÀI LIỆU THAM KHẢO Nguyễn Ngọc Thuỵ, Chiến thắng Bạch Đằng năm 938, Nxb KHXH, 1975.",
                raw_text="TÀI LIỆU THAM KHẢO\nNguyễn Ngọc Thuỵ   Chiến thắng Bạch Đằng năm 938   1975",
                tables=[
                    ExtractedTable(
                        file_page=1,
                        headers=["Tác giả", "Tên sách", "Năm"],
                        rows=[
                            ["Nguyễn Ngọc Thuỵ", "Chiến thắng Bạch Đằng năm 938", "1975"],
                            ["Phan Huy Lê", "Tìm hiểu chiến thắng Bạch Đằng năm 938", "1980"],
                            ["Tập 14", "Từ năm 1975 đến năm 2000", "2000"],
                            ["giữ chức 1 lần", "năm 813", "813"],
                        ],
                    )
                ],
            )
        ]
        bundle = transform_document(self._make_doc(pages))
        titles = [e.title for e in bundle.events]
        self.assertNotIn("Nguyễn Ngọc Thuỵ", titles)
        self.assertNotIn("Phan Huy Lê", titles)
        self.assertNotIn("Tập 14", titles)
        self.assertNotIn("giữ chức 1 lần", titles)

    def test_same_year_same_place_fragments_merge_into_rich_single_event(self) -> None:
        pages = [
            ExtractedPage(
                file_page=1,
                printed_page=20,
                printed_page_label="20",
                body=(
                    "Năm 938, Tướng quân Ngô Quyền chỉ huy thủy quân đánh tan quân Nam Hán trên sông Bạch Đằng. "
                    "Bối cảnh lúc bấy giờ quân Nam Hán kéo sang xâm lược bằng đường thủy. "
                    "Kết quả đại phá quân địch, mở ra thời kỳ độc lập tự chủ lâu dài."
                ),
            ),
            ExtractedPage(
                file_page=2,
                printed_page=21,
                printed_page_label="21",
                body=(
                    "Chiến công đánh tan quân xâm lược Nam Hán trên sông Bạch Đằng (năm 938) có phần đóng góp của Ngô Quyền và lực lượng thủy quân. "
                    "Sau hơn 40 năm, từ khi Ngô Quyền đánh thắng quân Nam Hán (năm 938) trên sông Bạch Đằng, đất nước bước vào kỷ nguyên mới."
                ),
            ),
        ]
        bundle = transform_document(self._make_doc(pages))
        ev_938 = [e for e in bundle.events if e.start_year == 938]
        self.assertEqual(len(ev_938), 1)
        ev = ev_938[0]
        self.assertGreater(len(ev.content), 250)
        self.assertIsNotNone(ev.context)
        self.assertIsNotNone(ev.forces)
        self.assertIsNotNone(ev.direct_result)
        self.assertGreaterEqual(len(ev.citations), 2)

    def test_citation_titles_skipped_and_continuation_event_gets_context(self) -> None:
        pages = [
            ExtractedPage(
                file_page=1,
                printed_page=30,
                printed_page_label="30",
                body=(
                    "Toàn thư chép: năm 938, quân Nam Hán kéo sang xâm lược. "
                    "Nguyễn Ngọc Thuỵ: năm 938, chiến thắng Bạch Đằng. "
                    "Cuộc khởi nghĩa ở Nhật Nam bùng nổ mạnh mẽ chống quân đô hộ nhà Hán. "
                    "Đến năm 160, cuộc khởi nghĩa mới bị dập tắt."
                ),
            )
        ]
        bundle = transform_document(self._make_doc(pages))
        titles = [e.title for e in bundle.events]
        self.assertNotIn("Toàn thư chép", titles)
        self.assertNotIn("Nguyễn Ngọc Thuỵ", titles)

        ev_160 = [e for e in bundle.events if e.start_year == 160]
        self.assertEqual(len(ev_160), 1)
        self.assertIn("Nhật Nam", ev_160[0].content)
        self.assertGreater(len(ev_160[0].summary), 70)

    def test_event_content_spans_full_event_without_word_cap_and_title_is_concise(self) -> None:
        # Một sự kiện kéo dài nhiều câu có mốc tháng/năm phụ bên trong, kết thúc khi gặp sự kiện mới
        filler_stage = "Quân dân chuẩn bị lương thảo, đóng cọc gỗ và bố trí mai phục dọc hai bên bờ sông. " * 120
        pages = [
            ExtractedPage(
                file_page=1,
                printed_page=40,
                printed_page_label="40",
                body=(
                    "Năm 938, Tướng quân Ngô Quyền lãnh đạo quân dân đánh bại quân Nam Hán trên sông Bạch Đằng, "
                    "mở ra kỷ nguyên độc lập tự chủ lâu dài cho dân tộc Việt Nam. "
                    "Tháng 11 năm 938, thủy quân địch tiến vào cửa sông khi nước triều dâng cao. "
                    + filler_stage
                    + "Kết quả toàn bộ chiến thuyền quân Nam Hán bị tiêu diệt hoàn toàn. "
                    "Năm 1009, Lý Công Uẩn lên ngôi vua lập ra nhà Lý tại Hoa Lư."
                ),
            )
        ]
        bundle = transform_document(self._make_doc(pages))
        ev_938 = [e for e in bundle.events if e.start_year == 938]
        ev_1009 = [e for e in bundle.events if e.start_year == 1009]
        self.assertEqual(len(ev_938), 1)
        self.assertEqual(len(ev_1009), 1)

        # Tiêu đề ngắn gọn (<= 90 ký tự)
        self.assertLessEqual(len(ev_938[0].title), 90)
        # Nội dung lấy trọn vẹn từ đầu đến hết sự kiện 938 (không bị cắt bởi mốc tháng 11 năm 938 hay giới hạn chữ)
        self.assertIn("Tháng 11 năm 938", ev_938[0].content)
        self.assertIn("toàn bộ chiến thuyền quân Nam Hán bị tiêu diệt", ev_938[0].content)
        self.assertGreater(len(ev_938[0].content), 9000)
        # Không nuốt sang sự kiện mới năm 1009
        self.assertNotIn("Lý Công Uẩn", ev_938[0].content)


if __name__ == "__main__":
    unittest.main(verbosity=2)
