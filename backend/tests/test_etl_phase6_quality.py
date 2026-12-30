from etl.quality import (
    classify_page_status,
    duplicate_document_hash,
    validate_candidate_provenance,
    validate_passage_provenance,
)


def test_page_statuses_are_distinct():
    assert classify_page_status(extracted_text="Nội dung", scan_likely=True) == "text"
    assert classify_page_status(extracted_text=" ") == "empty"
    assert classify_page_status(extracted_text="", scan_likely=True) == "scan_ocr_needed"
    assert classify_page_status(extracted_text="", ocr_status="failed") == "ocr_failed"
    assert classify_page_status(extracted_text="", extraction_error="pdf damaged") == "extraction_failed"


def test_provenance_must_be_complete():
    assert validate_passage_provenance(
        passage_id=1,
        page_id=None,
        document_id=3,
        source_id=4,
    ) == ["Chuỗi provenance passage→page→document→source không đầy đủ."]
    assert validate_candidate_provenance(candidate_id=None, passage_id=2) == [
        "Candidate không có reference passage nguồn."
    ]


def test_document_hash_duplicate_detection():
    assert duplicate_document_hash("same", {"same"})
    assert not duplicate_document_hash("new", {"same"})
    assert not duplicate_document_hash(None, {"same"})
