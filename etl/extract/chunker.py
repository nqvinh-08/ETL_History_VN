"""Chia nhỏ văn bản trích xuất thành các chunk ngữ nghĩa theo chương/đời vua (1.500-2.500 từ + overlap)."""
import re
from typing import List, Optional, Tuple

from etl.extract.base import ChunkPageSpan, ExtractedChunk, ExtractedPage


CHAPTER_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:CHƯƠNG|Chương|PHẦN|Phần|MỤC|Mục|QUYỂN|Quyển|TẬP|Tập)\s+[IVXLC\d]+\b"
    r"|[IVXLC]{1,6}\.\s+[A-ZĐÂĂÊÔƠƯ]"
    r"|[0-9]{1,2}\.\s+[A-ZĐÂĂÊÔƠƯ]"
    r")"
)

REIGN_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:ĐỜI\s+VUA|Đời\s+vua|TRIỀU\s+VUA|Triều\s+vua|TRIỀU\s+ĐẠI|Triều\s+đại|TRIỀU|Triều)\s+[A-ZĐÂĂÊÔƠƯ][^\n.,;]{1,70}"
    r"|(?:VUA|Vua|HOÀNG\s+ĐẾ|Hoàng\s+đế)\s+[A-ZĐÂĂÊÔƠƯ][^\n.,;]{1,70}"
    r"|(?:NHÀ|Nhà)\s+(?:NGÔ|Ngô|ĐINH|Đinh|TIỀN\s+LÊ|Tiền\s+Lê|HẬU\s+LÊ|Hậu\s+Lê|LÊ|Lê|LÝ|Lý|TRẦN|Trần|HỒ|Hồ|MẠC|Mạc|TÂY\s+SƠN|Tây\s+Sơn|NGUYỄN|Nguyễn|THỤC|Thục|TRIỆU|Triệu)\b[^\n.,;]{0,60}"
    r")$"
)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _classify_heading(line: str) -> Tuple[bool, bool]:
    """Trả về (is_chapter_heading, is_reign_heading) cho 1 dòng văn bản."""
    s = _normalize_ws(line)
    if len(s) < 4 or len(s) > 120 or len(s.split()) > 18:
        return False, False
    if s.endswith((",", ";")):
        return False, False
    is_chapter = bool(CHAPTER_HEADING_RE.match(s))
    is_reign = bool(REIGN_HEADING_RE.match(s))
    if is_chapter and s.endswith(".") and len(s.split()) > 10:
        is_chapter = False
    return is_chapter, is_reign


def _split_page_by_headings(
    page: ExtractedPage,
) -> List[Tuple[Optional[str], Optional[str], str]]:
    """Tách nội dung 1 trang theo các tiêu đề chương/đời vua xuất hiện trong trang."""
    body = page.body.strip()
    if not body:
        return []

    raw = page.raw_text or body
    headings: List[Tuple[int, str, bool, bool]] = []
    search_from = 0

    for raw_line in raw.splitlines():
        norm_line = _normalize_ws(raw_line)
        if not norm_line:
            continue
        is_chap, is_reign = _classify_heading(norm_line)
        if not (is_chap or is_reign):
            continue
        pos = body.find(norm_line, search_from)
        if pos != -1:
            headings.append((pos, norm_line, is_chap, is_reign))
            search_from = pos + len(norm_line)

    if not headings:
        return [(None, None, body)]

    pieces: List[Tuple[Optional[str], Optional[str], str]] = []
    first_pos = headings[0][0]
    if first_pos > 0:
        prefix = body[:first_pos].strip()
        if prefix:
            pieces.append((None, None, prefix))

    for idx, (pos, h_text, is_chap, is_reign) in enumerate(headings):
        end_pos = headings[idx + 1][0] if idx + 1 < len(headings) else len(body)
        seg_text = body[pos:end_pos].strip()
        if seg_text:
            chap = h_text if is_chap else None
            reign = h_text if is_reign else None
            pieces.append((chap, reign, seg_text))

    return pieces


def _build_chunk_from_sentences(
    chunk_index: int,
    section_heading: Optional[str],
    reign_or_dynasty: Optional[str],
    sentences: List[Tuple[str, int, Optional[int]]],
    overlap_word_count: int,
) -> ExtractedChunk:
    """Gom danh sách (câu, file_page, printed_page) thành 1 ExtractedChunk có page_spans."""
    parts: List[str] = []
    page_spans: List[ChunkPageSpan] = []
    cursor = 0

    for i, (sent, f_page, p_page) in enumerate(sentences):
        if i > 0:
            parts.append(" ")
            cursor += 1
        start_char = cursor
        parts.append(sent)
        cursor += len(sent)
        end_char = cursor

        if (
            page_spans
            and page_spans[-1].file_page == f_page
            and page_spans[-1].printed_page == p_page
        ):
            page_spans[-1].end_char = end_char
        else:
            page_spans.append(
                ChunkPageSpan(
                    start_char=start_char,
                    end_char=end_char,
                    file_page=f_page,
                    printed_page=p_page,
                )
            )

    text = "".join(parts)
    word_count = len(text.split())
    printed_pages = [s.printed_page for s in page_spans if s.printed_page is not None]

    return ExtractedChunk(
        chunk_index=chunk_index,
        section_heading=section_heading,
        reign_or_dynasty=reign_or_dynasty,
        text=text,
        word_count=word_count,
        start_file_page=page_spans[0].file_page,
        end_file_page=page_spans[-1].file_page,
        start_printed_page=printed_pages[0] if printed_pages else None,
        end_printed_page=printed_pages[-1] if printed_pages else None,
        overlap_word_count=overlap_word_count,
        page_spans=page_spans,
    )


