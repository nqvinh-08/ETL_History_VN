"""Focused tests for chapter-scoped LLM input selection."""
import unittest

from etl.evidence import SourcePassage
from etl.generate_content import select_chapter_passages


class TestStage4Entrypoints(unittest.TestCase):
    def test_event_passages_are_limited_to_the_exact_chapter(self) -> None:
        selected = select_chapter_passages(
            [
                SourcePassage(1, 1, "hash", 298, 296, "Chương V", None, 1, "Bằng chứng trong chương."),
                SourcePassage(2, 1, "hash", 342, 340, "Chương VI", None, 1, "Bằng chứng ngoài chương."),
            ],
            "chương v",
            "event",
            "Sự kiện",
        )

        self.assertEqual([passage.id for passage in selected], [1])

    def test_missing_chapter_evidence_is_an_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "Không tìm thấy bằng chứng"):
            select_chapter_passages([], "Chương V", "event", "Sự kiện")


if __name__ == "__main__":
    unittest.main()
