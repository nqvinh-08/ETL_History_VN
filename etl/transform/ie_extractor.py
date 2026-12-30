"""Trích xuất thực thể lịch sử (Nhân vật, Sự kiện, Diễn biến, Triều đại, Địa danh) trực tiếp từ PDF, không phụ thuộc CSV."""
from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple

from etl.extract.base import ExtractedPage
from etl.transform.normalizer import ParsedDate, clean_text, normalize_proper_name, parse_historical_dates, split_sentences


# ============================================================================
# Patterns nhận diện cấu trúc & thực thể tiếng Việt (không hardcode danh sách CSV)
# ============================================================================

SECTION_HEADING_RE = re.compile(
    r"^(?:CHƯƠNG\s+[IVXLC\d]+|Chương\s+[IVXLC\d]+|PHẦN\s+[IVXLC\d]+|Phần\s+[IVXLC\d]+|"
    r"[IVXLC]+\.\s+[A-ZĐÂĂÊÔƠƯ]|[0-9]{1,2}\.\s+[A-ZĐÂĂÊÔƠƯ]|\*\s+[A-ZĐÂĂÊÔƠƯ])",
    re.MULTILINE,
)

# Tên riêng tiếng Việt: 2 đến 4 âm tiết viết hoa chữ cái đầu (hỗ trợ đầy đủ chữ hoa có dấu như Í, Á, Ơ, Ư...)
VN_UPPER = r"A-ZĐÂĂÊÔƠƯÁÀẢÃẠẮẰẲẴẶẤẦẨẪẬÉÈẺẼẸẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢÚÙỦŨỤỨỪỬỮỰÝỲỶỸỴ"
VN_LOWER = r"a-zàáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ"
VN_PROPER_NAME = rf"[{VN_UPPER}][{VN_LOWER}]*(?:\s+[{VN_UPPER}][{VN_LOWER}]*){{1,3}}"

TITLE_WORDS = (
    r"Vua|Hoàng\s+đế|Thái\s+tổ|Thái\s+tông|Tướng\s+quân|Tướng|Đại\s+tướng|Chủ\s+tịch|"
    r"Tiết\s+độ\s+sứ|Thứ\s+sử|Quốc\s+công|Đại\s+vương|Bà|Ông|Lãnh\s+tụ|Anh\s+hùng|Danh\s+tướng|Thái\s+sư|Thái\s+úy"
)
TITLE_PREFIX_RE = re.compile(rf"^({TITLE_WORDS})\s+", re.IGNORECASE)

FIGURE_TITLE_RE = re.compile(
    rf"\b((?i:{TITLE_WORDS}))\s+({VN_PROPER_NAME})\b"
)
FIGURE_ACTION_RE = re.compile(
    rf"\b({VN_PROPER_NAME})\s+(?:lên\s+ngôi|xưng\s+vương|xưng\s+đế|khởi\s+binh|khởi\s+nghĩa|"
    rf"lãnh\s+đạo|chỉ\s+huy|đánh\s+bại|đánh\s+đuổi|lập\s+ra\s+nhà|dời\s+đô|soạn\s+thảo|đọc\s+Tuyên\s+ngôn|"
    rf"tiến\s+cử|cai\s+quản|bình\s+định|trấn\s+giữ|rời\s+khỏi|làm\s+Tiết\s+độ\s+sứ)\b"
)
FIGURE_OBJECT_RE = re.compile(
    rf"\b(?:tiến\s+cử|lấy|cử|đổi|phong|thay)\s+({VN_PROPER_NAME})\b"
)

