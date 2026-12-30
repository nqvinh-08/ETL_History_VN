from app.data_quality import (
    duplicate_name_candidates,
    normalize_entity_name,
    validate_citation,
    validate_historical_date,
    validate_provenance_traversal,
    validate_relation,
)


def test_normalized_duplicate_candidates_do_not_auto_merge():
    records = [{"name": "Sông Cái"}, {"name": "sông cái"}, {"name": "Khác"}]

    assert normalize_entity_name("  Sông   Cái ") == "sông cái"
    assert duplicate_name_candidates(records, "name") == [["Sông Cái", "sông cái"]]


def test_historical_dates_allow_unknowns_and_reject_contradictions():
    assert validate_historical_date(start_year=None, end_year=None) == []
    assert "start_year lớn hơn end_year." in validate_historical_date(
        start_year=150,
        end_year=100,
    )
    assert "start_month không hợp lệ." in validate_historical_date(
        start_year=100,
        end_year=100,
        start_month=13,
    )


def test_relation_validation_rejects_self_and_unknown_type():
    assert validate_relation(
        source_id=1,
        target_id=1,
        relation_type="precedes",
        allowed_types=["precedes"],
    ) == ["Relation không được tự tham chiếu.",]
    assert "Relation type không hợp lệ." in validate_relation(
        source_id=1,
        target_id=2,
        relation_type="unknown",
        allowed_types=["precedes", "causes"],
    )


def test_citation_validation_requires_source_document_and_page_match():
    assert validate_citation(
        source_id=None,
        document_id=None,
        file_page=None,
        document_page_valid=False,
    ) == [
        "Citation thiếu source.",
        "Citation thiếu document.",
        "Citation thiếu file_page hợp lệ.",
    ]
    assert "Citation không trỏ tới page thuộc document/source." in validate_citation(
        source_id=1,
        document_id=2,
        file_page=3,
        document_page_valid=False,
    )


def test_provenance_traversal_requires_every_link():
    assert validate_provenance_traversal(
        entity_id=1,
        citation_id=None,
        passage_id=3,
        page_id=4,
        document_id=5,
        source_id=6,
    ) == ["Chuỗi provenance entity→citation→passage→page→document→source không đầy đủ."]
    assert validate_provenance_traversal(
        entity_id=1,
        citation_id=2,
        passage_id=3,
        page_id=4,
        document_id=5,
        source_id=6,
    ) == []
