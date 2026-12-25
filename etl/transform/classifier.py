"""Transform & Information Extraction: phân loại sự kiện, trích xuất thực thể & diễn biến không phụ thuộc CSV."""
from dataclasses import dataclass, field
import hashlib
import re
from typing import Dict, List, Optional, Tuple

from etl.extract.base import DroppedItem, ExtractedDocument, ExtractedTable
from etl.transform.ie_extractor import (
    ExtractedDynasty,
    ExtractedFigure,
    ExtractedPlace,
    ExtractedTimelineStage,
    build_timeline_stages,
    classify_event_type,
    detect_section_heading,
    extract_dynasties_from_sentence,
    extract_event_deep_fields,
    extract_figures_from_sentence,
    extract_places_from_sentence,
)
from etl.transform.normalizer import (
    clean_text,
    parse_historical_dates,
    split_sentences,
)


EVENT_HINT_RE = re.compile(
    r"(khởi\s+nghĩa|chiến\s+thắng|thắng\s+lớn|đánh\s+tan|đánh\s+bại|đánh\s+đuổi|lập\s+nước|lên\s+ngôi|"
    r"xưng\s+vương|xưng\s+đế|giành\s+độc\s+lập|giành\s+quyền|đàn\s+áp|xâm\s+lược|thôn\s+tính|"
    r"thành\s+lập|ban\s+hành|ký\s+kết|cách\s+mạng|tuyên\s+ngôn|giải\s+phóng|"
    r"nổi\s+dậy|kháng\s+chiến|chiến\s+dịch|hội\s+nghị|cải\s+cách|dời\s+đô|đổi\s+tên|"
    r"đô\s+hộ|chiếm|đánh\s+phá|bình\s+định|trận\s+|triều\s+đại|nhà\s+\w+)",
    re.IGNORECASE,
)

EVENT_TITLE_STOPWORDS = {
    "năm", "ngày", "tháng", "tại", "ở", "trên", "của", "và", "các", "những",
    "diễn", "ra", "trong", "vào", "cuộc", "sự", "kiện", "lịch", "sử", "do",
    "được", "bị", "bởi", "cho", "với", "từ", "đến", "về", "sau", "khi",
}


def _event_tokens(text: str) -> set[str]:
    norm = re.sub(r"[^\w\s]", " ", text.lower())
    return {
        t for t in norm.split()
        if len(t) >= 2 and not t.isdigit() and t not in EVENT_TITLE_STOPWORDS
    }


def classify_event_match(
    title_a: str,
    type_a: str,
    places_a: set[str],
    figures_a: set[str],
    title_b: str,
    type_b: str,
    places_b: set[str],
    figures_b: set[str],
) -> str:
    """So sánh 2 sự kiện cùng năm: trả về 'merge', 'uncertain' hoặc 'distinct'."""
    tok_a = _event_tokens(title_a)
    tok_b = _event_tokens(title_b)
    union = tok_a | tok_b
    jaccard = len(tok_a & tok_b) / len(union) if union else 0.0
    shared_places = len({p.lower() for p in places_a} & {p.lower() for p in places_b})
    shared_figures = len({f.lower() for f in figures_a} & {f.lower() for f in figures_b})
    same_type = (type_a or "").lower() == (type_b or "").lower()
    has_disjoint_places = bool(places_a and places_b and shared_places == 0)

    if has_disjoint_places:
        if jaccard >= 0.20 or shared_figures >= 1 or same_type:
            return "uncertain"
        return "distinct"

    if jaccard >= 0.45:
        return "merge"
    if shared_places >= 1 and (shared_figures >= 1 or jaccard >= 0.25):
        return "merge"
    if shared_figures >= 1 and same_type and jaccard >= 0.25:
        return "merge"

    if shared_places >= 1 or shared_figures >= 1 or (same_type and jaccard >= 0.15):
        return "uncertain"
    return "distinct"


@dataclass
class SourceCitation:
    source_title: str
    printed_page: Optional[int]
    file_page: int


@dataclass
class TransformedEvent:
    event_code: str
    title: str
    event_type: str
    summary: str
    content: str
    start_year: int
    start_month: Optional[int] = None
    start_day: Optional[int] = None
    end_year: Optional[int] = None
    end_month: Optional[int] = None
    end_day: Optional[int] = None
    date_text: str = ""
    date_certainty: str = "exact"
    location_text: Optional[str] = None
    context: Optional[str] = None
    root_cause: Optional[str] = None
    direct_cause: Optional[str] = None
    objectives: Optional[str] = None
    forces: Optional[str] = None
    direct_result: Optional[str] = None
    long_term_impact: Optional[str] = None
    historical_significance: Optional[str] = None
    historical_lessons: Optional[str] = None
    figure_names: set[str] = field(default_factory=set)
    place_names: set[str] = field(default_factory=set)
    dynasty_names: set[str] = field(default_factory=set)
    timelines: List[ExtractedTimelineStage] = field(default_factory=list)
    citations: List[SourceCitation] = field(default_factory=list)
    section_heading: Optional[str] = None
    uncertain_match_note: Optional[str] = None


