"""Các Adapter xử lý tài liệu PDF theo cấu trúc khác nhau (không hardcode tên file)."""
from collections import Counter
import re
from typing import List, Optional, Tuple

from etl.extract.base import DocumentAdapter, DocumentMetadata, ExtractedPage, ExtractedTable


PAGE_NUM_RE = re.compile(r"^(?:Trang\s*)?(\d{1,4})(?:\s*/\s*\d{1,4})?$", re.IGNORECASE)
FOOTNOTE_RE = re.compile(r"^(?:\[\d+\]|\d{1,2}[.,)])\s+.*(?:Sđd|Sdd|Nxb|NXB|tr\.|trang\s+\d|ibid)", re.IGNORECASE)
TABLE_COL_SPLIT_RE = re.compile(r"\s{2,}|\t+|\s*\|\s*")


def detect_tables_in_lines(lines: List[str], file_page: int) -> Tuple[List[ExtractedTable], set[int]]:
    """Phát hiện các khối bảng biểu (cách nhau bởi >=2 khoảng trắng, tab, hoặc dấu |) trên 1 trang."""
    tables: List[ExtractedTable] = []
    consumed_indices: set[int] = set()

    i = 0
    while i < len(lines):
        cols = [c.strip() for c in TABLE_COL_SPLIT_RE.split(lines[i].strip()) if c.strip()]
        if len(cols) >= 2:
            block_indices = [i]
            block_rows = [cols]
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if not nxt:
                    break
                nxt_cols = [c.strip() for c in TABLE_COL_SPLIT_RE.split(nxt) if c.strip()]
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
    """Tự động phát hiện dòng tiêu đề/chân trang lặp lại trên nhiều trang (>= 30% số trang)."""
    if len(raw_pages) < 3:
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
    return {line for line, cnt in counter.items() if cnt >= threshold}


def _extract_printed_page(lines: List[str], fallback_page: int) -> Tuple[Optional[int], Optional[str], List[str]]:
    """Tách số trang in ở đầu hoặc cuối trang nếu có, trả về (printed_page, label, remaining_lines)."""
    if not lines:
        return fallback_page, str(fallback_page), lines

    for idx in (-1, 0):
        candidate = lines[idx].strip()
        m = PAGE_NUM_RE.fullmatch(candidate)
        if m:
            num = int(m.group(1))
            if 1 <= num <= 5000:
                rem = lines[:-1] if idx == -1 else lines[1:]
                return num, candidate, rem
    return fallback_page, str(fallback_page), lines


def _split_footnotes(lines: List[str]) -> Tuple[List[str], List[str]]:
    """Tách phần chú thích cuối trang (footnotes) ra khỏi phần thân văn bản."""
    cut = len(lines)
    for i, line in enumerate(lines):
        if FOOTNOTE_RE.match(line):
            cut = i
            break
        if re.match(r"^[-_]{5,}$", line) and i + 1 < len(lines):
            cut = i + 1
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
            lines = [l.rstrip() for l in raw_page.splitlines() if l.strip()]
            lines = [l for l in lines if l.strip() not in running_headers]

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
                cols = [c.strip() for c in TABLE_COL_SPLIT_RE.split(s) if c.strip()]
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
            lines = [l.rstrip() for l in raw_page.splitlines() if l.strip()]
            lines = [l for l in lines if l.strip() not in running_headers]

            printed_page, printed_label, lines = _extract_printed_page(lines, idx)
            tables, consumed = detect_tables_in_lines(lines, file_page=idx)
            non_table_lines = [lines[i].strip() for i in range(len(lines)) if i not in consumed]
            body = re.sub(r"\s+", " ", " ".join(non_table_lines)).strip()

            extracted.append(
                ExtractedPage(
                    file_page=idx,
                    printed_page=printed_page,
                    printed_page_label=printed_label,
                    body=body,
                    footnotes="",
                    raw_text=raw_page,
                    tables=tables,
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