BIRTH_NAME_RE = re.compile(rf"(?i:tên\s+húy|tên\s+thật)\s+(?i:là\s+)?({VN_PROPER_NAME})")
COURTESY_NAME_RE = re.compile(rf"(?i:tên\s+hiệu|niên\s+hiệu|hiệu\s+là|tự\s+là)\s+({VN_PROPER_NAME})")
ALIAS_RE = re.compile(rf"(?i:còn\s+gọi\s+là|tức\s+là|tức)\s+({VN_PROPER_NAME})")
LIFE_SPAN_RE = re.compile(r"\((\d{3,4})\s*[-–—]\s*(\d{3,4})\)")
BIRTH_YEAR_RE = re.compile(r"sinh\s+năm\s+(\d{3,4})(\s*TCN)?", re.IGNORECASE)
DEATH_YEAR_RE = re.compile(r"(?:mất|qua\s+đời|hy\s+sinh)\s+năm\s+(\d{3,4})(\s*TCN)?", re.IGNORECASE)
HOMETOWN_RE = re.compile(rf"(?i:quê\s+ở|quê\s+quán|người\s+làng|người\s+đất|sinh\s+tại)\s+({VN_PROPER_NAME})")

DYNASTY_RE = re.compile(
    r"\b((?:nhà|triều(?:\s+đại)?)\s+(?:Ngô|Đinh|Tiền\s+Lê|Lê\s+sơ|Lê\s+trung\s+hưng|Hậu\s+Lê|Lý|Trần|Hồ|Mạc|Tây\s+Sơn|Nguyễn|Thục|Triệu|Hán|Đường|Tống|Nguyên|Minh|Thanh)|"
    r"nước\s+(?:Văn\s+Lang|Âu\s+Lạc|Vạn\s+Xuân|Đại\s+Cồ\s+Việt|Đại\s+Việt|Đại\s+Ngu|Nam\s+Việt))\b",
    re.IGNORECASE,
)
CAPITAL_RE = re.compile(rf"(?i:đóng\s+đô\s+(?:ở|tại)|dời\s+đô\s+(?:về|ra|tới)|kinh\s+đô)\s+({VN_PROPER_NAME})")

PLACE_LOC_RE = re.compile(
    rf"\b(?:(?:tại|ở|trên)\s+sông|tại|ở|sông|cửa\s+biển|phủ\s+thành|thành|chiến\s+khu|căn\s+cứ|đèo|núi|châu|quận|phủ|làng|gò|đầm)\s+({VN_PROPER_NAME})\b"
)
SINGLE_WORD_GEO_RE = re.compile(
    rf"\b(sông|đầm)\s+([{VN_UPPER}][{VN_LOWER}]*)\b(?!\s+[{VN_UPPER}])",
    re.IGNORECASE,
)
PLACE_RENAME_RE = re.compile(
    rf"({VN_PROPER_NAME})\s+(?i:đổi\s+tên\s+(?:là|thành)|trước\s+gọi\s+là|nay\s+là)\s+({VN_PROPER_NAME})"
)

