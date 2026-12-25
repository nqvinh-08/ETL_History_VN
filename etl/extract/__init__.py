"""Module Extract: đọc PDF, chọn adapter, chuẩn hóa trang/bảng và chia chunk theo chương/đời vua."""
from pathlib import Path
from typing import Dict, Any, Optional

from etl.extract.adapters import AdapterRegistry
from etl.extract.base import ChunkPageSpan, ExtractedChunk, ExtractedDocument
from etl.extract.chunker import build_document_chunks
from etl.extract.pdf_reader import read_document_raw


def extract_pdf_document(
    file_path: Path,
    registry: Optional[AdapterRegistry] = None,
    metadata_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
    chunk_min_words: int = 1500,
    chunk_max_words: int = 2500,
    chunk_overlap_words: int = 200,
) -> ExtractedDocument:
    """Trích xuất toàn bộ trang, bảng biểu, metadata và chia chunk ngữ nghĩa từ 1 file PDF."""
    reg = registry or AdapterRegistry()
    metadata, raw_pages = read_document_raw(file_path, metadata_overrides=metadata_overrides)
    adapter = reg.select_adapter(raw_pages, metadata)
    pages = adapter.parse_pages(raw_pages, metadata)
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
    )


__all__ = [
    "ChunkPageSpan",
    "ExtractedChunk",
    "ExtractedDocument",
    "build_document_chunks",
    "extract_pdf_document",
]
