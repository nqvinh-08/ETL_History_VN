"""Module Extract: đọc PDF, chọn adapter và chuẩn hóa cấu trúc trang/bảng."""
from pathlib import Path
from typing import Dict, Any, Optional

from etl.extract.adapters import AdapterRegistry
from etl.extract.base import ExtractedDocument
from etl.extract.pdf_reader import read_document_raw


def extract_pdf_document(
    file_path: Path,
    registry: Optional[AdapterRegistry] = None,
    metadata_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
) -> ExtractedDocument:
    """Trích xuất toàn bộ trang, bảng biểu và metadata từ 1 file PDF."""
    reg = registry or AdapterRegistry()
    metadata, raw_pages = read_document_raw(file_path, metadata_overrides=metadata_overrides)
    adapter = reg.select_adapter(raw_pages, metadata)
    pages = adapter.parse_pages(raw_pages, metadata)
    return ExtractedDocument(
        metadata=metadata,
        adapter_name=adapter.name,
        pages=pages,
    )