# Phân loại 14 loại sự kiện
EVENT_TYPE_RULES: List[Tuple[str, re.Pattern[str]]] = [
    ("khởi nghĩa", re.compile(r"\b(khởi\s+nghĩa|phất\s+cờ|nổi\s+dậy)\b", re.IGNORECASE)),
    ("chiến dịch quân sự", re.compile(r"\b(chiến\s+dịch|tổng\s+tiến\s+công|tiến\s+quân)\b", re.IGNORECASE)),
    ("trận đánh", re.compile(r"\b(trận\s+|chiến\s+thắng\s+|đại\s+phá|mai\s+phục|đóng\s+cọc)\b", re.IGNORECASE)),
    ("kháng chiến", re.compile(r"\b(kháng\s+chiến|chống\s+quân|đánh\s+đuổi\s+quân|bảo\s+vệ\s+đất\s+nước)\b", re.IGNORECASE)),
    ("chiến tranh", re.compile(r"\b(chiến\s+tranh|xâm\s+lược|xung\s+đột\s+vũ\s+trang)\b", re.IGNORECASE)),
    ("thành lập triều đại", re.compile(r"\b(lên\s+ngôi|xưng\s+vương|xưng\s+đế|lập\s+nước|lập\s+ra\s+nhà|dựng\s+nước)\b", re.IGNORECASE)),
    ("sụp đổ triều đại", re.compile(r"\b(sụp\s+đổ|diệt\s+vong|thoái\s+vị|mất\s+nước|thôn\s+tính)\b", re.IGNORECASE)),
    ("cải cách và đổi mới", re.compile(r"\b(cải\s+cách|đổi\s+mới|duy\s+tân|biến\s+pháp|ban\s+hành\s+luật)\b", re.IGNORECASE)),
    ("sự kiện ngoại giao", re.compile(r"\b(ngoại\s+giao|ký\s+kết|hiệp\s+ước|sứ\s+giả|hội\s+nghị|bang\s+giao)\b", re.IGNORECASE)),
    ("sự kiện kinh tế", re.compile(r"\b(kinh\s+tế|nông\s+nghiệp|thủ\s+công|thương\s+nghiệp|tiền\s+tệ|thuế)\b", re.IGNORECASE)),
    ("sự kiện văn hóa", re.compile(r"\b(văn\s+hóa|giáo\s+dục|khoa\s+cử|quốc\s+tử\s+giám|chữ\s+nôm|chữ\s+quốc\s+ngữ)\b", re.IGNORECASE)),
    ("sự kiện chính trị", re.compile(r"\b(chính\s+trị|tuyên\s+ngôn|quốc\s+hội|hiến\s+pháp|đô\s+hộ|chính\s+quyền)\b", re.IGNORECASE)),
    ("sự kiện xã hội", re.compile(r"\b(xã\s+hội|nông\s+dân|dân\s+chúng|nạn\s+đói|cứu\s+trợ)\b", re.IGNORECASE)),
]

CONTEXT_RE = re.compile(r"\b(bối\s+cảnh|tình\s+hình|trước\s+tình\s+thế|lúc\s+bấy\s+giờ|trong\s+khi\s+đó)\b", re.IGNORECASE)
ROOT_CAUSE_RE = re.compile(r"\b(nguyên\s+nhân\s+sâu\s+xa|bắt\s+nguồn\s+từ|mâu\s+thuẫn\s+kéo\s+dài)\b", re.IGNORECASE)
DIRECT_CAUSE_RE = re.compile(r"\b(nguyên\s+nhân\s+trực\s+tiếp|nhân\s+cớ|châm\s+ngòi|bức\s+bách|tàn\s+bạo)\b", re.IGNORECASE)
OBJECTIVE_RE = re.compile(r"\b(nhằm|mục\s+tiêu|quyết\s+tâm|để\s+giành|chủ\s+trương)\b", re.IGNORECASE)
FORCES_RE = re.compile(r"\b(nghĩa\s+quân|quân\s+đội|lực\s+lượng|vạn\s+quân|chiến\s+thuyền|thủy\s+quân|bộ\s+binh)\b", re.IGNORECASE)
RESULT_RE = re.compile(r"\b(kết\s+quả|thắng\s+lợi|đại\s+bại|tan\s+rã|giải\s+phóng|thu\s+hồi|thất\s+bại|tiêu\s+diệt)\b", re.IGNORECASE)
IMPACT_RE = re.compile(r"\b(hệ\s+quả|mở\s+ra\s+thời\s+kỳ|bước\s+ngoặt|từ\s+đó|ảnh\s+hưởng\s+lâu\s+dài)\b", re.IGNORECASE)
SIGNIFICANCE_RE = re.compile(r"\b(ý\s+nghĩa|mốc\s+son|chấm\s+dứt|khẳng\s+định\s+nền\s+độc\s+lập|minh\s+chứng)\b", re.IGNORECASE)
LESSON_RE = re.compile(r"\b(bài\s+học|kinh\s+nghiệm\s+lịch\s+sử)\b", re.IGNORECASE)
STAGE_TIME_RE = re.compile(
    r"\b(mùa\s+(?:xuân|hạ|thu|đông)|tháng\s+\d{1,2}|ngày\s+\d{1,2}|đầu\s+năm|cuối\s+năm|sau\s+đó|tiếp\s+theo|kế\s+tiếp)\b",
    re.IGNORECASE,
)

