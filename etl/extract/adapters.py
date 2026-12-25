"""Các Adapter xử lý tài liệu PDF theo cấu trúc khác nhau (không hardcode tên file)."""
from collections import Counter
import re
from typing import List, Optional, Tuple

from etl.extract.base import DocumentAdapter, DocumentMetadata, DroppedItem, ExtractedPage, ExtractedTable


PAGE_NUM_RE = re.compile(r"^(?:Trang\s*)?(\d{1,4})(?:\s*/\s*\d{1,4})?$", re.IGNORECASE)
FOOTNOTE_RE = re.compile(r"^(?:\[\d+\]|\d{1,2}[.,)])\s+.*(?:Sđd|Sdd|Nxb|NXB|tr\.|trang\s+\d|ibid)", re.IGNORECASE)
FOOTNOTE_NUM_START_RE = re.compile(r"^(?:\[\d{1,2}\]|\d{1,2}[.,)])\s+\S+")
FOOTNOTE_OCR_I_START_RE = re.compile(r"^[Il]\.\s+[a-zà-ỹA-ZĐÂĂÊÔƠƯ][a-zà-ỹ]+")
FOOTNOTE_MARKER_IN_BODY_RE = re.compile(r"(?:\.1\b|\b1$)")
CHAPTER_HEADER_LINE_RE = re.compile(r"^(?:CHƯƠNG|Chương|PHẦN|Phần)\s+[IVXLC\d]+\b")
TABLE_COL_SPLIT_RE = re.compile(r"\s{3,}|\t+|\s*\|\s*")


def _split_table_cols(line: str) -> List[str]:
    """Tách cột bảng biểu; tránh coi văn xuôi có khoảng trắng đôi là bảng."""
    s = line.strip()
    if not s:
        return []
    cols = [c.strip() for c in TABLE_COL_SPLIT_RE.split(s) if c.strip()]
    if len(cols) < 2:
        return []
    if "\t" not in s and "|" not in s:
        # Nếu chỉ tách bằng khoảng trắng (>=3 spaces), yêu cầu >= 3 cột hoặc có ít nhất 1 ô ngắn (<= 35 ký tự)
        if len(cols) == 2 and all(len(c) > 35 for c in cols):
            return []
    return cols


def detect_tables_in_lines(lines: List[str], file_page: int) -> Tuple[List[ExtractedTable], set[int]]:
    """Phát hiện các khối bảng biểu (cách nhau bởi >=3 khoảng trắng, tab, hoặc dấu |) trên 1 trang."""
    tables: List[ExtractedTable] = []
    consumed_indices: set[int] = set()

    i = 0
    while i < len(lines):
        cols = _split_table_cols(lines[i])
        if len(cols) >= 2:
            block_indices = [i]
            block_rows = [cols]
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if not nxt:
                    break
                nxt_cols = _split_table_cols(nxt)
                if len(nxt_cols) >= 2:
                    block_indices.append(j)
                    block_rows.append(nxt_cols)
                    j += 1
                else:
                    break
            # Cần ít nhất 2 dòng nhiều cột mới coi là một bảng hợp lệ
            if len(block_rows) >= 2:
                headers = block_rows[0]
                data_rows = block_rows[1:]
                tables.append(
                    ExtractedTable(
                        file_page=file_page,
                        headers=headers,
                        rows=data_rows,
                        raw_lines=[lines[idx].strip() for idx in block_indices],
                    )
                )
                consumed_indices.update(block_indices)
                i = j
                continue
        i += 1
    return tables, consumed_indices


def _detect_running_headers(raw_pages: List[str]) -> set[str]:
    """Tự động phát hiện dòng tiêu đề/chân trang lặp lại (>= 30% số trang hoặc >= 2 lần ở đầu/cuối trang dạng header)."""
    if len(raw_pages) < 2:
        return set()
    counter: Counter[str] = Counter()
    for page in raw_pages:
        lines = [l.strip() for l in page.splitlines() if l.strip()]
        if not lines:
            continue
        candidates = {lines[0]}
        if len(lines) > 1:
            candidates.add(lines[-1])
        for c in candidates:
            if 4 <= len(c) <= 120 and not PAGE_NUM_RE.fullmatch(c):
                counter[c] += 1
    threshold = max(3, int(len(raw_pages) * 0.3))
    headers = {line for line, cnt in counter.items() if cnt >= threshold}
    for line, cnt in counter.items():
        if cnt >= 2 and (CHAPTER_HEADER_LINE_RE.match(line) or line.isupper()):
            headers.add(line)
    return headers


def _extract_printed_page(lines: List[str], fallback_page: int) -> Tuple[Optional[int], Optional[str], List[str]]:
    """Tách số trang in ở đầu hoặc cuối trang nếu có; trả về None nếu trang không có số trang in."""
    if not lines:
        return None, None, lines

    for idx in (-1, 0):
        candidate = lines[idx].strip()
        m = PAGE_NUM_RE.fullmatch(candidate)
        if m:
            num = int(m.group(1))
            if 1 <= num <= 5000:
                rem = lines[:-1] if idx == -1 else lines[1:]
                return num, candidate, rem
    return None, None, lines


