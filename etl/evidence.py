"""Tạo các đoạn bằng chứng nội bộ có liên kết về PDF nguồn và trang."""
from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
import unicodedata

from etl.extract.base import ExtractedDocument


@dataclass(frozen=True)
class SourcePassage:
    id: Optional[int]
    document_id: Optional[int]
    source_file_hash: str
    file_page: int
    printed_page: Optional[int]
    chapter_heading: Optional[str]
    section_heading: Optional[str]
    passage_no: int
    text: str
    source_title: Optional[str] = None


def _is_chapter_heading(heading: str) -> bool:
    return bool(re.match(r"^(?:chương|phần|quyển|tập)\s+", heading.strip(), re.IGNORECASE))


def _page_headings(document: ExtractedDocument) -> Dict[int, Tuple[Optional[str], Optional[str]]]:
    headings_by_page: Dict[int, Tuple[Optional[str], Optional[str]]] = {}
    chapter_heading: Optional[str] = None
    section_heading: Optional[str] = None

    for chunk in sorted(document.chunks, key=lambda item: item.chunk_index):
        heading = chunk.section_heading or chunk.reign_or_dynasty
        if heading:
            section_heading = heading
            if _is_chapter_heading(heading):
                chapter_heading = heading
        for file_page in range(chunk.start_file_page, chunk.end_file_page + 1):
            headings_by_page.setdefault(file_page, (chapter_heading, section_heading))

    return headings_by_page


def _split_passages(text: str, max_chars: int) -> List[str]:
    source = text.strip()
    if not source:
        return []

    sentences = re.split(r"(?<=[.!?])\s+", source)
    passages: List[str] = []
    current = ""
    for sentence in sentences:
        remaining = sentence
        while len(remaining) > max_chars:
            split_at = remaining.rfind(" ", 0, max_chars + 1)
            if split_at <= 0:
                split_at = max_chars
            piece = remaining[:split_at].strip()
            if current:
                passages.append(current)
                current = ""
            if piece:
                passages.append(piece)
            remaining = remaining[split_at:].strip()
        if not remaining:
            continue
        candidate = f"{current} {remaining}".strip() if current else remaining
        if current and len(candidate) > max_chars:
            passages.append(current)
            current = remaining
        else:
            current = candidate

    if current:
        passages.append(current)
    return passages


def extract_source_passages(
    document: ExtractedDocument,
    max_chars: int = 1200,
    chapter_ranges: Sequence[Tuple[int, int, str]] = (),
) -> List[SourcePassage]:
    """Tạo các đoạn từ body, giữ trang in/file và heading; không đưa chú thích vào evidence."""
    if max_chars <= 0:
        raise ValueError("max_chars phải lớn hơn 0.")
    for first_page, last_page, chapter_name in chapter_ranges:
        if first_page <= 0 or last_page < first_page or not chapter_name.strip():
            raise ValueError(f"Khoảng trang chương không hợp lệ: {(first_page, last_page, chapter_name)!r}.")

    headings_by_page = _page_headings(document)
    passages: List[SourcePassage] = []
    for page in document.pages:
        chapter_heading, section_heading = headings_by_page.get(page.file_page, (None, None))
        if page.printed_page is not None and chapter_ranges:
            chapter_heading = next(
                (
                    name for first_page, last_page, name in chapter_ranges
                    if first_page <= page.printed_page <= last_page
                ),
                None,
            )
        for passage_no, text in enumerate(_split_passages(page.body, max_chars), start=1):
            passages.append(
                SourcePassage(
                    id=None,
                    document_id=None,
                    source_file_hash=document.metadata.file_hash,
                    file_page=page.file_page,
                    printed_page=page.printed_page,
                    chapter_heading=chapter_heading,
                    section_heading=section_heading,
                    passage_no=passage_no,
                    text=text,
                    source_title=document.metadata.title,
                )
            )
    return passages


def load_source_passages(
    db: Any,
    chapter_heading: Optional[str] = None,
    source_file_hash: Optional[str] = None,
) -> List[SourcePassage]:
    filters = []
    params = []
    if chapter_heading is not None:
        filters.append("chapter_heading = %s")
        params.append(chapter_heading)
    if source_file_hash is not None:
        filters.append("source_file_hash = %s")
        params.append(source_file_hash)
    where_clause = f"where {' and '.join(filters)} " if filters else ""
    rows = db.fetchall(
        "select p.id, p.document_id, p.source_file_hash, p.file_page, p.printed_page, "
        "p.chapter_heading, p.section_heading, p.passage_no, p.text, "
        "coalesce(d.title, d.file_name) from raw.source_passages p "
        "join raw.pdf_documents d on d.id = p.document_id "
        f"{where_clause}"
        "order by p.source_file_hash, p.document_id, p.file_page, p.passage_no",
        tuple(params),
    )
    return [SourcePassage(*row) for row in rows]


def _fold_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def select_figure_evidence(
    passages: Sequence[SourcePassage],
    figure_name: str,
) -> List[SourcePassage]:
    """Lấy các đoạn nêu tên nhân vật và chuỗi lân cận dùng đại từ ông/bà/ngài."""
    name = _fold_text(figure_name.strip())
    if not name:
        raise ValueError("Tên nhân vật không được để trống.")

    ordered = sorted(
        passages,
        key=lambda item: (
            item.source_file_hash,
            item.document_id if item.document_id is not None else -1,
            item.file_page,
            item.passage_no,
        ),
    )
    matches = [
        index for index, passage in enumerate(ordered)
        if name in _fold_text(passage.text)
    ]
    selected = set(matches)
    pronoun_pattern = re.compile(r"\b(?:ông|bà|ngài)\b", re.IGNORECASE)

    for index in matches:
        for direction in (-1, 1):
            neighbor_index = index + direction
            while 0 <= neighbor_index < len(ordered):
                neighbor = ordered[neighbor_index]
                if (
                    neighbor.source_file_hash != ordered[index].source_file_hash
                    or neighbor.document_id != ordered[index].document_id
                    or neighbor.chapter_heading != ordered[index].chapter_heading
                    or not pronoun_pattern.search(neighbor.text)
                ):
                    break
                selected.add(neighbor_index)
                neighbor_index += direction

    return [ordered[index] for index in sorted(selected)]