STOP_PROPER_NAMES = {
    "Việt Nam", "Trung Quốc", "Đông Nam", "Thế Giới", "Nhà Nước", "Quốc Gia",
    "Lịch Sử", "Tập Một", "Tập Hai", "Mùa Xuân", "Mùa Thu", "Mùa Đông",
    "Nhà Xuất", "Khoa Học", "Xã Hội", "Bắc Thuộc", "Thế Kỷ",
}

NON_FIGURE_NAMES = STOP_PROPER_NAMES | {
    "An Nam", "Giao Châu", "Hoan Châu", "Ái Châu", "Quảng Châu", "Tĩnh Hải",
    "Nam Hán", "Đông Hán", "Tây Hán", "Nhà Hán", "Nhà Đường", "Nhà Tống",
    "Nhà Minh", "Nhà Thanh", "Nhà Nguyên", "Đại Việt", "Đại Cồ Việt",
    "Văn Lang", "Âu Lạc", "Vạn Xuân", "Nam Việt", "Champa", "Lâm Ấp",
    "Phù Nam", "Tống Bình", "Đại La", "Thăng Long", "Cổ Loa", "Đông Đô",
    "Hoa Lư", "Phú Xuân", "Gia Định", "Hà Nội", "Bắc Bộ", "Trung Bộ", "Nam Bộ",
}


@dataclass
class ExtractedFigure:
    name: str
    birth_name: Optional[str] = None
    courtesy_name: Optional[str] = None
    aliases: List[str] = field(default_factory=list)
    birth_year: Optional[int] = None
    death_year: Optional[int] = None
    hometown: Optional[str] = None
    titles_positions: List[str] = field(default_factory=list)
    dynasty_or_period: Optional[str] = None
    biography_snippets: List[str] = field(default_factory=list)
    citations: List[Tuple[Optional[int], int, str]] = field(default_factory=list)  # (printed_page, file_page, quote)


@dataclass
class ExtractedDynasty:
    name: str
    start_year: Optional[int] = None
    end_year: Optional[int] = None
    founder: Optional[str] = None
    capital: Optional[str] = None
    founding_context: Optional[str] = None
    ending_context: Optional[str] = None
    citations: List[Tuple[Optional[int], int, str]] = field(default_factory=list)


@dataclass
class ExtractedPlace:
    name: str
    aliases: List[Tuple[str, str]] = field(default_factory=list)  # (alias_name, name_type: old|current|alias)
    historical_descriptions: List[str] = field(default_factory=list)
    citations: List[Tuple[Optional[int], int, str]] = field(default_factory=list)


@dataclass
class ExtractedTimelineStage:
    sequence_no: int
    time_text: str
    start_year: Optional[int]
    start_month: Optional[int]
    start_day: Optional[int]
    end_year: Optional[int]
    location: Optional[str]
    details: str
    raw_excerpt: str
    normalized_summary: str
    participants: List[str] = field(default_factory=list)
    key_actions: Optional[str] = None
    forces: Optional[str] = None
    stage_result: Optional[str] = None
    printed_page: Optional[int] = None
    file_page: int = 1


def classify_event_type(text: str) -> str:
    for label, pattern in EVENT_TYPE_RULES:
        if pattern.search(text):
            return label
    if re.search(r"\b(Thế\s+giới|Châu\s+Âu|Pháp|Nga|Mỹ|Nhật|Trung\s+Hoa)\b", text, re.IGNORECASE):
        return "sự kiện thế giới"
    return "sự kiện chính trị"


def detect_section_heading(page: ExtractedPage) -> Optional[str]:
    """Nhận diện tiêu đề chương/mục ở đầu trang."""
    for line in (page.raw_text or page.body).splitlines()[:6]:
        s = clean_text(line)
        if SECTION_HEADING_RE.match(s) and 5 <= len(s) <= 120:
            return s
    return None


