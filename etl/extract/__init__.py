"""Module Extract: đọc PDF, chọn adapter, chuẩn hóa trang/bảng và chia chunk theo chương/đời vua."""
from pathlib import Path
from typing import Dict, Any, Optional

from etl.extract.adapters import AdapterRegistry
from etl.extract.base import ChunkPageSpan, DroppedItem, ExtractedChunk, ExtractedDocument
from etl.extract.chunker import build_document_chunks
from etl.extract.pdf_reader import (
    detect_font_corruption,
    extract_bbox_tables_per_page,
    read_document_raw,
    read_document_raw_with_diagnostics,
)


def extract_pdf_document(
    file_path: Path,
    registry: Optional[AdapterRegistry] = None,
    metadata_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
    chunk_min_words: int = 1500,
    chunk_max_words: int = 2500,
    chunk_overlap_words: int = 200,
) -> ExtractedDocument:
    """Trích xuất toàn bộ trang, bảng biểu (ưu tiên tọa độ bbox-layout), metadata và chia chunk ngữ nghĩa từ 1 file PDF."""
    reg = registry or AdapterRegistry()
    metadata, raw_pages, font_warnings = read_document_raw_with_diagnostics(
        file_path, metadata_overrides=metadata_overrides
    )
    adapter = reg.select_adapter(raw_pages, metadata)
    pages = adapter.parse_pages(raw_pages, metadata)

    # Bổ sung/ưu tiên bảng biểu nhận diện theo tọa độ hình học (pdftotext -bbox-layout)
    bbox_tables = extract_bbox_tables_per_page(file_path)
    dropped_logs: list[DroppedItem] = []
    for p in pages:
        if p.file_page in bbox_tables and bbox_tables[p.file_page]:
            p.tables = bbox_tables[p.file_page]
        dropped_logs.extend(p.dropped_logs)

    chunks = build_document_chunks(
        pages,
        min_words=chunk_min_words,
        max_words=chunk_max_words,
        overlap_words=chunk_overlap_words,
    )
    return ExtractedDocument(
        metadata=metadata,
        adapter_name=adapter.name,
        pages=pages,
        chunks=chunks,
        font_warnings=font_warnings,
        dropped_logs=dropped_logs,
    )


__all__ = [
    "ChunkPageSpan",
    "DroppedItem",
    "ExtractedChunk",
    "ExtractedDocument",
    "build_document_chunks",
    "detect_font_corruption",
    "extract_pdf_document",
]
