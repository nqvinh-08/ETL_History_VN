from collections.abc import Iterable, Mapping
from datetime import datetime


SENSITIVE_QUESTION_KEYS = {
    "correct",
    "correct_answer",
    "correct_options",
    "correct_option_ids",
    "is_correct",
    "answer",
    "explanation",
}


def sanitize_public_question(question: Mapping) -> dict:
    public = {
        key: value
        for key, value in question.items()
        if key not in SENSITIVE_QUESTION_KEYS
    }
    options = public.get("options")
    if isinstance(options, list):
        public["options"] = [
            {
                key: value
                for key, value in option.items()
                if key not in SENSITIVE_QUESTION_KEYS
            }
            if isinstance(option, dict)
            else option
            for option in options
        ]
    return public


def score_attempt(
    *,
    quiz_id: int,
    questions: Iterable[Mapping],
    answers: Iterable[Mapping],
) -> dict:
    questions = list(questions)
    answers = list(answers)
    question_by_id = {question["id"]: question for question in questions}
    if len(question_by_id) != len(questions):
        raise ValueError("Quiz có câu hỏi trùng ID.")
    if not questions:
        raise ValueError("Quiz rỗng không thể chấm.")

    seen: set[int] = set()
    for answer in answers:
        question_id = answer.get("question_id")
        if question_id in seen:
            raise ValueError("Attempt có câu hỏi trả lời trùng.")
        seen.add(question_id)
        question = question_by_id.get(question_id)
        if question is None:
            raise ValueError("Câu trả lời thuộc câu hỏi không có trong quiz.")
        if question.get("quiz_id") != quiz_id:
            raise ValueError("Câu trả lời thuộc quiz khác.")
        option_ids = set(answer.get("option_ids") or [])
        valid_options = {option["id"] for option in question.get("options", [])}
        if not option_ids or not option_ids <= valid_options:
            raise ValueError("Câu trả lời có option không thuộc câu hỏi.")

    correct_count = 0
    answer_by_question = {answer["question_id"]: set(answer.get("option_ids") or []) for answer in answers}
    for question in questions:
        correct = set(question.get("correct_option_ids") or [])
        if not correct:
            raise ValueError("Câu hỏi thiếu đáp án đúng.")
        if answer_by_question.get(question["id"]) == correct:
            correct_count += 1
    total = len(questions)
    return {
        "correct": correct_count,
        "total": total,
        "score_percent": round(correct_count * 100 / total, 2),
    }


def validate_attempt_lifecycle(
    *,
    status: str,
    submission_count: int,
    started_at: datetime,
    deadline_at: datetime | None,
    now: datetime,
) -> list[str]:
    errors: list[str] = []
    if status != "in_progress":
        errors.append("Attempt không ở trạng thái in_progress.")
    if submission_count != 0:
        errors.append("Attempt đã được nộp.")
    if deadline_at is not None and now > deadline_at:
        errors.append("Attempt đã hết hạn.")
    if started_at > now:
        errors.append("Attempt start time không hợp lệ.")
    return errors


def public_question_is_published(question: Mapping) -> bool:
    return question.get("status") == "published" and question.get("archived_at") is None


def validate_question_citations(question: Mapping) -> list[str]:
    citations = question.get("citations") or []
    if not citations:
        return ["Câu hỏi thiếu citation."]
    if any(
        citation.get("source_id") is None
        or citation.get("document_id") is None
        or citation.get("page_id") is None
        for citation in citations
    ):
        return ["Citation câu hỏi thiếu source/document/page."]
    return []