def extract_figures_from_sentence(
    sent: str,
    printed_page: Optional[int],
    file_page: int,
    figures_map: Dict[str, ExtractedFigure],
) -> List[str]:
    """Trích xuất và làm giàu hồ sơ nhân vật lịch sử trực tiếp từ câu nguồn (cô lập thuộc tính theo từng nhân vật)."""
    found_names: List[str] = []

    def _strip_title_prefix(raw_name: str, explicit_title: Optional[str]) -> Tuple[str, Optional[str]]:
        norm = normalize_proper_name(raw_name)
        t = explicit_title
        m_pre = TITLE_PREFIX_RE.match(norm)
        while m_pre:
            if not t:
                t = normalize_proper_name(m_pre.group(1))
            norm = norm[m_pre.end() :].strip()
            m_pre = TITLE_PREFIX_RE.match(norm)
        return norm, t

    def _register(raw_name: str, title: Optional[str], local_ctx: str) -> None:
        norm, resolved_title = _strip_title_prefix(raw_name, title)
        if len(norm) < 4 or norm in NON_FIGURE_NAMES:
            return
        if norm not in found_names:
            found_names.append(norm)
        if norm not in figures_map:
            figures_map[norm] = ExtractedFigure(name=norm)
        fig = figures_map[norm]
        if resolved_title and resolved_title not in fig.titles_positions:
            fig.titles_positions.append(resolved_title)
        if sent not in fig.biography_snippets:
            fig.biography_snippets.append(sent)
        fig.citations.append((printed_page, file_page, sent))

        # Chỉ trích xuất thuộc tính tiểu sử trong phạm vi local_ctx của chính nhân vật này
        if not fig.birth_name:
            m = BIRTH_NAME_RE.search(local_ctx)
            if m:
                fig.birth_name = normalize_proper_name(m.group(1))
        if not fig.courtesy_name:
            m = COURTESY_NAME_RE.search(local_ctx)
            if m:
                fig.courtesy_name = normalize_proper_name(m.group(1))
        m_alias = ALIAS_RE.search(local_ctx)
        if m_alias:
            al = normalize_proper_name(m_alias.group(1))
            if al != norm and al not in fig.aliases:
                fig.aliases.append(al)

        m_life = LIFE_SPAN_RE.search(local_ctx)
        if m_life:
            b, d = int(m_life.group(1)), int(m_life.group(2))
            if b < d <= 2025:
                fig.birth_year = fig.birth_year or b
                fig.death_year = fig.death_year or d
        if not fig.birth_year:
            m_b = BIRTH_YEAR_RE.search(local_ctx)
            if m_b:
                fig.birth_year = -int(m_b.group(1)) if m_b.group(2) else int(m_b.group(1))
        if not fig.death_year:
            m_d = DEATH_YEAR_RE.search(local_ctx)
            if m_d:
                fig.death_year = -int(m_d.group(1)) if m_d.group(2) else int(m_d.group(1))
        if not fig.hometown:
            m_h = HOMETOWN_RE.search(local_ctx)
            if m_h:
                fig.hometown = normalize_proper_name(m_h.group(1))

        m_dyn = DYNASTY_RE.search(local_ctx)
        if m_dyn and not fig.dynasty_or_period:
            fig.dynasty_or_period = normalize_proper_name(m_dyn.group(1))

    # Gom các vị trí xuất hiện nhân vật trong câu để chia local_ctx, tránh gán nhầm thuộc tính sang người khác
    mentions: List[Tuple[int, int, str, Optional[str]]] = []
    covered_spans: List[Tuple[int, int]] = []
    for m in FIGURE_TITLE_RE.finditer(sent):
        mentions.append((m.start(), m.end(), m.group(2), normalize_proper_name(m.group(1))))
        covered_spans.append((m.start(), m.end()))

    for m in FIGURE_ACTION_RE.finditer(sent):
        s_pos, e_pos = m.start(1), m.end(1)
        if any(cs <= s_pos < ce or cs < e_pos <= ce for cs, ce in covered_spans):
            continue
        mentions.append((s_pos, e_pos, m.group(1), None))
        covered_spans.append((s_pos, e_pos))

    for m in FIGURE_OBJECT_RE.finditer(sent):
        s_pos, e_pos = m.start(1), m.end(1)
        if any(cs <= s_pos < ce or cs < e_pos <= ce for cs, ce in covered_spans):
            continue
        mentions.append((s_pos, e_pos, m.group(1), None))
        covered_spans.append((s_pos, e_pos))

    mentions.sort(key=lambda x: x[0])
    for idx, (s_pos, _e_pos, raw_name, title) in enumerate(mentions):
        next_start = mentions[idx + 1][0] if idx + 1 < len(mentions) else len(sent)
        local_ctx = sent[s_pos:next_start]
        _register(raw_name, title=title, local_ctx=local_ctx)

    # Bổ sung ngữ cảnh cho các nhân vật đã nhận diện trước đó nếu được nhắc tên trực tiếp trong câu
    for known_name, fig in figures_map.items():
        if known_name in found_names:
            continue
        if re.search(rf"(?<!\w){re.escape(known_name)}(?!\w)", sent):
            found_names.append(known_name)
            if sent not in fig.biography_snippets:
                fig.biography_snippets.append(sent)
            fig.citations.append((printed_page, file_page, sent))

    return found_names


