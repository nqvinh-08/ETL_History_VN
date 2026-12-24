"""Mô hình dữ liệu trích xuất và interface Adapter mở rộng cho nhiều loại tài liệu."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Any


@dataclass
class ExtractedTable:
    """Một bảng biểu được phát hiện và trích xuất từ trang PDF."""
    file_page: int
    headers: List[str]
    rows: List[List[str]]
    raw_lines: List[str] = field(default_factory=list)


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

    @property
    def total_tables(self) -> int:
        return sum(len(p.tables) for p in self.pages)


class DocumentAdapter(ABC):
    """Interface cho các bộ xử lý (adapter) theo cấu trúc tài liệu."""

    name: str = "base"

    @abstractmethod
    def can_handle(self, raw_pages: List[str], metadata: DocumentMetadata) -> float:
        """Trả về điểm phù hợp [0.0 .. 1.0] để tự động chọn adapter mà không hardcode tên file."""

    @abstractmethod
    def parse_pages(self, raw_pages: List[str], metadata: DocumentMetadata) -> List[ExtractedPage]:
        """Phân tích các trang thô thành danh sách ExtractedPage."""
