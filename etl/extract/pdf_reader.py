"""Trình đọc PDF thực tế dùng Poppler (pdftotext, pdfinfo) và hỗ trợ fallback file .txt."""
import hashlib
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import unicodedata
import xml.etree.ElementTree as ET

from etl.extract.base import DocumentMetadata, ExtractedTable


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


def detect_font_corruption(text: str) -> Dict[str, Any]:
    """Phát hiện lỗi font/mã hóa ký tự (ký tự thay thế U+FFFD, Private Use Area, ký tự điều khiển)."""
    if not text or not text.strip():
        return {"is_corrupted": False, "bad_char_count": 0, "ratio": 0.0, "reason": None}
    bad_chars = 0
    for ch in text:
        cp = ord(ch)
        if ch == "\ufffd" or (0xE000 <= cp <= 0xF8FF) or (cp < 32 and ch not in ("\n", "\r", "\t", "\f")):
            bad_chars += 1
    non_ws = max(1, len(re.sub(r"\s+", "", text)))
    ratio = bad_chars / non_ws
    is_corrupted = bad_chars >= 5 or (bad_chars > 0 and ratio >= 0.01)
    reason = f"Phát hiện {bad_chars} ký tự lỗi font/mã hóa (tỉ lệ {ratio:.1%})" if is_corrupted else None
    return {
        "is_corrupted": is_corrupted,
        "bad_char_count": bad_chars,
        "ratio": round(ratio, 4),
        "reason": reason,
    }


def extract_bbox_tables_per_page(file_path: Path) -> Dict[int, List[ExtractedTable]]:
    """Nhận diện bảng biểu theo tọa độ hình học (xMin/yMin) bằng `pdftotext -bbox-layout`."""
    if file_path.suffix.lower() != ".pdf":
        return {}
    try:
        res = subprocess.run(
            ["pdftotext", "-bbox-layout", "-enc", "UTF-8", str(file_path), "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {}
    if res.returncode != 0 or not res.stdout.strip():
        return {}

    try:
        root = ET.fromstring(res.stdout)
    except ET.ParseError:
        return {}

    def _local_tag(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    tables_by_page: Dict[int, List[ExtractedTable]] = {}
    page_idx = 0

    for elem in root.iter():
        if _local_tag(elem.tag) != "page":
            continue
        page_idx += 1
        words: List[Tuple[float, float, float, str]] = []
        for w_el in elem.iter():
            if _local_tag(w_el.tag) == "word" and (w_el.text or "").strip():
                try:
                    x0 = float(w_el.attrib["xMin"])
                    y0 = float(w_el.attrib["yMin"])
                    x1 = float(w_el.attrib["xMax"])
                except (KeyError, ValueError):
                    continue
                words.append((y0, x0, x1, unicodedata.normalize("NFC", w_el.text.strip())))

        if not words:
            continue

        # Gom từ theo dòng Y (sai số <= 3.5pt)
        words.sort(key=lambda w: (w[0], w[1]))
        y_rows: List[List[Tuple[float, float, float, str]]] = []
        for w in words:
            if not y_rows or abs(w[0] - y_rows[-1][0][0]) > 3.5:
                y_rows.append([w])
            else:
                y_rows[-1].append(w)

        # Tách mỗi dòng thành các ô (cell) theo khoảng cách X >= 16pt
        visual_rows: List[List[Tuple[float, str]]] = []
        for r in y_rows:
            r.sort(key=lambda w: w[1])
            cells: List[Tuple[float, str]] = []
            cur_x = r[0][1]
            cur_parts = [r[0][3]]
            prev_x1 = r[0][2]
            for w in r[1:]:
                if w[1] - prev_x1 >= 16.0:
                    cells.append((cur_x, " ".join(cur_parts)))
                    cur_x = w[1]
                    cur_parts = [w[3]]
                else:
                    cur_parts.append(w[3])
                prev_x1 = max(prev_x1, w[2])
            cells.append((cur_x, " ".join(cur_parts)))
            visual_rows.append(cells)

        # Gom các dòng liên tiếp có >= 2 cột và căn thẳng cột X (sai số <= 18pt) thành bảng
        page_tables: List[ExtractedTable] = []
        i = 0
        while i < len(visual_rows):
            if len(visual_rows[i]) >= 2:
                block = [visual_rows[i]]
                anchor_xs = [c[0] for c in visual_rows[i]]
                j = i + 1
                while j < len(visual_rows):
                    cand = visual_rows[j]
                    if len(cand) < 2:
                        break
                    aligned = sum(
                        1 for cx, _ in cand if any(abs(cx - ax) <= 18.0 for ax in anchor_xs)
                    )
                    if aligned >= 2:
                        block.append(cand)
                        j += 1
                    else:
                        break
                if len(block) >= 2:
                    raw_rows = [[c[1] for c in row] for row in block]
                    page_tables.append(
                        ExtractedTable(
                            file_page=page_idx,
                            headers=raw_rows[0],
                            rows=raw_rows[1:],
                            raw_lines=[" | ".join(r) for r in raw_rows],
                        )
                    )
                    i = j
                    continue
            i += 1
        if page_tables:
            tables_by_page[page_idx] = page_tables

    return tables_by_page


def read_document_raw_with_diagnostics(
    file_path: Path,
    metadata_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[DocumentMetadata, List[str], List[str]]:
    """Đọc file PDF/.txt trả về (DocumentMetadata, list[trang thô], list[cảnh báo font])."""
    if not file_path.exists() or not file_path.is_file():
        raise PDFExtractionError(f"Không tìm thấy file: {file_path}")

    file_size = file_path.stat().st_size
    if file_size == 0:
        raise PDFExtractionError(f"File rỗng (0 bytes): {file_path.name}")

    file_hash = compute_sha256(file_path)
    override = (metadata_overrides or {}).get(file_path.name, {})
    font_warnings: List[str] = []

    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        info = _parse_pdfinfo(file_path)
        raw_pages = _extract_pdftotext_pages(file_path)
        page_count = int(info.get("Pages", len(raw_pages) or 0))
        if page_count > len(raw_pages):
            raw_pages.extend([""] * (page_count - len(raw_pages)))
        for idx in range(len(raw_pages)):
            page_text = raw_pages[idx]
            font_info = detect_font_corruption(page_text)
            if font_info["is_corrupted"]:
                font_warnings.append(f"{file_path.name} trang {idx + 1}: {font_info['reason']}")
            if not page_text.strip() or font_info["is_corrupted"]:
                ocr_text = _ocr_single_page(file_path, idx + 1)
                if ocr_text.strip() and not detect_font_corruption(ocr_text)["is_corrupted"]:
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
    return metadata, raw_pages, font_warnings


def read_document_raw(
    file_path: Path,
    metadata_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[DocumentMetadata, List[str]]:
    """Đọc file PDF (hoặc .txt tương thích cũ) và trả về (DocumentMetadata, list[trang thô])."""
    metadata, raw_pages, _ = read_document_raw_with_diagnostics(file_path, metadata_overrides=metadata_overrides)
    return metadata, raw_pages