def _normalize_dynasty_name(raw_name: str) -> str:
    """Chuẩn hóa tên triều đại (ví dụ 'NHÀ ĐINH' / 'nhà đinh' -> 'Nhà Đinh')."""
    words = normalize_proper_name(raw_name).lower().split()
    keep_lower = {"đại", "sơ", "trung", "hưng"}
    out = []
    for i, w in enumerate(words):
        if i > 0 and w in keep_lower:
            out.append(w)
        else:
            out.append(w[:1].upper() + w[1:])
    return " ".join(out)


def extract_dynasties_from_sentence(
    sent: str,
    dates: List[ParsedDate],
    printed_page: Optional[int],
    file_page: int,
    dynasties_map: Dict[str, ExtractedDynasty],
) -> List[str]:
    """Trích xuất triều đại lịch sử và thông tin đi kèm."""
    found: List[str] = []
    for m in DYNASTY_RE.finditer(sent):
        name = _normalize_dynasty_name(m.group(1))
        if name not in found:
            found.append(name)
        if name not in dynasties_map:
            dynasties_map[name] = ExtractedDynasty(name=name)
        dyn = dynasties_map[name]

        for pd in dates:
            if pd.end_year and not dyn.start_year:
                dyn.start_year = pd.start_year
                dyn.end_year = pd.end_year
        m_cap = CAPITAL_RE.search(sent)
        if m_cap and not dyn.capital:
            dyn.capital = normalize_proper_name(m_cap.group(1))
        if re.search(r"lập\s+ra|sáng\s+lập|lên\s+ngôi", sent, re.IGNORECASE):
            if not dyn.founding_context:
                dyn.founding_context = sent
            m_act = FIGURE_ACTION_RE.search(sent)
            if m_act and not dyn.founder:
                dyn.founder = normalize_proper_name(m_act.group(1))
        if re.search(r"sụp\s+đổ|diệt\s+vong|kết\s+thúc", sent, re.IGNORECASE) and not dyn.ending_context:
            dyn.ending_context = sent
        if len(dyn.citations) < 20:
            dyn.citations.append((printed_page, file_page, sent[:400]))
    return found


