from typing import Literal


PageStatus = Literal[
    "text",
    "empty",
    "scan_ocr_needed",
    "ocr_failed",
    "extraction_failed",
]


def classify_page_status(
    *,
    extracted_text: str | None,
    extraction_error: str | None = None,
    ocr_status: Literal["not_attempted", "succeeded", "failed"] = "not_attempted",
    scan_likely: bool = False,
) -> PageStatus:
    if extraction_error:
        return "extraction_failed"
    text = extracted_text or ""
    if text.strip():
        return "text"
    if ocr_status == "failed":
        return "ocr_failed"
    if scan_likely:
        return "scan_ocr_needed"
    if ocr_status == "succeeded":
        return "empty"
    return "empty"


def validate_passage_provenance(
    *,
    passage_id: int | None,
    page_id: int | None,
    document_id: int | None,
    source_id: int | None,
) -> list[str]:
    if all(identifier is not None for identifier in (passage_id, page_id, document_id, source_id)):
        return []
    return ["Chuỗi provenance passage→page→document→source không đầy đủ."]


def validate_candidate_provenance(
    *,
    candidate_id: int | None,
    passage_id: int | None,
) -> list[str]:
    if candidate_id is not None and passage_id is not None:
        return []
    return ["Candidate không có reference passage nguồn."]


def duplicate_document_hash(hash_value: str | None, existing_hashes: set[str]) -> bool:
    return bool(hash_value and hash_value in existing_hashes)
