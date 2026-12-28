"""Tests for guarded manual verification."""
import unittest
from contextlib import nullcontext
from unittest.mock import Mock

from etl.review import verify_content_draft, verify_event_version, verify_figure


class TestReview(unittest.TestCase):
    def test_verify_requires_a_page_backed_source(self) -> None:
        db = Mock()
        db.fetchone.side_effect = [
            (7, "Sự kiện", "Tóm tắt", None, 938, None, "Năm 938", None, False),
            (1,),
            (1, 0),
        ]

        with self.assertRaisesRegex(ValueError, "thiếu nguồn hoặc trang"):
            verify_event_version(db, 7)

        db.execute.assert_not_called()

    def test_verify_marks_version_and_its_citations_as_verified(self) -> None:
        db = Mock()
        db.transaction.return_value = nullcontext()
        db.fetchone.side_effect = [
            (7, "Sự kiện", "Tóm tắt", None, 938, None, "Năm 938", None, False),
            (1,),
            (1, 1),
        ]

        verify_event_version(db, 7)

        sql_statements = [call.args[0] for call in db.execute.call_args_list]
        self.assertTrue(any("set verified = true" in sql for sql in sql_statements))
        self.assertTrue(any("status = 'published'" in sql for sql in sql_statements))

    def test_conflict_blocks_verification(self) -> None:
        db = Mock()
        db.fetchone.return_value = (7, "Sự kiện", "Tóm tắt", None, 938, None, "Năm 938", None, True)

        with self.assertRaisesRegex(ValueError, "còn mâu thuẫn"):
            verify_event_version(db, 7)

        db.execute.assert_not_called()

    def test_event_year_must_match_a_defined_period(self) -> None:
        db = Mock()
        db.fetchone.side_effect = [
            (7, "Sự kiện", "Tóm tắt", None, 4000, None, "Năm 4000", None, False),
            None,
        ]

        with self.assertRaisesRegex(ValueError, "chưa khớp thời kỳ"):
            verify_event_version(db, 7)

        db.execute.assert_not_called()

    def test_figure_lifespan_is_checked_before_marking_verified(self) -> None:
        db = Mock()
        db.fetchone.return_value = (4, "Nhân vật", 500, 400, "Tiểu sử", None, None)

        with self.assertRaisesRegex(ValueError, "năm sinh lớn hơn năm mất"):
            verify_figure(db, 4)

        db.execute.assert_not_called()

    def test_figure_verification_marks_evidence_and_record(self) -> None:
        db = Mock()
        db.transaction.return_value = nullcontext()
        db.fetchone.side_effect = [
            (4, "Nhân vật", 400, 450, "Tiểu sử", None, None),
            (1, 1),
        ]

        verify_figure(db, 4)

        self.assertEqual(db.execute.call_count, 2)

    def test_content_draft_requires_citations_with_valid_offsets(self) -> None:
        db = Mock()
        db.fetchone.return_value = ("needs_review",)
        db.fetchall.side_effect = [
            [(11,)],
            [("The source passage", 0, 6)],
        ]
        db.transaction.return_value = nullcontext()

        verify_content_draft(db, 3)

        self.assertIn(
            "set status = 'verified'",
            db.execute.call_args.args[0],
        )

    def test_content_draft_rejects_out_of_range_citation_offsets(self) -> None:
        db = Mock()
        db.fetchone.return_value = ("needs_review",)
        db.fetchall.side_effect = [
            [(11,)],
            [("Short", 0, 99)],
        ]

        with self.assertRaisesRegex(ValueError, "offset ngoài đoạn nguồn"):
            verify_content_draft(db, 3)

        db.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