@dataclass
class TransformedBundle:
    document: ExtractedDocument
    events: List[TransformedEvent]
    figures: List[ExtractedFigure]
    dynasties: List[ExtractedDynasty]
    places: List[ExtractedPlace]
    records_extracted: int
    records_skipped: int
    dropped_logs: List[DroppedItem] = field(default_factory=list)


def _deterministic_event_code(start_year: int, title: str) -> str:
    """Sinh mã sự kiện ổn định từ (năm, tiêu đề chuẩn hóa) để chống trùng khi chạy lại hoặc đa tài liệu."""
    norm = re.sub(r"[^\w\s]", "", title.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    digest = hashlib.sha1(f"{start_year}|{norm}".encode("utf-8")).hexdigest()[:8].upper()
    prefix = f"BC{abs(start_year)}" if start_year < 0 else f"AD{start_year}"
    return f"EV_{prefix}_{digest}"[:40]


def _derive_summary(text: str, max_chars: int = 400) -> str:
    cleaned = clean_text(text)
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 3].rsplit(" ", 1)[0] + "..."


def _derive_title_from_sentence(sentence: str) -> str:
    s = clean_text(sentence)
    first_clause = re.split(r"[;:]", s, maxsplit=1)[0].strip()
    if len(first_clause) > 140:
        cut = first_clause[:137].rsplit(" ", 1)[0]
        return cut + "..."
    return first_clause.rstrip(".")


def _collect_context_sentences(sentences: List[str], idx: int, max_following: int = 4, max_chars: int = 2000) -> List[str]:
    """Gom câu hiện tại và các câu diễn biến liền kề (dừng khi gặp mốc năm mới)."""
    picked = [sentences[idx]]
    total_len = len(sentences[idx])
    for nxt_idx in range(idx + 1, min(len(sentences), idx + 1 + max_following)):
        nxt = sentences[nxt_idx]
        if parse_historical_dates(nxt):
            break
        if total_len + 1 + len(nxt) > max_chars:
            break
        picked.append(nxt)
        total_len += 1 + len(nxt)
    return picked


def _extract_events_from_table(
    table: ExtractedTable,
    source_title: str,
    printed_page: Optional[int],
    figures_map: Dict[str, ExtractedFigure],
    dynasties_map: Dict[str, ExtractedDynasty],
    places_map: Dict[str, ExtractedPlace],
    dropped_logs: Optional[List[DroppedItem]] = None,
) -> Tuple[List[TransformedEvent], int]:
    extracted: List[TransformedEvent] = []
    skipped = 0

    for row in table.rows:
        row_text = clean_text(" ".join(row))
        if len(row_text) < 10:
            skipped += 1
            if dropped_logs is not None:
                dropped_logs.append(DroppedItem(stage="transform_table", file_page=table.file_page, reason="table_row_too_short", content_preview=row_text[:120]))
            continue
        dates = parse_historical_dates(row_text)
        if not dates:
            skipped += 1
            if dropped_logs is not None:
                dropped_logs.append(DroppedItem(stage="transform_table", file_page=table.file_page, reason="table_row_no_date", content_preview=row_text[:120]))
            continue

        pd = dates[0]
        non_date_cells = [c for c in row if not parse_historical_dates(c)]
        title_raw = non_date_cells[0] if non_date_cells else row[-1]
        title = _derive_title_from_sentence(title_raw)
        if len(title) < 6:
            skipped += 1
            if dropped_logs is not None:
                dropped_logs.append(DroppedItem(stage="transform_table", file_page=table.file_page, reason="table_title_too_short", content_preview=row_text[:120]))
            continue

        figs = set(extract_figures_from_sentence(row_text, printed_page, table.file_page, figures_map))
        plcs = set(extract_places_from_sentence(row_text, printed_page, table.file_page, places_map))
        dyns = set(extract_dynasties_from_sentence(row_text, dates, printed_page, table.file_page, dynasties_map))
        code = _deterministic_event_code(pd.start_year, title)

        stage = ExtractedTimelineStage(
            sequence_no=1,
            time_text=pd.date_text,
            start_year=pd.start_year,
            start_month=pd.start_month,
            start_day=pd.start_day,
            end_year=pd.end_year,
            location=", ".join(sorted(plcs)) if plcs else None,
            details=row_text,
            raw_excerpt=row_text,
            normalized_summary=_derive_summary(row_text, 250),
            participants=sorted(figs),
            printed_page=printed_page,
            file_page=table.file_page,
        )

        extracted.append(
            TransformedEvent(
                event_code=code,
                title=title,
                event_type=classify_event_type(row_text),
                summary=_derive_summary(row_text),
                content=row_text,
                start_year=pd.start_year,
                start_month=pd.start_month,
                start_day=pd.start_day,
                end_year=pd.end_year,
                end_month=pd.end_month,
                end_day=pd.end_day,
                date_text=pd.date_text,
                date_certainty=pd.date_certainty,
                location_text=", ".join(sorted(plcs)) if plcs else None,
                figure_names=figs,
                place_names=plcs,
                dynasty_names=dyns,
                timelines=[stage],
                citations=[SourceCitation(source_title=source_title, printed_page=printed_page, file_page=table.file_page)],
            )
        )
    return extracted, skipped


