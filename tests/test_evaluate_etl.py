"""Unit tests cho script đánh giá chất lượng ETL (Giai đoạn 1)."""
import json
from pathlib import Path
import tempfile
import unittest

from eval.evaluate_etl import (
    compute_length_stats,
    evaluate_predictions,
    format_comparison,
    run_evaluation,
)
from tests.test_etl_pipeline import create_pdf


class TestEvaluateETL(unittest.TestCase):
    def test_ground_truth_template_has_20_to_30_pages_and_no_prefilled_text(self) -> None:
        tpl_path = Path(__file__).resolve().parent.parent / "eval" / "ground_truth_template.json"
        self.assertTrue(tpl_path.exists())
        data = json.loads(tpl_path.read_text(encoding="utf-8"))
        pages = data["pages"]
        self.assertGreaterEqual(len(pages), 20)
        self.assertLessEqual(len(pages), 30)
        for p in pages:
            self.assertIn("file_name", p)
            self.assertIn("file_page", p)
            self.assertIsInstance(p["events"], list)
            self.assertIsInstance(p["figures"], list)
            self.assertIsInstance(p["places"], list)
            self.assertNotIn("body", p)
            self.assertNotIn("raw_text", p)

    def test_precision_recall_and_length_stats(self) -> None:
        gt_pages = [
            {
                "file_name": "a.pdf",
                "file_page": 1,
                "printed_page": 10,
                "events": [
                    {"title": "Chiến thắng Bạch Đằng", "start_year": 938, "end_year": None},
                    {"title": "Ngô Quyền xưng vương", "start_year": 939, "end_year": None},
                ],
                "figures": ["Ngô Quyền"],
                "places": ["Sông Bạch Đằng", "Cổ Loa"],
            }
        ]
        preds = {
            "pages_printed": {("a.pdf", 1): 10},
            "page_events": {
                ("a.pdf", 1): [
                    {"title": "Năm 938, chiến thắng Bạch Đằng", "start_year": 938, "end_year": None},
                    {"title": "Sự kiện nhầm", "start_year": 940, "end_year": None},
                ]
            },
            "page_figures": {("a.pdf", 1): {"ngô quyền", "lưu hoằng tháo"}},
            "page_places": {("a.pdf", 1): {"sông bạch đằng"}},
            "length_stats": {
                "event_summary": compute_length_stats(["Tóm tắt ngắn.", None]),
                "event_content": compute_length_stats(["Nội dung chi tiết sự kiện lịch sử."]),
                "figure_biography": compute_length_stats(["Tiểu sử nhân vật."]),
            },
        }

        report = evaluate_predictions(gt_pages, preds)
        self.assertEqual(report["evaluated_pages"], 1)
        self.assertAlmostEqual(report["metrics"]["events"]["precision"], 0.5)
        self.assertAlmostEqual(report["metrics"]["events"]["recall"], 0.5)
        self.assertAlmostEqual(report["metrics"]["years"]["precision"], 0.5)
        self.assertAlmostEqual(report["metrics"]["figures"]["precision"], 0.5)
        self.assertAlmostEqual(report["metrics"]["figures"]["recall"], 1.0)
        self.assertAlmostEqual(report["metrics"]["places"]["precision"], 1.0)
        self.assertAlmostEqual(report["metrics"]["places"]["recall"], 0.5)
        self.assertAlmostEqual(report["metrics"]["printed_page"]["f1"], 1.0)
        self.assertEqual(report["length_stats"]["event_summary"]["empty"], 1)

        diff_txt = format_comparison(report, report)
        self.assertIn("SO SÁNH CHẤT LƯỢNG", diff_txt)

    def test_end_to_end_evaluation_on_synthetic_pdf(self) -> None:
        from tests.test_etl_pipeline import _get_pg_test_url, _reset_pg_test_schemas

        pg_url = _get_pg_test_url()
        if not pg_url:
            self.skipTest("Bỏ qua test DB vì thiếu TEST_DB_URL hoặc PostgreSQL test server chưa chạy.")
        _reset_pg_test_schemas(pg_url)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            pdf_dir = tmp / "pdf"
            create_pdf(
                pdf_dir / "sample.pdf",
                title="Mẫu Test",
                pages=[[
                    "Năm 938, Tướng quân Ngô Quyền chiến thắng Bạch Đằng tại sông Bạch Đằng.",
                    "215",
                ]],
            )
            gt_path = tmp / "gt.json"
            gt_path.write_text(
                json.dumps(
                    {
                        "pages": [
                            {
                                "file_name": "sample.pdf",
                                "file_page": 1,
                                "printed_page": 215,
                                "events": [{"title": "Chiến thắng Bạch Đằng", "start_year": 938, "end_year": None}],
                                "figures": ["Ngô Quyền"],
                                "places": ["Bạch Đằng"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            report = run_evaluation(gt_path, pdf_dir, db_url=pg_url)
            self.assertEqual(report["evaluated_pages"], 1)
            self.assertEqual(report["metrics"]["printed_page"]["tp"], 1)
            self.assertEqual(report["metrics"]["events"]["tp"], 1)
            self.assertEqual(report["metrics"]["figures"]["tp"], 1)
            self.assertEqual(report["metrics"]["places"]["tp"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
