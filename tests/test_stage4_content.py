"""Kiểm thử bằng chứng nguồn và bản nháp nội dung có dẫn chứng cho Giai đoạn 4."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from etl.content import ContentDraftService, GeminiAPIClient, validate_content_draft
from etl.evidence import SourcePassage, extract_source_passages, select_figure_evidence
from etl.extract.base import (
    ChunkPageSpan,
    DocumentMetadata,
    ExtractedChunk,
    ExtractedDocument,
    ExtractedPage,
)
from etl.load.loader import DatabaseLoader
from etl.transform.classifier import _collect_context_sentences
from etl.transform.classifier import TransformedBundle


class TestStage4Content(unittest.TestCase):
    def test_event_context_is_not_limited_to_four_following_sentences(self) -> None:
        sentences = ["Năm 938, quân Nam Hán tiến vào nước ta."] + [
            f"Diễn biến thứ {index} tiếp tục được ghi lại trong nguồn."
            for index in range(1, 7)
        ]
        sentences.append("Tư liệu dài " + "đầy đủ " * 400)

        context = _collect_context_sentences(sentences, 0)

        self.assertEqual(context, sentences)

    def test_source_passages_keep_page_and_heading_and_exclude_footnotes(self) -> None:
        metadata = DocumentMetadata(
            "Lich-su-Viet-Nam-tap-1.pdf", "/tmp/tap1.pdf", "hash", 100, 1, "Lịch sử"
        )
        body = "Chương I. Dựng nước. Tướng quân A mở đầu. Ông tiếp tục chỉ huy."
        page = ExtractedPage(
            file_page=12,
            printed_page=10,
            printed_page_label="10",
            body=body,
            footnotes="1. Chú thích không phải nội dung chính.",
        )
        chunk = ExtractedChunk(
            chunk_index=1,
            section_heading="Chương I. Dựng nước.",
            reign_or_dynasty=None,
            text=body,
            word_count=len(body.split()),
            start_file_page=12,
            end_file_page=12,
            start_printed_page=10,
            end_printed_page=10,
            page_spans=[ChunkPageSpan(0, len(body), 12, 10)],
        )
        document = ExtractedDocument(
            metadata=metadata,
            adapter_name="generic_history_book",
            pages=[page],
            chunks=[chunk],
        )

        passages = extract_source_passages(document)
        with tempfile.TemporaryDirectory() as tmpdir:
            seed_path = Path(tmpdir) / "chapters.csv"
            seed_path.write_text(
                "chapter_no,chapter_name,first_page,last_page,file_name_pattern\n"
                "5,Kinh tế văn hóa Giao Châu,10,10,Lich-su-Viet-Nam-tap-1.pdf\n",
                encoding="utf-8",
            )
            bundle = TransformedBundle(document, [], [], [], [], 0, 0)
            loader = DatabaseLoader(Mock(), Path(tmpdir))
            chapter_ranges = loader._chapter_ranges_for_document(bundle)
        catalog_passages = extract_source_passages(document, chapter_ranges=chapter_ranges)

        self.assertEqual(len(passages), 1)
        self.assertEqual(passages[0].file_page, 12)
        self.assertEqual(passages[0].printed_page, 10)
        self.assertEqual(passages[0].chapter_heading, "Chương I. Dựng nước.")
        self.assertEqual(passages[0].text, body)
        self.assertNotIn("Chú thích", passages[0].text)
        self.assertEqual(catalog_passages[0].chapter_heading, "Kinh tế văn hóa Giao Châu")

    def test_figure_evidence_includes_adjacent_pronoun_context(self) -> None:
        passages = [
            SourcePassage(None, 4, "hash", 20, 18, "Chương II", "I. Tiểu sử", 1, "Trước đó."),
            SourcePassage(None, 4, "hash", 20, 18, "Chương II", "I. Tiểu sử", 2, "Bà Triệu lãnh đạo cuộc khởi nghĩa."),
            SourcePassage(None, 4, "hash", 21, 19, "Chương II", "I. Tiểu sử", 1, "Bà tiếp tục tập hợp nghĩa quân."),
            SourcePassage(None, 4, "hash", 22, 20, "Chương II", "I. Tiểu sử", 1, "Một nội dung khác."),
        ]

        selected = select_figure_evidence(passages, "Bà Triệu")

        self.assertEqual([passage.text for passage in selected], [
            "Bà Triệu lãnh đạo cuộc khởi nghĩa.",
            "Bà tiếp tục tập hợp nghĩa quân.",
        ])

    def test_draft_allows_undated_event_but_rejects_year_without_evidence(self) -> None:
        evidence = {
            7: SourcePassage(
                7, 4, "hash", 20, 18, "Chương II", "I. Khởi nghĩa", 1,
                "Trong thời Bắc thuộc, người dân nổi dậy chống lại chính sách cai trị.",
            )
        }
        draft = {
            "start_year": None,
            "end_year": None,
            "period_text": "thời Bắc thuộc",
            "sections": {
                "context": [{
                    "text": "Người dân chịu chính sách cai trị.",
                    "citations": [{"evidence_id": 7, "quote": "thời Bắc thuộc"}],
                }],
                "causes": [],
                "developments": [],
                "results": [],
                "significance": [],
            },
        }

        validate_content_draft("event", draft, evidence)

        draft["start_year"] = 1005
        with self.assertRaisesRegex(ValueError, "không được hỗ trợ"):
            validate_content_draft("event", draft, evidence)

    def test_draft_claim_requires_a_verifiable_quote(self) -> None:
        evidence = {
            7: SourcePassage(
                7, 4, "hash", 20, 18, "Chương II", "I. Khởi nghĩa", 1,
                "Người dân nổi dậy chống lại chính sách cai trị.",
            )
        }
        draft = {
            "sections": {
                "context": [{
                    "text": "Một nhận định.",
                    "citations": [{"evidence_id": 7, "quote": "Một ý không có trong nguồn"}],
                }],
                "causes": [],
                "developments": [],
                "results": [],
                "significance": [],
            }
        }

        with self.assertRaisesRegex(ValueError, "không khớp"):
            validate_content_draft("event", draft, evidence)

    def test_gemini_client_reads_key_from_dotenv_and_parses_json_response(self) -> None:
        result = {
            "start_year": None,
            "end_year": None,
            "period_text": None,
            "date_text": None,
            "sections": {},
        }
        response_body = {
            "interaction": {
                "output": [{
                    "type": "message",
                    "content": [{"type": "text", "text": json.dumps(result)}],
                }]
            }
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps(response_body).encode("utf-8")

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / ".env").write_text(
                "API_KEY_GEMINI=test-secret\nGEMINI_MODEL=test-model\n",
                encoding="utf-8",
            )
            fake_urlopen = Mock(return_value=FakeResponse())
            with patch.dict(os.environ, {}, clear=True):
                client = GeminiAPIClient.from_environment(
                    root, allow_network=True, urlopen_fn=fake_urlopen
                )
                self.assertEqual(client.generate_json("prompt", "event"), result)

        request = fake_urlopen.call_args.args[0]
        self.assertNotIn("test-secret", request.full_url)
        self.assertEqual(request.get_header("X-goog-api-key"), "test-secret")

    def test_gemini_network_is_disabled_by_default(self) -> None:
        urlopen = Mock()
        client = GeminiAPIClient("test-secret", urlopen_fn=urlopen)

        with self.assertRaisesRegex(RuntimeError, "bị khóa"):
            client.generate_json("prompt", "event")

        urlopen.assert_not_called()

    def test_content_draft_service_reuses_cached_response_without_second_api_call(self) -> None:
        passage = SourcePassage(
            7, 4, "hash", 20, 18, "Chương II", "I. Khởi nghĩa", 1,
            "Người dân nổi dậy chống lại chính sách cai trị.",
        )
        response = {
            "start_year": None,
            "end_year": None,
            "period_text": None,
            "date_text": None,
            "sections": {
                "context": [{
                    "text": "Người dân chịu chính sách cai trị.",
                    "citations": [{"evidence_id": 7, "quote": "chính sách cai trị"}],
                }],
                "causes": [],
                "developments": [],
                "results": [],
                "significance": [],
            },
        }
        state = {"cached": None, "draft_exists": False, "claim_exists": False}
        db = Mock()
        db.transaction.return_value = nullcontext()

        def fetchone(sql, _params=()):
            if "select response_json" in sql:
                return (state["cached"],) if state["cached"] is not None else None
            if "insert into app.content_drafts" in sql:
                if state["draft_exists"]:
                    return None
                state["draft_exists"] = True
                return (101,)
            if "select id from app.content_drafts" in sql:
                return (101,)
            if "insert into app.content_draft_claims" in sql:
                if state["claim_exists"]:
                    return None
                state["claim_exists"] = True
                return (201,)
            if "select id from app.content_draft_claims" in sql:
                return (201,)
            return None

        def execute(sql, params=()):
            if "insert into raw.llm_generation_cache" in sql:
                state["cached"] = json.loads(params[-1])
            return None

        db.fetchone.side_effect = fetchone
        db.execute.side_effect = execute
        generator = Mock(provider="google-gemini", model="test-model")
        generator.generate_json.return_value = response
        service = ContentDraftService(db, generator)

        first_id = service.generate_and_store("event", "EV_TEST", "Sự kiện", "Chương II", [passage])
        second_id = service.generate_and_store("event", "EV_TEST", "Sự kiện", "Chương II", [passage])

        self.assertEqual((first_id, second_id), (101, 101))
        generator.generate_json.assert_called_once()
        claim_source_call = next(
            call for call in db.execute.call_args_list
            if "insert into app.content_draft_claim_sources" in call.args[0]
        )
        self.assertEqual(claim_source_call.args[1][1], 7)
        self.assertLess(
            claim_source_call.args[1][2],
            claim_source_call.args[1][3],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
