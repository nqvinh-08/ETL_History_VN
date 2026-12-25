"""Chuẩn hóa văn bản, ngày tháng lịch sử và tên riêng."""
from dataclasses import dataclass
import re
from typing import List, Optional
import unicodedata


APPROX_RE = re.compile(r"\b(khoảng|ước\s*chừng|có\s*thể|vào\s*khoảng|tầm|chừng)\b", re.IGNORECASE)

# 1) Ngày/tháng/năm: "ngày 22 tháng 2 năm 248" hoặc "22-2-248" hoặc "2/9/1945"
FULL_DATE_VN_RE = re.compile(
    r"(?:ngày\s+)?(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{1,4})(\s*TCN)?",
    re.IGNORECASE,
)
FULL_DATE_SLASH_RE = re.compile(
    r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{1,4})(\s*TCN)?\b",
    re.IGNORECASE,
)
# 2) Tháng/năm: "tháng 11 năm 43" hoặc "tháng 8/1945"
MONTH_YEAR_RE = re.compile(
    r"tháng\s+(\d{1,2})(?:\s+năm\s+|[-/])(\d{1,4})(\s*TCN)?",
    re.IGNORECASE,
)
# 3) Khoảng năm: "179 TCN - 111 TCN" hoặc "1945 - 1954" hoặc "năm 542-544"
YEAR_RANGE_RE = re.compile(
    r"(?:(năm|từ\s+năm|giai\s+đoạn|thời\s+kỳ|niên\s+đại)\s+)?(\d{1,4})(\s*TCN)?\s*[-–—]\s*(\d{1,4})(\s*TCN)?\b",
    re.IGNORECASE,
)
RANGE_NON_YEAR_PREFIX_RE = re.compile(
    r"(?:tr\.?|trang|mục|chương|tập|quyển|số|hình|bảng|phần|điều|khoản)\s*$",
    re.IGNORECASE,
)
RANGE_NON_YEAR_SUFFIX_RE = re.compile(
    r"^\s*(?:vạn|nghìn|ngàn|triệu|tỷ|người|quân|lính|thuyền|ngày|tháng|tuổi|lần|km|m|%|đồng|tấn|hộ|làng|xã|tỉnh|chiếc|cây|tờ|trang)\b",
    re.IGNORECASE,
)
# 4) Năm đơn lẻ: "năm 938", "214 TCN", "năm Canh Tý (40)", "năm Giáp Tý (544)"
SINGLE_YEAR_RE = re.compile(
    r"(?:[Nn]ăm\s+(\d{1,4})(?!\d)(?!\s*(?:tuổi|năm|vạn|nghìn|ngàn))(\s*TCN)?|"
    r"(\d{2,4})\s*(TCN)\b|"
    r"[Nn]ăm\s+(?:Giáp|Ất|Bính|Đinh|Mậu|Kỷ|Canh|Tân|Nhâm|Quý)\s+\S+\s*\((\d{1,4})(\s*TCN)?\))",
)


@dataclass
class ParsedDate:
    """Niên đại đã chuẩn hóa từ văn bản nguồn."""
    start_year: int
    start_month: Optional[int] = None
    start_day: Optional[int] = None
    end_year: Optional[int] = None
    end_month: Optional[int] = None
    end_day: Optional[int] = None
    date_text: str = ""
    date_certainty: str = "exact"


