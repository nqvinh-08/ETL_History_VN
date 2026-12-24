"""Validation: kiểm tra dữ liệu thiếu, tính hợp lệ của thời gian, căn cứ nguồn và phát hiện trùng lặp."""
from dataclasses import dataclass, field
from typing import List

from etl.transform.classifier import TransformedBundle, TransformedEvent


@dataclass
class ValidationReport:
    valid_events: List[TransformedEvent] = field(default_factory=list)
    rejected_count: int = 0
    warnings: List[str] = field(default_factory=list)


def validate_bundle(bundle: TransformedBundle) -> ValidationReport:
    """Kiểm tra chất lượng dữ liệu trích xuất trước khi nạp vào CSDL."""
    report = ValidationReport()
    page_texts = {p.file_page: (p.body + " " + p.raw_text) for p in bundle.document.pages}

    # 1. Kiểm tra tính hợp lệ năm sinh / năm mất của nhân vật
    for fig in bundle.figures:
        if fig.birth_year is not None and fig.death_year is not None and fig.birth_year > fig.death_year:
            report.warnings.append(
                f"Nhân vật '{fig.name}' có năm sinh ({fig.birth_year}) > năm mất ({fig.death_year}); bỏ qua mốc năm."
            )
            fig.birth_year = None
            fig.death_year = None

    # 2. Kiểm tra từng sự kiện
    seen_codes: set[str] = set()
    for ev in bundle.events:
        if not ev.title or not ev.citations:
            report.rejected_count += 1
            report.warnings.append(f"Bỏ qua sự kiện '{ev.event_code}': thiếu tiêu đề hoặc nguồn trích dẫn.")
            continue

        if ev.end_year is not None and ev.start_year > ev.end_year:
            report.warnings.append(
                f"Sự kiện '{ev.event_code}' có start_year ({ev.start_year}) > end_year ({ev.end_year}); xóa end_year."
            )
            ev.end_year = None

        if ev.event_code in seen_codes:
            report.rejected_count += 1
            continue
        seen_codes.add(ev.event_code)

        # Kiểm tra căn cứ từ trang PDF nguồn (chống suy diễn)
        grounded = False
        for cit in ev.citations:
            txt = page_texts.get(cit.file_page, "")
            sample = ev.summary[:40].strip()
            if sample and sample[:20] in txt:
                grounded = True
                break
        if not grounded and ev.citations:
            # Kiểm tra nới lỏng trên toàn bộ trang đã trích
            all_txt = " ".join(page_texts.values())
            if ev.title[:20] in all_txt:
                grounded = True
        if not grounded:
            report.warnings.append(
                f"Sự kiện '{ev.event_code}' không đối chiếu được nguyên văn trên trang nguồn; giữ ở trạng thái needs_review."
            )

        # Bảo đảm thứ tự sequence_no của timelines liên tục
        for idx, st in enumerate(ev.timelines, start=1):
            st.sequence_no = idx

        report.valid_events.append(ev)

    return report
