import pytest

from app.content_workflow import (
    can_publish,
    public_visible,
    revision_preserves_provenance,
    validate_draft_workflow_transition,
    validate_publication,
    validate_transition,
)


VALID_CITATION = {
    "source_id": 1,
    "document_id": 2,
    "page_id": 3,
    "passage_id": 4,
}


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("PUBLISHED", True),
        ("APPROVED", False),
        ("NEEDS_REVIEW", False),
        ("REJECTED", False),
        ("ARCHIVED", False),
    ],
)
def test_only_published_is_public_visible(state, expected):
    assert public_visible(state) is expected


def test_valid_transitions_require_role_and_separation_of_duties():
    assert validate_transition("EXTRACTED", "NEEDS_REVIEW", "editor") == []
    assert "Vai trò" in validate_transition("IN_REVIEW", "APPROVED", "editor")[0]
    assert "Người tạo" in validate_transition(
        "NEEDS_REVIEW",
        "IN_REVIEW",
        "editor",
        reviewer_id=7,
        creator_id=7,
    )[0]


def test_invalid_transition_and_viewer_are_rejected():
    assert validate_transition("PUBLISHED", "APPROVED", "super_admin")
    assert validate_transition("NEEDS_REVIEW", "IN_REVIEW", "viewer")


def test_publication_requires_citation_and_no_unresolved_conflict():
    assert validate_publication(
        state="PUBLISHED",
        citations=[VALID_CITATION],
        unresolved_conflicts=[],
    ) == []
    errors = validate_publication(
        state="PUBLISHED",
        citations=[{"source_id": 1}],
        unresolved_conflicts=[{"id": 9}],
    )
    assert "citation thiếu" in " ".join(errors)
    assert "mâu thuẫn" in " ".join(errors)


def test_non_published_and_missing_citation_not_public():
    assert "Chỉ trạng thái PUBLISHED" in validate_publication(
        state="APPROVED",
        citations=[VALID_CITATION],
        unresolved_conflicts=[],
    )[0]
    assert "ít nhất một citation" in validate_publication(
        state="PUBLISHED",
        citations=[],
        unresolved_conflicts=[],
    )[0]


def test_publish_role_and_approved_state():
    assert can_publish(
        state="APPROVED",
        role="admin",
        citations=[VALID_CITATION],
        unresolved_conflicts=[],
    ) == []
    errors = can_publish(
        state="NEEDS_REVIEW",
        role="editor",
        citations=[],
        unresolved_conflicts=[{"id": 1}],
    )
    assert any("admin/super_admin" in error for error in errors)
    assert any("APPROVED" in error for error in errors)


def test_revision_must_not_drop_existing_provenance():
    before = [VALID_CITATION]
    assert revision_preserves_provenance(before, [VALID_CITATION, {"source_id": 9, "document_id": 10, "page_id": 11, "passage_id": 12}])
    assert not revision_preserves_provenance(before, [])


def test_content_draft_workflow_transitions_cover_review_and_publication():
    assert validate_draft_workflow_transition(
        "Draft", "Submitted", "editor", actor_id=4, submitted_by=None
    ) == []
    assert validate_draft_workflow_transition(
        "Submitted", "In review", "admin", actor_id=5, submitted_by=4
    ) == []
    assert validate_draft_workflow_transition(
        "In review", "Approved", "admin", actor_id=5, submitted_by=4
    ) == []
    assert validate_draft_workflow_transition(
        "Approved", "Published", "super_admin", actor_id=6, submitted_by=4
    ) == []
    assert validate_draft_workflow_transition(
        "Published", "Archived", "admin", actor_id=6, submitted_by=4
    ) == []


def test_content_draft_workflow_rejects_bad_roles_self_review_and_unexplained_rejection():
    assert validate_draft_workflow_transition(
        "Draft", "Submitted", "viewer", actor_id=4, submitted_by=None
    )
    assert validate_draft_workflow_transition(
        "Submitted", "In review", "editor", actor_id=4, submitted_by=4
    )
    assert validate_draft_workflow_transition(
        "In review", "Approved", "editor", actor_id=5, submitted_by=4
    )
    assert "lý do" in validate_draft_workflow_transition(
        "In review", "Rejected", "admin", actor_id=5, submitted_by=4
    )[0]
    assert validate_draft_workflow_transition(
        "Archived", "Draft", "super_admin", actor_id=6, submitted_by=4
    )
