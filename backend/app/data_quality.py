import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping


def normalize_entity_name(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    return " ".join(normalized.strip().casefold().split())


def duplicate_name_candidates(records: Iterable[Mapping[str, object]], name_field: str) -> list[list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for record in records:
        value = record.get(name_field)
        if isinstance(value, str):
            normalized = normalize_entity_name(value)
            if normalized:
                groups[normalized].append(value)
    return [sorted(set(values)) for values in groups.values() if len(values) > 1]


def validate_historical_date(
    *,
    start_year: int | None,
    end_year: int | None,
    start_month: int | None = None,
    end_month: int | None = None,
    start_day: int | None = None,
    end_day: int | None = None,
) -> list[str]:
    errors: list[str] = []
    for name, year in (("start_year", start_year), ("end_year", end_year)):
        if year is not None and year < -3000:
            errors.append(f"{name} ngoài phạm vi hỗ trợ.")
    for name, month in (("start_month", start_month), ("end_month", end_month)):
        if month is not None and not 1 <= month <= 12:
            errors.append(f"{name} không hợp lệ.")
    for name, day in (("start_day", start_day), ("end_day", end_day)):
        if day is not None and not 1 <= day <= 31:
            errors.append(f"{name} không hợp lệ.")
    if start_year is not None and end_year is not None and start_year > end_year:
        errors.append("start_year lớn hơn end_year.")
    if (
        start_year is not None
        and end_year is not None
        and start_year == end_year
        and start_month is not None
        and end_month is not None
        and start_month > end_month
    ):
        errors.append("start_month lớn hơn end_month.")
    return errors


def validate_relation(
    *,
    source_id: int,
    target_id: int,
    relation_type: str,
    allowed_types: Iterable[str],
) -> list[str]:
    errors: list[str] = []
    if source_id == target_id:
        errors.append("Relation không được tự tham chiếu.")
    if relation_type not in set(allowed_types):
        errors.append("Relation type không hợp lệ.")
    return errors


def validate_citation(
    *,
    source_id: int | None,
    document_id: int | None,
    file_page: int | None,
    document_page_valid: bool,
) -> list[str]:
    errors: list[str] = []
    if source_id is None:
        errors.append("Citation thiếu source.")
    if document_id is None:
        errors.append("Citation thiếu document.")
    if file_page is None or file_page < 1:
        errors.append("Citation thiếu file_page hợp lệ.")
    if source_id is not None and document_id is not None and file_page is not None and not document_page_valid:
        errors.append("Citation không trỏ tới page thuộc document/source.")
    return errors


def validate_provenance_traversal(
    *,
    entity_id: int | None,
    citation_id: int | None,
    passage_id: int | None,
    page_id: int | None,
    document_id: int | None,
    source_id: int | None,
) -> list[str]:
    ids = (entity_id, citation_id, passage_id, page_id, document_id, source_id)
    if any(identifier is None for identifier in ids):
        return ["Chuỗi provenance entity→citation→passage→page→document→source không đầy đủ."]
    return []
