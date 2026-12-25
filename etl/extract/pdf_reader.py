"""Trình đọc PDF thực tế dùng Poppler (pdftotext, pdfinfo) và hỗ trợ fallback file .txt."""
import hashlib
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import unicodedata

from etl.extract.base import DocumentMetadata


class PDFExtractionError(Exception):
    """Lỗi khi đọc hoặc giải mã file PDF."""


def compute_sha256(file_path: Path) -> str:
    """Tính SHA-256 checksum của file theo từng chunk để tiết kiệm bộ nhớ."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_pdfinfo(file_path: Path) -> Dict[str, str]:
    """Đọc metadata của PDF bằng pdfinfo."""
    try:
        res = subprocess.run(
            ["pdfinfo", str(file_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise PDFExtractionError("Thiếu công cụ 'pdfinfo' (poppler-utils) trên hệ thống.") from exc
    except subprocess.TimeoutExpired as exc:
        raise PDFExtractionError(f"Quá thời gian đọc metadata PDF: {file_path.name}") from exc

    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip()
        raise PDFExtractionError(f"File PDF hỏng hoặc không đọc được ({file_path.name}): {err}")

    info: Dict[str, str] = {}
    for line in res.stdout.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            info[k.strip()] = v.strip()
    return info


def _extract_pdftotext_pages(file_path: Path) -> List[str]:
    """Trích xuất văn bản từng trang bằng pdftotext -layout (giữ cấu trúc cột/bảng)."""
    try:
        res = subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", str(file_path), "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except FileNotFoundError as exc:
        raise PDFExtractionError("Thiếu công cụ 'pdftotext' (poppler-utils) trên hệ thống.") from exc
    except subprocess.TimeoutExpired as exc:
        raise PDFExtractionError(f"Quá thời gian trích xuất nội dung PDF: {file_path.name}") from exc

    if res.returncode != 0:
        err = (res.stderr or "").strip()
        raise PDFExtractionError(f"Lỗi pdftotext với {file_path.name}: {err}")

    raw_text = unicodedata.normalize("NFC", res.stdout or "")
    # pdftotext ngăn cách các trang bằng ký tự form-feed (\f)
    pages = raw_text.split("\f")
    # Bỏ phần tử rỗng cuối cùng sinh ra sau ký tự \f cuối file
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def _ocr_single_page(file_path: Path, page_num: int) -> str:
    """OCR một trang cụ thể của PDF bằng pdftoppm + tesseract."""
    import shutil
    import tempfile
    if not shutil.which("pdftoppm") or not shutil.which("tesseract"):
        return ""
    with tempfile.TemporaryDirectory() as tmpdir:
        prefix = Path(tmpdir) / f"page_{page_num}"
        subprocess.run(
            ["pdftoppm", "-png", "-r", "200", "-f", str(page_num), "-l", str(page_num), "-singlefile", str(file_path), str(prefix)],
            check=False,
            timeout=90,
        )
        img = Path(f"{prefix}.png")
        if not img.exists():
            return ""
        res = subprocess.run(
            ["tesseract", str(img), "stdout", "-l", "vie+eng"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        return unicodedata.normalize("NFC", res.stdout or "")


def _ocr_pdf_pages(file_path: Path, page_count: int = 0) -> List[str]:
    """Fallback OCR từng trang bằng pdftoppm + tesseract cho PDF dạng ảnh scan."""
    if page_count <= 0:
        return []
    return [_ocr_single_page(file_path, p) for p in range(1, page_count + 1)]


def _extract_year(text: Optional[str]) -> Optional[int]:
    if not text:
        return None
    m = re.search(r"\b(19\d{2}|20\d{2})\b", text)
    return int(m.group(1)) if m else None


def _humanize_filename(stem: str) -> str:
    cleaned = re.sub(r"[_-]+", " ", stem).strip()
    return cleaned[:1].upper() + cleaned[1:] if cleaned else stem


def read_document_raw(
    file_path: Path,
    metadata_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[DocumentMetadata, List[str]]:
    """Đọc file PDF (hoặc .txt tương thích cũ) và trả về (DocumentMetadata, list[trang thô])."""
    if not file_path.exists() or not file_path.is_file():
        raise PDFExtractionError(f"Không tìm thấy file: {file_path}")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise PDFExtractionError(f"File rỗng (0 bytes): {file_path.name}")

    file_hash = compute_sha256(file_path)
    override = (metadata_overrides or {}).get(file_path.name, {})

    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        info = _parse_pdfinfo(file_path)
        raw_pages = _extract_pdftotext_pages(file_path)
        page_count = int(info.get("Pages", len(raw_pages) or 0))
        if page_count > len(raw_pages):
            raw_pages.extend([""] * (page_count - len(raw_pages)))
        for idx in range(len(raw_pages)):
            if not raw_pages[idx].strip():
                ocr_text = _ocr_single_page(file_path, idx + 1)
                if ocr_text.strip():
                    raw_pages[idx] = ocr_text
        if not raw_pages or all(not p.strip() for p in raw_pages):
            raise PDFExtractionError(
                f"PDF không chứa văn bản trích xuất được (file rỗng hoặc scan ảnh nhưng thiếu tesseract OCR): {file_path.name}"
            )
        raw_title = (info.get("Title") or "").strip()
        title = str(override.get("title") or (raw_title if raw_title and raw_title.lower() != "untitled" else _humanize_filename(file_path.stem)))
        authors = override.get("authors") or (info.get("Author") or "").strip() or None
        publisher = override.get("publisher") or (info.get("Producer") or "").strip() or None
        edition = override.get("edition")
        published_year = override.get("published_year") or _extract_year(info.get("CreationDate"))
        url = override.get("url")
    elif suffix == ".txt":
        text = unicodedata.normalize("NFC", file_path.read_text(encoding="utf-8", errors="replace"))
        if not text.strip():
            raise PDFExtractionError(f"File văn bản rỗng: {file_path.name}")
        raw_pages = [p for p in text.split("\f") if p.strip()] if "\f" in text else [text]
        page_count = len(raw_pages)
        title = str(override.get("title") or _humanize_filename(file_path.stem))
        authors = override.get("authors")
        publisher = override.get("publisher")
        edition = override.get("edition")
        published_year = override.get("published_year")
        url = override.get("url")
    else:
        raise PDFExtractionError(f"Định dạng file chưa hỗ trợ ({suffix}): {file_path.name}")

    metadata = DocumentMetadata(
        file_name=file_path.name,
        file_path=str(file_path.resolve()),
        file_hash=file_hash,
        file_size=file_size,
        page_count=page_count,
        title=title,
        authors=authors,
        publisher=publisher,
        edition=edition,
        published_year=published_year,
        url=url,
    )
    return metadata, raw_pages