def extract_places_from_sentence(
    sent: str,
    printed_page: Optional[int],
    file_page: int,
    places_map: Dict[str, ExtractedPlace],
) -> List[str]:
    """Trích xuất địa danh lịch sử và tên gọi cũ/mới."""
    found: List[str] = []

    def _reg(name: str) -> str:
        norm = normalize_proper_name(name)
        if len(norm) < 3 or norm in STOP_PROPER_NAMES:
            return ""
        if norm not in found:
            found.append(norm)
        if norm not in places_map:
            places_map[norm] = ExtractedPlace(name=norm)
        plc = places_map[norm]
        if sent not in plc.historical_descriptions and len(plc.historical_descriptions) < 10:
            plc.historical_descriptions.append(sent)
        if len(plc.citations) < 20:
            plc.citations.append((printed_page, file_page, sent[:400]))
        return norm

    for m in PLACE_LOC_RE.finditer(sent):
        _reg(m.group(1))

    for m in SINGLE_WORD_GEO_RE.finditer(sent):
        prefix = m.group(1).strip().capitalize()
        name_body = normalize_proper_name(m.group(2))
        _reg(f"{prefix} {name_body}")

    for m in PLACE_RENAME_RE.finditer(sent):
        p1 = _reg(m.group(1))
        p2 = normalize_proper_name(m.group(2))
        if p1 and p2 and p1 != p2:
            name_type = "current" if "nay là" in m.group(0).lower() else "old"
            if (p2, name_type) not in places_map[p1].aliases:
                places_map[p1].aliases.append((p2, name_type))

    return found


def extract_event_deep_fields(context_sentences: List[str]) -> Dict[str, Optional[str]]:
    """Phân tích bối cảnh, nguyên nhân, mục tiêu, lực lượng, kết quả, ý nghĩa từ các câu gốc."""
    fields: Dict[str, List[str]] = {
        "context": [],
        "root_cause": [],
        "direct_cause": [],
        "objectives": [],
        "forces": [],
        "direct_result": [],
        "long_term_impact": [],
        "historical_significance": [],
        "historical_lessons": [],
    }
    for s in context_sentences:
        if CONTEXT_RE.search(s):
            fields["context"].append(s)
        if ROOT_CAUSE_RE.search(s):
            fields["root_cause"].append(s)
        if DIRECT_CAUSE_RE.search(s):
            fields["direct_cause"].append(s)
        if OBJECTIVE_RE.search(s):
            fields["objectives"].append(s)
        if FORCES_RE.search(s):
            fields["forces"].append(s)
        if RESULT_RE.search(s):
            fields["direct_result"].append(s)
        if IMPACT_RE.search(s):
            fields["long_term_impact"].append(s)
        if SIGNIFICANCE_RE.search(s):
            fields["historical_significance"].append(s)
        if LESSON_RE.search(s):
            fields["historical_lessons"].append(s)

    return {k: (" ".join(v) if v else None) for k, v in fields.items()}


def build_timeline_stages(
    context_sentences: List[str],
    base_date: ParsedDate,
    printed_page: Optional[int],
    file_page: int,
    figures_map: Dict[str, ExtractedFigure],
    places_map: Dict[str, ExtractedPlace],
) -> List[ExtractedTimelineStage]:
    """Tạo các mốc diễn biến chi tiết theo trình tự thời gian từ các câu trong đoạn."""
    stages: List[ExtractedTimelineStage] = []
    for seq, s in enumerate(context_sentences, start=1):
        s_dates = parse_historical_dates(s)
        pd = s_dates[0] if s_dates else base_date
        m_stage_time = STAGE_TIME_RE.search(s)
        time_text = pd.date_text or (m_stage_time.group(0) if m_stage_time else f"Giai đoạn {seq}")

        figs = extract_figures_from_sentence(s, printed_page, file_page, figures_map)
        plcs = extract_places_from_sentence(s, printed_page, file_page, places_map)

        stages.append(
            ExtractedTimelineStage(
                sequence_no=seq,
                time_text=time_text[:150],
                start_year=pd.start_year,
                start_month=pd.start_month,
                start_day=pd.start_day,
                end_year=pd.end_year,
                location=", ".join(plcs) if plcs else None,
                details=s,
                raw_excerpt=s,
                normalized_summary=s[:250],
                participants=figs,
                key_actions=s if re.search(r"quyết\s+định|chỉ\s+huy|ban\s+hành|lệnh", s, re.IGNORECASE) else None,
                forces=s if FORCES_RE.search(s) else None,
                stage_result=s if RESULT_RE.search(s) else None,
                printed_page=printed_page,
                file_page=file_page,
            )
        )
    return stages
