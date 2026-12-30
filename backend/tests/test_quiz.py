from datetime import datetime, timedelta, UTC

import pytest

from app.quiz import (
    public_question_is_published,
    sanitize_public_question,
    score_attempt,
    validate_attempt_lifecycle,
    validate_question_citations,
)


QUESTION = {
    "id": 10,
    "quiz_id": 1,
    "prompt": "Chọn đáp án.",
    "status": "published",
    "archived_at": None,
    "explanation": "Lời giải.",
    "correct_option_ids": [101],
    "options": [
        {"id": 101, "text": "Đúng", "is_correct": True},
        {"id": 102, "text": "Sai", "is_correct": False},
    ],
}


def test_public_question_does_not_leak_correct_answer_or_explanation():
    public = sanitize_public_question(QUESTION)

    assert "correct_option_ids" not in public
    assert "explanation" not in public
    assert all("is_correct" not in option for option in public["options"])
    assert public["prompt"] == "Chọn đáp án."


def test_server_scoring_is_exact_and_ignores_missing_answer():
    questions = [QUESTION]

    assert score_attempt(quiz_id=1, questions=questions, answers=[{"question_id": 10, "option_ids": [101]}]) == {
        "correct": 1,
        "total": 1,
        "score_percent": 100.0,
    }
    assert score_attempt(quiz_id=1, questions=questions, answers=[])["correct"] == 0


def test_multiple_choice_is_exact_set():
    question = {
        **QUESTION,
        "correct_option_ids": [101, 102],
    }

    assert score_attempt(
        quiz_id=1,
        questions=[question],
        answers=[{"question_id": 10, "option_ids": [101]}],
    )["correct"] == 0
    assert score_attempt(
        quiz_id=1,
        questions=[question],
        answers=[{"question_id": 10, "option_ids": [102, 101]}],
    )["correct"] == 1


def test_cross_quiz_unknown_duplicate_and_invalid_option_rejected():
    with pytest.raises(ValueError, match="quiz khác"):
        score_attempt(
            quiz_id=2,
            questions=[QUESTION],
            answers=[{"question_id": 10, "option_ids": [101]}],
        )
    with pytest.raises(ValueError, match="không có trong quiz"):
        score_attempt(
            quiz_id=1,
            questions=[QUESTION],
            answers=[{"question_id": 999, "option_ids": [101]}],
        )
    with pytest.raises(ValueError, match="trùng"):
        score_attempt(
            quiz_id=1,
            questions=[QUESTION],
            answers=[
                {"question_id": 10, "option_ids": [101]},
                {"question_id": 10, "option_ids": [102]},
            ],
        )
    with pytest.raises(ValueError, match="option"):
        score_attempt(
            quiz_id=1,
            questions=[QUESTION],
            answers=[{"question_id": 10, "option_ids": [999]}],
        )


def test_empty_quiz_and_missing_correct_answer_rejected():
    with pytest.raises(ValueError, match="rỗng"):
        score_attempt(quiz_id=1, questions=[], answers=[])
    with pytest.raises(ValueError, match="thiếu đáp án"):
        score_attempt(
            quiz_id=1,
            questions=[{**QUESTION, "correct_option_ids": []}],
            answers=[],
        )


def test_attempt_lifecycle_rejects_replay_expiry_and_invalid_time():
    now = datetime.now(UTC)
    assert validate_attempt_lifecycle(
        status="in_progress",
        submission_count=0,
        started_at=now - timedelta(minutes=1),
        deadline_at=now + timedelta(minutes=1),
        now=now,
    ) == []
    assert validate_attempt_lifecycle(
        status="submitted",
        submission_count=1,
        started_at=now - timedelta(minutes=1),
        deadline_at=now + timedelta(minutes=1),
        now=now,
    )
    assert validate_attempt_lifecycle(
        status="in_progress",
        submission_count=0,
        started_at=now - timedelta(minutes=1),
        deadline_at=now - timedelta(seconds=1),
        now=now,
    )


def test_archived_question_and_missing_citations_not_published():
    assert public_question_is_published(QUESTION)
    assert not public_question_is_published({**QUESTION, "archived_at": "2026-01-01"})
    assert validate_question_citations({}) == ["Câu hỏi thiếu citation."]
    assert validate_question_citations(
        {"citations": [{"source_id": 1, "document_id": 2, "page_id": None}]}
    ) == ["Citation câu hỏi thiếu source/document/page."]
