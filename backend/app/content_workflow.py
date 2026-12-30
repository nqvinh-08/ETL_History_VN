from typing import Iterable, Literal


ContentState = Literal[
    "EXTRACTED",
    "NEEDS_REVIEW",
    "IN_REVIEW",
    "NEEDS_CORRECTION",
    "APPROVED",
    "PUBLISHED",
    "REJECTED",
    "ARCHIVED",
]

ReviewRole = Literal["editor", "admin", "super_admin"]
DraftWorkflowState = Literal[
    "Draft",
    "Submitted",
    "In review",
    "Approved",
    "Rejected",
    "Published",
    "Archived",
]

DRAFT_WORKFLOW_TRANSITIONS: dict[DraftWorkflowState, set[DraftWorkflowState]] = {
    "Draft": {"Submitted"},
    "Submitted": {"In review"},
    "In review": {"Approved", "Rejected"},
    "Approved": {"Published"},
    "Rejected": {"Draft"},
    "Published": {"Archived"},
    "Archived": set(),
}

DRAFT_WORKFLOW_ROLES: dict[tuple[DraftWorkflowState, DraftWorkflowState], set[str]] = {
    ("Draft", "Submitted"): {"editor", "admin", "super_admin"},
    ("Submitted", "In review"): {"editor", "admin", "super_admin"},
    ("In review", "Approved"): {"admin", "super_admin"},
    ("In review", "Rejected"): {"admin", "super_admin"},
    ("Approved", "Published"): {"admin", "super_admin"},
    ("Rejected", "Draft"): {"editor", "admin", "super_admin"},
    ("Published", "Archived"): {"admin", "super_admin"},
}


def validate_draft_workflow_transition(
    current: DraftWorkflowState,
    target: DraftWorkflowState,
    role: str,
    *,
    actor_id: int,
    submitted_by: int | None,
    note: str | None = None,
) -> list[str]:
    if target not in DRAFT_WORKFLOW_TRANSITIONS[current]:
        return [f"Chuyển trạng thái {current}→{target} không hợp lệ."]
    errors: list[str] = []
    if role not in DRAFT_WORKFLOW_ROLES.get((current, target), set()):
        errors.append(f"Vai trò {role} không được chuyển {current}→{target}.")
    if target in {"In review", "Approved", "Rejected", "Published"}:
        if submitted_by is None:
            errors.append("Bản nháp chưa được gửi để review.")
        elif actor_id == submitted_by:
            errors.append("Người gửi không thể tự review, approve hoặc publish.")
    if target == "Rejected" and not (note or "").strip():
        errors.append("Khi từ chối cần ghi rõ lý do.")
    return errors

ALLOWED_TRANSITIONS: dict[ContentState, set[ContentState]] = {
    "EXTRACTED": {"NEEDS_REVIEW"},
    "NEEDS_REVIEW": {"IN_REVIEW", "REJECTED"},
    "IN_REVIEW": {"NEEDS_CORRECTION", "APPROVED", "REJECTED"},
    "NEEDS_CORRECTION": {"IN_REVIEW"},
    "APPROVED": {"PUBLISHED", "NEEDS_CORRECTION"},
    "PUBLISHED": {"ARCHIVED"},
    "REJECTED": set(),
    "ARCHIVED": set(),
}

ROLE_TRANSITIONS: dict[tuple[ContentState, ContentState], set[str]] = {
    ("EXTRACTED", "NEEDS_REVIEW"): {"editor", "admin", "super_admin"},
    ("NEEDS_REVIEW", "IN_REVIEW"): {"editor", "admin", "super_admin"},
    ("NEEDS_REVIEW", "REJECTED"): {"admin", "super_admin"},
    ("IN_REVIEW", "NEEDS_CORRECTION"): {"editor", "admin", "super_admin"},
    ("IN_REVIEW", "APPROVED"): {"admin", "super_admin"},
    ("IN_REVIEW", "REJECTED"): {"admin", "super_admin"},
    ("NEEDS_CORRECTION", "IN_REVIEW"): {"editor", "admin", "super_admin"},
    ("APPROVED", "PUBLISHED"): {"admin", "super_admin"},
    ("APPROVED", "NEEDS_CORRECTION"): {"admin", "super_admin"},
    ("PUBLISHED", "ARCHIVED"): {"admin", "super_admin"},
}


def validate_transition(
    current: ContentState,
    target: ContentState,
    role: str,
    *,
    reviewer_id: int | None = None,
    creator_id: int | None = None,
) -> list[str]:
    errors: list[str] = []
    if target not in ALLOWED_TRANSITIONS[current]:
        errors.append(f"Chuyển trạng thái {current}→{target} không hợp lệ.")
        return errors
    if role not in ROLE_TRANSITIONS.get((current, target), set()):
        errors.append(f"Vai trò {role} không được chuyển {current}→{target}.")
    if (
        target in {"IN_REVIEW", "APPROVED", "PUBLISHED"}
        and reviewer_id is not None
        and creator_id is not None
        and reviewer_id == creator_id
    ):
        errors.append("Người tạo không thể tự review/approve/publish.")
    return errors


def citation_key(citation: dict) -> tuple:
    return (
        citation.get("source_id"),
        citation.get("document_id"),
        citation.get("page_id"),
        citation.get("passage_id"),
    )


def valid_citation(citation: dict) -> bool:
    return all(citation.get(field) is not None for field in (
        "source_id",
        "document_id",
        "page_id",
        "passage_id",
    ))


def validate_publication(
    *,
    state: ContentState,
    citations: Iterable[dict],
    unresolved_conflicts: Iterable[dict],
) -> list[str]:
    errors: list[str] = []
    citations = list(citations)
    conflicts = list(unresolved_conflicts)
    if state != "PUBLISHED":
        errors.append("Chỉ trạng thái PUBLISHED mới được public.")
    if not citations:
        errors.append("Nội dung published cần ít nhất một citation.")
    if any(not valid_citation(citation) for citation in citations):
        errors.append("Có citation thiếu source/document/page/passage.")
    if conflicts:
        errors.append("Còn nguồn mâu thuẫn chưa xử lý.")
    return errors


def can_publish(
    *,
    state: ContentState,
    role: str,
    citations: Iterable[dict],
    unresolved_conflicts: Iterable[dict],
) -> list[str]:
    errors = validate_publication(
        state="APPROVED",
        citations=citations,
        unresolved_conflicts=unresolved_conflicts,
    )
    errors = [error for error in errors if error != "Chỉ trạng thái PUBLISHED mới được public."]
    if role not in {"admin", "super_admin"}:
        errors.append("Chỉ admin/super_admin được publish.")
    if state != "APPROVED":
        errors.append("Chỉ APPROVED mới được publish.")
    return errors


def public_visible(state: ContentState) -> bool:
    return state == "PUBLISHED"


def revision_preserves_provenance(before: Iterable[dict], after: Iterable[dict]) -> bool:
    before_keys = {citation_key(citation) for citation in before}
    after_keys = {citation_key(citation) for citation in after}
    return before_keys <= after_keys