def transform_document(doc: ExtractedDocument) -> TransformedBundle:
    """Biến đổi ExtractedDocument thành các thực thể lịch sử có cấu trúc (không cần CSV)."""
    events_by_code: Dict[str, TransformedEvent] = {}
    figures_map: Dict[str, ExtractedFigure] = {}
    dynasties_map: Dict[str, ExtractedDynasty] = {}
    places_map: Dict[str, ExtractedPlace] = {}
    records_extracted = 0
    records_skipped = 0
    dropped_logs: List[DroppedItem] = []
    current_section: Optional[str] = None

    def _merge_event(ev: TransformedEvent) -> None:
        nonlocal records_extracted
        records_extracted += 1
        code = ev.event_code
        if code not in events_by_code:
            for ex_code, ex_ev in events_by_code.items():
                if ex_ev.start_year != ev.start_year:
                    continue
                match_kind = classify_event_match(
                    ex_ev.title, ex_ev.event_type, ex_ev.place_names, ex_ev.figure_names,
                    ev.title, ev.event_type, ev.place_names, ev.figure_names,
                )
                if match_kind == "merge":
                    code = ex_code
                    break
                if match_kind == "uncertain" and not ev.uncertain_match_note:
                    ev.uncertain_match_note = f"Nghi ngờ trùng sự kiện cùng năm với '{ex_ev.title}' ({ex_code})."
        if code not in events_by_code:
            events_by_code[code] = ev
            return
        ex = events_by_code[code]
        ex.figure_names.update(ev.figure_names)
        ex.place_names.update(ev.place_names)
        ex.dynasty_names.update(ev.dynasty_names)

        existing_cit = {(c.source_title, c.printed_page, c.file_page) for c in ex.citations}
        for c in ev.citations:
            k = (c.source_title, c.printed_page, c.file_page)
            if k not in existing_cit:
                ex.citations.append(c)
                existing_cit.add(k)

        if ev.content and ev.content not in ex.content and len(ex.content) < 5000:
            ex.content = f"{ex.content}\n{ev.content}".strip()
        if len(ev.summary) > len(ex.summary):
            ex.summary = ev.summary

        for attr in (
            "context", "root_cause", "direct_cause", "objectives", "forces",
            "direct_result", "long_term_impact", "historical_significance", "historical_lessons", "location_text",
        ):
            if not getattr(ex, attr) and getattr(ev, attr):
                setattr(ex, attr, getattr(ev, attr))

        existing_tl = {(st.raw_excerpt, st.file_page) for st in ex.timelines}
        next_seq = len(ex.timelines) + 1
        for st in ev.timelines:
            k_tl = (st.raw_excerpt, st.file_page)
            if k_tl in existing_tl:
                continue
            existing_tl.add(k_tl)
            st.sequence_no = next_seq
            ex.timelines.append(st)
            next_seq += 1

        if ex.date_certainty == "exact" and ev.date_certainty == "approximate":
            ex.date_certainty = "approximate"

    source_title = doc.metadata.title

    # Ánh xạ file_page -> section_heading từ chunks (nếu có) để gắn cho bảng biểu
    page_section_map: Dict[int, Optional[str]] = {}
    for ch in doc.chunks:
        sec_label = ch.section_heading or ch.reign_or_dynasty
        if sec_label:
            for fp in range(ch.start_file_page, ch.end_file_page + 1):
                page_section_map.setdefault(fp, sec_label)

    # 1. Trích xuất từ bảng biểu trên từng trang
    for page in doc.pages:
        sec = detect_section_heading(page) or page_section_map.get(page.file_page)
        if sec:
            current_section = sec
        for table in page.tables:
            tbl_events, tbl_skipped = _extract_events_from_table(
                table,
                source_title=source_title,
                printed_page=page.printed_page,
                figures_map=figures_map,
                dynasties_map=dynasties_map,
                places_map=places_map,
                dropped_logs=dropped_logs,
            )
            records_skipped += tbl_skipped
            for ev in tbl_events:
                ev.section_heading = current_section
                _merge_event(ev)

    def _process_sentence_list(
        sentences: List[str],
        page_locator,
        sec_heading: Optional[str],
    ) -> None:
        nonlocal records_skipped
        for idx, sent in enumerate(sentences):
            file_page, printed_page = page_locator(idx, sent)
            dates = parse_historical_dates(sent)
            # Luôn trích xuất nhân vật/triều đại/địa danh dù câu không có mốc năm (để làm giàu tiểu sử)
            extract_figures_from_sentence(sent, printed_page, file_page, figures_map)
            extract_dynasties_from_sentence(sent, dates, printed_page, file_page, dynasties_map)
            extract_places_from_sentence(sent, printed_page, file_page, places_map)

            if not dates:
                dropped_logs.append(DroppedItem(stage="transform_sentence", file_page=file_page, reason="no_historical_date", content_preview=sent[:120]))
                continue

            if not EVENT_HINT_RE.search(sent):
                records_skipped += 1
                dropped_logs.append(DroppedItem(stage="transform_sentence", file_page=file_page, reason="no_event_hint", content_preview=sent[:120]))
                continue

            pd = dates[0]
            ctx_sentences = _collect_context_sentences(sentences, idx)
            full_context = " ".join(ctx_sentences)
            title = _derive_title_from_sentence(sent)
            code = _deterministic_event_code(pd.start_year, title)

            figs = set()
            plcs = set()
            dyns = set()
            for cs in ctx_sentences:
                figs.update(extract_figures_from_sentence(cs, printed_page, file_page, figures_map))
                plcs.update(extract_places_from_sentence(cs, printed_page, file_page, places_map))
                dyns.update(extract_dynasties_from_sentence(cs, parse_historical_dates(cs), printed_page, file_page, dynasties_map))

            deep = extract_event_deep_fields(ctx_sentences)
            timelines = build_timeline_stages(
                ctx_sentences,
                base_date=pd,
                printed_page=printed_page,
                file_page=file_page,
                figures_map=figures_map,
                places_map=places_map,
            )

            ev = TransformedEvent(
                event_code=code,
                title=title,
                event_type=classify_event_type(full_context),
                summary=_derive_summary(sent),
                content=full_context,
                start_year=pd.start_year,
                start_month=pd.start_month,
                start_day=pd.start_day,
                end_year=pd.end_year,
                end_month=pd.end_month,
                end_day=pd.end_day,
                date_text=pd.date_text,
                date_certainty=pd.date_certainty,
                location_text=", ".join(sorted(plcs)) if plcs else None,
                context=deep["context"],
                root_cause=deep["root_cause"],
                direct_cause=deep["direct_cause"],
                objectives=deep["objectives"],
                forces=deep["forces"],
                direct_result=deep["direct_result"],
                long_term_impact=deep["long_term_impact"],
                historical_significance=deep["historical_significance"],
                historical_lessons=deep["historical_lessons"],
                figure_names=figs,
                place_names=plcs,
                dynasty_names=dyns,
                timelines=timelines,
                citations=[SourceCitation(source_title=source_title, printed_page=printed_page, file_page=file_page)],
                section_heading=sec_heading,
            )
            _merge_event(ev)

    # 2. Trích xuất nhân vật, triều đại, địa danh & sự kiện theo từng chunk (chương/đời vua + overlap)
    if doc.chunks:
        for chunk in doc.chunks:
            sec_heading = chunk.section_heading or chunk.reign_or_dynasty or current_section
            sentences = split_sentences(chunk.text)
            sent_offsets: List[int] = []
            search_pos = 0
            for s in sentences:
                pos = chunk.text.find(s[:30], search_pos)
                if pos == -1:
                    pos = search_pos
                sent_offsets.append(pos)
                search_pos = pos + len(s[:30])

            def _chunk_locator(i: int, _s: str, offsets=sent_offsets, ch=chunk) -> Tuple[int, Optional[int]]:
                return ch.locate_page(offsets[i])

            _process_sentence_list(sentences, _chunk_locator, sec_heading)
    else:
        # Fallback tương thích ngược nếu ExtractedDocument được tạo thủ công không có chunks
        for page in doc.pages:
            sec = detect_section_heading(page)
            if sec:
                current_section = sec
            sentences = split_sentences(page.body)
            _process_sentence_list(
                sentences,
                lambda _i, _s, p=page: (p.file_page, p.printed_page),
                current_section,
            )

    return TransformedBundle(
        document=doc,
        events=list(events_by_code.values()),
        figures=list(figures_map.values()),
        dynasties=list(dynasties_map.values()),
        places=list(places_map.values()),
        records_extracted=records_extracted,
        records_skipped=records_skipped,
        dropped_logs=dropped_logs,
    )
