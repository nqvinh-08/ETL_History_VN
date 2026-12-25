"""Mô hình dữ liệu trích xuất và interface Adapter mở rộng cho nhiều loại tài liệu."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any


@dataclass
class ExtractedTable:
    """Một bảng biểu được phát hiện và trích xuất từ trang PDF."""
    file_page: int
    headers: List[str]
    rows: List[List[str]]
    raw_lines: List[str] = field(default_factory=list)


@dataclass
class DroppedItem:
    """Ghi nhận nội dung bị loại bỏ kèm lý do để kiểm toán, tránh mất dữ liệu âm thầm."""
    stage: str
    file_page: Optional[int]
    reason: str
    content_preview: str


@dataclass
class ExtractedPage:
    """Nội dung một trang tài liệu sau khi trích xuất và tách cấu trúc."""
    file_page: int
    printed_page: Optional[int]
    printed_page_label: Optional[str]
    body: str
    footnotes: str = ""
    raw_text: str = ""
    tables: List[ExtractedTable] = field(default_factory=list)
    dropped_logs: List[DroppedItem] = field(default_factory=list)


@dataclass
class ChunkPageSpan:
    """Ánh xạ khoảng vị trí ký tự [start_char, end_char) trong chunk về trang PDF gốc."""
    start_char: int
    end_char: int
    file_page: int
    printed_page: Optional[int]


@dataclass
class ExtractedChunk:
    """Một chunk văn bản ngữ nghĩa (theo chương/đời vua, giới hạn ~1.500-2.500 từ + overlap)."""
    chunk_index: int
    section_heading: Optional[str]
    reign_or_dynasty: Optional[str]
    text: str
    word_count: int
    start_file_page: int
    end_file_page: int
    start_printed_page: Optional[int]
    end_printed_page: Optional[int]
    overlap_word_count: int = 0
    page_spans: List[ChunkPageSpan] = field(default_factory=list)

    def locate_page(self, char_offset: int) -> Tuple[int, Optional[int]]:
        """Tìm (file_page, printed_page) tương ứng với vị trí ký tự trong chunk.text."""
        for span in self.page_spans:
            if span.start_char <= char_offset < span.end_char:
                return span.file_page, span.printed_page
        if self.page_spans:
            last = self.page_spans[-1]
            return last.file_page, last.printed_page
        return self.start_file_page, self.start_printed_page


@dataclass
class DocumentMetadata:
    """Thông tin thư mục và kỹ thuật của file PDF nguồn."""
    file_name: str
    file_path: str
    file_hash: str
    file_size: int
    page_count: int
    title: str
    authors: Optional[str] = None
    publisher: Optional[str] = None
    edition: Optional[str] = None
    published_year: Optional[int] = None
    url: Optional[str] = None


@dataclass
class ExtractedDocument:
    """Kết quả hoàn chỉnh của giai đoạn Extract cho 1 file PDF."""
    metadata: DocumentMetadata
    adapter_name: str
    pages: List[ExtractedPage] = field(default_factory=list)
    chunks: List[ExtractedChunk] = field(default_factory=list)
    font_warnings: List[str] = field(default_factory=list)
    dropped_logs: List[DroppedItem] = field(default_factory=list)

    @property
    def total_tables(self) -> int:
        return sum(len(p.tables) for p in self.pages)

    @property
    def total_chunks(self) -> int:
        return len(self.chunks)


class DocumentAdapter(ABC):
    """Interface cho các bộ xử lý (adapter) theo cấu trúc tài liệu."""

    name: str = "base"

    @abstractmethod
    def can_handle(self, raw_pages: List[str], metadata: DocumentMetadata) -> float:
        """Trả về điểm phù hợp [0.0 .. 1.0] để tự động chọn adapter mà không hardcode tên file."""

    @abstractmethod
    def parse_pages(self, raw_pages: List[str], metadata: DocumentMetadata) -> List[ExtractedPage]:
        """Phân tích các trang thô thành danh sách ExtractedPage."""