def clean_text(text: str) -> str:
    """Chuẩn hóa Unicode NFC, loại bỏ ký tự điều khiển và khoảng trắng thừa."""
    if not text:
        return ""
    s = unicodedata.normalize("NFC", text)
    # Bỏ ký tự điều khiển trừ khoảng trắng chuẩn
    s = "".join(ch if (ch == "\n" or ch == "\t" or ord(ch) >= 32) else " " for ch in s)
    # Nối từ bị ngắt gạch nối qua xuống dòng (nếu có)
    s = re.sub(r"-\s*\n\s*", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def normalize_proper_name(name: str) -> str:
    """Chuẩn hóa khoảng trắng và Unicode cho tên riêng."""
    return clean_text(name)


def split_sentences(text: str) -> List[str]:
    """Tách văn bản thành các câu (không âm thầm loại bỏ câu ngắn <20 hay dài >800 ký tự)."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if p.strip()]


def _valid_year(y: int) -> bool:
    return 1 <= y <= 2100


def _valid_month(m: int) -> bool:
    return 1 <= m <= 12


def _valid_day(d: int) -> bool:
    return 1 <= d <= 31


def parse_historical_dates(text: str) -> List[ParsedDate]:
    """Trích xuất và chuẩn hóa các mốc thời gian lịch sử xuất hiện trong câu/ô bảng."""
    if not text:
        return []

    certainty = "approximate" if APPROX_RE.search(text) else "exact"
    results: List[ParsedDate] = []
    seen_years: set[tuple[int, Optional[int], Optional[int], Optional[int]]] = set()

    def _add(pd: ParsedDate) -> None:
        key = (pd.start_year, pd.start_month, pd.start_day, pd.end_year)
        if key not in seen_years:
            seen_years.add(key)
            results.append(pd)

    # 1. Ngày/tháng/năm đầy đủ
    for m in FULL_DATE_VN_RE.finditer(text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_day(d) and _valid_month(mo) and _valid_year(y):
            signed_y = -y if m.group(4) else y
            _add(ParsedDate(signed_y, mo, d, date_text=clean_text(m.group(0)), date_certainty=certainty))

    for m in FULL_DATE_SLASH_RE.finditer(text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _valid_day(d) and _valid_month(mo) and _valid_year(y):
            signed_y = -y if m.group(4) else y
            _add(ParsedDate(signed_y, mo, d, date_text=clean_text(m.group(0)), date_certainty=certainty))

    # 2. Tháng/năm
    for m in MONTH_YEAR_RE.finditer(text):
        mo, y = int(m.group(1)), int(m.group(2))
        if _valid_month(mo) and _valid_year(y):
            signed_y = -y if m.group(3) else y
            if not any(r.start_year == signed_y and r.start_month == mo for r in results):
                _add(ParsedDate(signed_y, mo, None, date_text=clean_text(m.group(0)), date_certainty=certainty))

    # 3. Khoảng năm
    for m in YEAR_RANGE_RE.finditer(text):
        year_prefix = m.group(1)
        y1, bc1, y2, bc2 = int(m.group(2)), m.group(3), int(m.group(4)), m.group(5)
        before_ctx = text[: m.start()]
        after_ctx = text[m.end() :]
        if RANGE_NON_YEAR_PREFIX_RE.search(before_ctx) or RANGE_NON_YEAR_SUFFIX_RE.search(after_ctx):
            continue
        if not year_prefix and not bc1 and not bc2 and y1 < 100 and y2 < 100:
            continue
        if _valid_year(y1) and _valid_year(y2):
            # Nếu cả hai cùng TCN (vd "179 - 111 TCN" hoặc "179 TCN - 111 TCN")
            is_bc1 = bool(bc1 or (bc2 and y1 > y2))
            is_bc2 = bool(bc2)
            sy1 = -y1 if is_bc1 else y1
            sy2 = -y2 if is_bc2 else y2
            if sy1 <= sy2:
                _add(ParsedDate(sy1, end_year=sy2, date_text=clean_text(m.group(0)), date_certainty=certainty))

    # 4. Năm đơn lẻ
    for m in SINGLE_YEAR_RE.finditer(text):
        raw_y = m.group(1) or m.group(3) or m.group(5)
        raw_bc = m.group(2) or m.group(4) or m.group(6)
        if not raw_y:
            continue
        y = int(raw_y)
        if not _valid_year(y):
            continue
        signed_y = -y if raw_bc else y
        if any(r.start_year == signed_y or r.end_year == signed_y for r in results):
            continue
        default_label = f"{y} TCN" if signed_y < 0 else f"năm {y}"
        _add(ParsedDate(signed_y, date_text=default_label, date_certainty=certainty))

    return results