def build_document_chunks(
    pages: List[ExtractedPage],
    min_words: int = 1500,
    max_words: int = 2500,
    overlap_words: int = 200,
) -> List[ExtractedChunk]:
    """Tạo danh sách ExtractedChunk theo chương/đời vua, giới hạn ~min_words..max_words từ + overlap."""
    if min_words <= 0 or max_words < min_words:
        raise ValueError(f"Khoảng từ chunk không hợp lệ: min_words={min_words}, max_words={max_words}")
    if overlap_words < 0 or overlap_words >= min_words:
        raise ValueError(f"overlap_words phải nằm trong [0, min_words): {overlap_words}")

    # 1. Gom các đoạn văn bản theo ranh giới chương / đời vua
    sections: List[Tuple[Optional[str], Optional[str], List[Tuple[str, int, Optional[int]]]]] = []
    cur_chap: Optional[str] = None
    cur_reign: Optional[str] = None
    cur_segments: List[Tuple[str, int, Optional[int]]] = []

    for page in pages:
        pieces = _split_page_by_headings(page)
        for chap, reign, seg_text in pieces:
            if chap is not None or reign is not None:
                if cur_segments:
                    sections.append((cur_chap, cur_reign, cur_segments))
                    cur_segments = []
                if chap is not None:
                    cur_chap = chap
                    cur_reign = reign
                elif reign is not None:
                    cur_reign = reign
            cur_segments.append((seg_text, page.file_page, page.printed_page))

    if cur_segments:
        sections.append((cur_chap, cur_reign, cur_segments))

    # 2. Chia từng section theo giới hạn từ (min_words..max_words) + overlap giữa các chunk liên tiếp
    target_words = (min_words + max_words) // 2
    chunks: List[ExtractedChunk] = []
    chunk_idx = 1

    for sec_chap, sec_reign, segs in sections:
        sentences: List[Tuple[str, int, Optional[int]]] = []
        for seg_text, f_page, p_page in segs:
            for s in SENTENCE_SPLIT_RE.split(seg_text.strip()):
                s_clean = s.strip()
                if s_clean:
                    sentences.append((s_clean, f_page, p_page))

        if not sentences:
            continue

        sent_word_counts = [len(s.split()) for s, _, _ in sentences]
        prefix_remaining = [0] * (len(sentences) + 1)
        for i in range(len(sentences) - 1, -1, -1):
            prefix_remaining[i] = prefix_remaining[i + 1] + sent_word_counts[i]

        cur_sents: List[Tuple[str, int, Optional[int]]] = []
        cur_words = 0
        cur_overlap = 0

        for idx, (sent, f_page, p_page) in enumerate(sentences):
            w = sent_word_counts[idx]
            rem = prefix_remaining[idx]

            should_flush = False
            if cur_sents:
                if cur_words + w > max_words and cur_words >= min_words // 2:
                    should_flush = True
                elif cur_words >= target_words and rem >= min_words // 2:
                    should_flush = True

            if should_flush:
                chunks.append(
                    _build_chunk_from_sentences(
                        chunk_index=chunk_idx,
                        section_heading=sec_chap or sec_reign,
                        reign_or_dynasty=sec_reign,
                        sentences=cur_sents,
                        overlap_word_count=cur_overlap,
                    )
                )
                chunk_idx += 1

                # Lấy phần đuôi làm overlap cho chunk kế tiếp trong cùng section
                overlap_sents: List[Tuple[str, int, Optional[int]]] = []
                ov_words = 0
                for prev_sent, prev_fp, prev_pp in reversed(cur_sents):
                    pw = len(prev_sent.split())
                    if overlap_sents and ov_words + pw > overlap_words:
                        break
                    if not overlap_sents and pw > max_words // 2:
                        break
                    overlap_sents.append((prev_sent, prev_fp, prev_pp))
                    ov_words += pw
                    if ov_words >= overlap_words:
                        break
                overlap_sents.reverse()

                cur_sents = overlap_sents
                cur_words = ov_words
                cur_overlap = ov_words

            cur_sents.append((sent, f_page, p_page))
            cur_words += w

        if cur_sents:
            chunks.append(
                _build_chunk_from_sentences(
                    chunk_index=chunk_idx,
                    section_heading=sec_chap or sec_reign,
                    reign_or_dynasty=sec_reign,
                    sentences=cur_sents,
                    overlap_word_count=cur_overlap,
                )
            )
            chunk_idx += 1

    return chunks