def _split_footnotes(lines: List[str]) -> Tuple[List[str], List[str]]:
    """Tách phần chú thích cuối trang (footnotes) ra khỏi phần thân văn bản; không nhầm tiêu đề mục 'I. ...'."""
    cut = len(lines)
    half_idx = max(1, len(lines) // 2)
    has_strong_footnote_boundary = any(
        FOOTNOTE_RE.match(line.strip())
        or (i + 1 < len(lines) and re.match(r"^[-_]{5,}$", line.strip()))
        for i, line in enumerate(lines)
    )
    for i, line in enumerate(lines):
        s = line.strip()
        if FOOTNOTE_RE.match(s):
            cut = i
            break
        if re.match(r"^[-_]{5,}$", s) and i + 1 < len(lines):
            cut = i + 1
            break
        if i >= half_idx and not s.isupper():
            if FOOTNOTE_NUM_START_RE.match(s) and not has_strong_footnote_boundary:
                cut = i
                break
            if FOOTNOTE_OCR_I_START_RE.match(s):
                prev_text = " ".join(l.strip() for l in lines[:i])
                has_marker = bool(FOOTNOTE_MARKER_IN_BODY_RE.search(prev_text))
                looks_like_sentence = len(s) > 45 and ("." in s[2:] or "," in s[2:])
                if has_marker and looks_like_sentence:
                    cut = i
                    break
    return lines[:cut], lines[cut:]


class GenericHistoryBookAdapter(DocumentAdapter):
    """Adapter tổng quát cho sách/tài liệu lịch sử dạng văn xuôi kết hợp bảng biểu."""

    name = "generic_history_book"

    def can_handle(self, raw_pages: List[str], metadata: DocumentMetadata) -> float:
        return 0.6

    def parse_pages(self, raw_pages: List[str], metadata: DocumentMetadata) -> List[ExtractedPage]:
        running_headers = _detect_running_headers(raw_pages)
        extracted: List[ExtractedPage] = []

        for idx, raw_page in enumerate(raw_pages, start=1):
            raw_lines = [l.rstrip() for l in raw_page.splitlines() if l.strip()]
            dropped: List[DroppedItem] = []
            lines: List[str] = []
            for l in raw_lines:
                if l.strip() in running_headers:
                    dropped.append(DroppedItem(stage="extract", file_page=idx, reason="running_header", content_preview=l.strip()[:120]))
                else:
                    lines.append(l)

            printed_page, printed_label, lines = _extract_printed_page(lines, idx)
            body_lines, footnote_lines = _split_footnotes(lines)
            tables, _ = detect_tables_in_lines(body_lines, file_page=idx)

            body = re.sub(r"\s+", " ", " ".join(l.strip() for l in body_lines)).strip()
            footnotes = re.sub(r"\s+", " ", " ".join(l.strip() for l in footnote_lines)).strip()

            extracted.append(
                ExtractedPage(
                    file_page=idx,
                    printed_page=printed_page,
                    printed_page_label=printed_label,
                    body=body,
                    footnotes=footnotes,
                    raw_text=raw_page,
                    tables=tables,
                    dropped_logs=dropped,
                )
            )
        return extracted


class TabularTimelineAdapter(DocumentAdapter):
    """Adapter chuyên biệt cho tài liệu dạng bảng niên biểu / danh mục sự kiện theo cột."""

    name = "tabular_timeline"

    def can_handle(self, raw_pages: List[str], metadata: DocumentMetadata) -> float:
        total_lines = 0
        tabular_lines = 0
        for page in raw_pages[:10]:
            for line in page.splitlines():
                s = line.strip()
                if not s:
                    continue
                total_lines += 1
                cols = _split_table_cols(s)
                if len(cols) >= 2:
                    tabular_lines += 1
        if total_lines == 0:
            return 0.0
        ratio = tabular_lines / total_lines
        return 0.9 if ratio >= 0.45 else 0.2

    def parse_pages(self, raw_pages: List[str], metadata: DocumentMetadata) -> List[ExtractedPage]:
        running_headers = _detect_running_headers(raw_pages)
        extracted: List[ExtractedPage] = []

        for idx, raw_page in enumerate(raw_pages, start=1):
            raw_lines = [l.rstrip() for l in raw_page.splitlines() if l.strip()]
            dropped: List[DroppedItem] = []
            lines: List[str] = []
            for l in raw_lines:
                if l.strip() in running_headers:
                    dropped.append(DroppedItem(stage="extract", file_page=idx, reason="running_header", content_preview=l.strip()[:120]))
                else:
                    lines.append(l)

            printed_page, printed_label, lines = _extract_printed_page(lines, idx)
            tables, _ = detect_tables_in_lines(lines, file_page=idx)
            # Giữ toàn bộ dòng trong body để không bị mất chữ khi extract_pdf_document thay p.tables bằng bbox_tables
            body = re.sub(r"\s+", " ", " ".join(l.strip() for l in lines)).strip()

            extracted.append(
                ExtractedPage(
                    file_page=idx,
                    printed_page=printed_page,
                    printed_page_label=printed_label,
                    body=body,
                    footnotes="",
                    raw_text=raw_page,
                    tables=tables,
                    dropped_logs=dropped,
                )
            )
        return extracted


class AdapterRegistry:
    """Quản lý và tự động chọn Adapter phù hợp nhất cho từng file PDF."""

    def __init__(self, adapters: Optional[List[DocumentAdapter]] = None) -> None:
        self._adapters: List[DocumentAdapter] = adapters or [
            TabularTimelineAdapter(),
            GenericHistoryBookAdapter(),
        ]

    def register(self, adapter: DocumentAdapter) -> None:
        self._adapters.append(adapter)

    def select_adapter(self, raw_pages: List[str], metadata: DocumentMetadata) -> DocumentAdapter:
        best_adapter = self._adapters[-1]
        best_score = -1.0
        for adapter in self._adapters:
            score = adapter.can_handle(raw_pages, metadata)
            if score > best_score:
                best_score = score
                best_adapter = adapter
        return best_adapter
