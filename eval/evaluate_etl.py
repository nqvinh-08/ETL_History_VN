"""Đo chất lượng ETL (Precision, Recall, F1 cho sự kiện, năm, nhân vật, địa danh, số trang & độ dài nội dung).

Chạy được trên cả nhánh `main` và các nhánh sửa để so sánh trước/sau:
  python3 -m eval.evaluate_etl --ground-truth eval/ground_truth.json --output eval/report_branch.json
  python3 -m eval.evaluate_etl --compare eval/report_main.json eval/report_branch.json
"""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import statistics
import sys
import tempfile
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
import unicodedata


def _norm_text(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


def _title_tokens(s: str) -> Set[str]:
    norm = re.sub(r"[^\w\s]", " ", _norm_text(s))
    stop = {"năm", "ngày", "tháng", "tại", "ở", "trên", "của", "và", "các", "cuộc", "sự", "kiện"}
    return {t for t in norm.split() if len(t) >= 2 and t not in stop}


def _events_match(gt_title: str, pred_title: str) -> bool:
    gt_n = _norm_text(gt_title)
    pr_n = _norm_text(pred_title)
    if not gt_n or not pr_n:
        return False
    if gt_n in pr_n or pr_n in gt_n:
        return True
    ta, tb = _title_tokens(gt_n), _title_tokens(pr_n)
    if not ta or not tb:
        return False
    jaccard = len(ta & tb) / len(ta | tb)
    return jaccard >= 0.35


@dataclass
class PRFCounts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) > 0 else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) > 0 else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return (2 * p * r / (p + r)) if (p + r) > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
        }


def compute_length_stats(texts: Sequence[Optional[str]]) -> Dict[str, Any]:
    """Thống kê độ dài (ký tự & từ) và số bản ghi rỗng cho danh sách văn bản."""
    total = len(texts)
    non_empty = [t.strip() for t in texts if t and t.strip()]
    empty_count = total - len(non_empty)
    if not non_empty:
        return {
            "total": total,
            "non_empty": 0,
            "empty": empty_count,
            "min_chars": 0,
            "avg_chars": 0.0,
            "median_chars": 0.0,
            "max_chars": 0,
            "avg_words": 0.0,
        }
    char_lens = [len(t) for t in non_empty]
    word_lens = [len(t.split()) for t in non_empty]
    return {
        "total": total,
        "non_empty": len(non_empty),
        "empty": empty_count,
        "min_chars": min(char_lens),
        "avg_chars": round(statistics.mean(char_lens), 1),
        "median_chars": round(statistics.median(char_lens), 1),
        "max_chars": max(char_lens),
        "avg_words": round(statistics.mean(word_lens), 1),
    }


def _match_set_counts(gt_items: Set[str], pred_items: Set[str]) -> Tuple[int, int, int]:
    tp = len(gt_items & pred_items)
    fp = len(pred_items - gt_items)
    fn = len(gt_items - pred_items)
    return tp, fp, fn


def _match_event_lists(gt_events: List[Dict[str, Any]], pred_events: List[Dict[str, Any]]) -> Tuple[int, int, int]:
    used_pred: Set[int] = set()
    tp = 0
    for ge in gt_events:
        gt_title = str(ge.get("title") or "")
        matched_idx: Optional[int] = None
        for idx, pe in enumerate(pred_events):
            if idx in used_pred:
                continue
            if _events_match(gt_title, str(pe.get("title") or "")):
                matched_idx = idx
                break
        if matched_idx is not None:
            used_pred.add(matched_idx)
            tp += 1
    fn = len(gt_events) - tp
    fp = len(pred_events) - tp
    return tp, fp, fn


def load_predictions_from_postgres(db_url: str) -> Dict[str, Any]:
    """Đọc kết quả đã ETL từ PostgreSQL (schema raw và app)."""
    import psycopg

    con = psycopg.connect(db_url)
    try:
        pages_printed: Dict[Tuple[str, int], Optional[int]] = {}
        for fname, fpage, ppage in con.execute(
            "select d.file_name, p.file_page, p.printed_page "
            "from raw.document_pages p join raw.pdf_documents d on d.id = p.document_id"
        ):
            pages_printed[(str(fname), int(fpage))] = int(ppage) if ppage is not None else None

        page_events: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
        for fname, fpage, title, sy, ey in con.execute(
            "select d.file_name, coalesce(evs.file_page, evs.printed_page), v.title, v.start_year, v.end_year "
            "from app.event_version_sources evs "
            "join app.event_versions v on v.id = evs.event_version_id "
            "join raw.pdf_documents d on d.source_id = evs.source_id"
        ):
            if fpage is None:
                continue
            key = (str(fname), int(fpage))
            page_events.setdefault(key, []).append(
                {
                    "title": str(title or ""),
                    "start_year": int(sy) if sy is not None else None,
                    "end_year": int(ey) if ey is not None else None,
                }
            )

        page_figures: Dict[Tuple[str, int], Set[str]] = {}
        for fname, fpage, name in con.execute(
            "select d.file_name, fs.file_page, f.name "
            "from app.figure_sources fs "
            "join app.figures f on f.id = fs.figure_id "
            "join raw.pdf_documents d on d.source_id = fs.source_id"
        ):
            if fpage is None:
                continue
            page_figures.setdefault((str(fname), int(fpage)), set()).add(_norm_text(str(name)))

        page_places: Dict[Tuple[str, int], Set[str]] = {}
        for fname, fpage, name in con.execute(
            "select d.file_name, ps.file_page, p.source_name "
            "from app.place_sources ps "
            "join app.places p on p.id = ps.place_id "
            "join raw.pdf_documents d on d.source_id = ps.source_id"
        ):
            if fpage is None:
                continue
            page_places.setdefault((str(fname), int(fpage)), set()).add(_norm_text(str(name)))

        summaries = [r[0] for r in con.execute("select summary from app.event_versions")]
        contents = [r[0] for r in con.execute("select content from app.event_versions")]
        biographies = [r[0] for r in con.execute("select biography from app.figures")]

        return {
            "pages_printed": pages_printed,
            "page_events": page_events,
            "page_figures": page_figures,
            "page_places": page_places,
            "length_stats": {
                "event_summary": compute_length_stats(summaries),
                "event_content": compute_length_stats(contents),
                "figure_biography": compute_length_stats(biographies),
            },
        }
    finally:
        con.close()


def _normalize_gt_events(raw_events: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for item in raw_events or []:
        if item is None:
            continue
        if isinstance(item, str):
            t = item.strip()
            if t:
                out.append({"title": t, "start_year": None, "end_year": None})
        elif isinstance(item, dict):
            title = str(item.get("title") or item.get("name") or "").strip()
            sy = item.get("start_year") if item.get("start_year") is not None else item.get("year")
            ey = item.get("end_year")
            if title:
                out.append({"title": title, "start_year": sy, "end_year": ey})
    return out


def _normalize_gt_names(raw_items: Any) -> Set[str]:
    out: Set[str] = set()
    for item in raw_items or []:
        if item is None:
            continue
        if isinstance(item, str):
            n = _norm_text(item)
            if n:
                out.add(n)
        elif isinstance(item, dict):
            n = _norm_text(str(item.get("name") or item.get("title") or ""))
            if n:
                out.add(n)
    return out


def evaluate_predictions(
    ground_truth_pages: List[Dict[str, Any]],
    predictions: Dict[str, Any],
    include_empty: bool = False,
) -> Dict[str, Any]:
    """Tính Precision/Recall/F1 từ ground truth và predictions đã trích xuất."""
    ev_counts = PRFCounts()
    yr_counts = PRFCounts()
    fig_counts = PRFCounts()
    plc_counts = PRFCounts()
    pg_counts = PRFCounts()

    evaluated_pages = 0
    page_errors: List[Dict[str, Any]] = []
    for gt in ground_truth_pages:
        gt_events = _normalize_gt_events(gt.get("events"))
        gt_figs = _normalize_gt_names(gt.get("figures"))
        gt_plcs = _normalize_gt_names(gt.get("places"))
        gt_pp = gt.get("printed_page")
        if not include_empty and gt_pp is None and not gt_events and not gt_figs and not gt_plcs:
            continue

        evaluated_pages += 1
        key = (str(gt["file_name"]), int(gt["file_page"]))

        # 1. Sự kiện
        pred_evs = predictions["page_events"].get(key, [])
        tp, fp, fn = _match_event_lists(gt_events, pred_evs)
        ev_counts.tp += tp
        ev_counts.fp += fp
        ev_counts.fn += fn
        ev_fp_titles = [
            pe.get("title") for pe in pred_evs
            if not any(_events_match(str(ge.get("title") or ""), str(pe.get("title") or "")) for ge in gt_events)
        ]
        ev_fn_titles = [
            ge.get("title") for ge in gt_events
            if not any(_events_match(str(ge.get("title") or ""), str(pe.get("title") or "")) for pe in pred_evs)
        ]

        # 2. Năm (so khớp tập (start_year, end_year))
        gt_years = {
            (e.get("start_year"), e.get("end_year"))
            for e in gt_events
            if e.get("start_year") is not None
        }
        pred_years = set()
        for pe in pred_evs:
            if pe.get("start_year") is not None:
                if (pe.get("start_year"), None) in gt_years and (pe.get("start_year"), pe.get("end_year")) not in gt_years:
                    pred_years.add((pe.get("start_year"), None))
                else:
                    pred_years.add((pe.get("start_year"), pe.get("end_year")))
        y_tp, y_fp, y_fn = _match_set_counts(
            {str(x) for x in gt_years},
            {str(x) for x in pred_years},
        )
        yr_counts.tp += y_tp
        yr_counts.fp += y_fp
        yr_counts.fn += y_fn

        # 3. Nhân vật
        pred_figs = predictions["page_figures"].get(key, set())
        f_tp, f_fp, f_fn = _match_set_counts(gt_figs, pred_figs)
        fig_counts.tp += f_tp
        fig_counts.fp += f_fp
        fig_counts.fn += f_fn

        # 4. Địa danh
        pred_plcs = predictions["page_places"].get(key, set())
        p_tp, p_fp, p_fn = _match_set_counts(gt_plcs, pred_plcs)
        plc_counts.tp += p_tp
        plc_counts.fp += p_fp
        plc_counts.fn += p_fn

        # 5. Số trang in
        pred_pp = predictions["pages_printed"].get(key)
        if gt_pp is not None or include_empty:
            if gt_pp is not None and pred_pp == gt_pp:
                pg_counts.tp += 1
            elif gt_pp is not None and pred_pp is None:
                pg_counts.fn += 1
            elif gt_pp is not None and pred_pp is not None and pred_pp != gt_pp:
                pg_counts.fp += 1
                pg_counts.fn += 1
            elif gt_pp is None and pred_pp is not None:
                pg_counts.fp += 1

        page_errors.append(
            {
                "file_name": key[0],
                "file_page": key[1],
                "events_fp": ev_fp_titles,
                "events_fn": ev_fn_titles,
                "years_fp": sorted(str(y) for y in (pred_years - gt_years)),
                "years_fn": sorted(str(y) for y in (gt_years - pred_years)),
                "figures_fp": sorted(pred_figs - gt_figs),
                "figures_fn": sorted(gt_figs - pred_figs),
                "places_fp": sorted(pred_plcs - gt_plcs),
                "places_fn": sorted(gt_plcs - pred_plcs),
                "printed_page_gt": gt_pp,
                "printed_page_pred": pred_pp,
            }
        )

    return {
        "total_template_pages": len(ground_truth_pages),
        "evaluated_pages": evaluated_pages,
        "metrics": {
            "events": ev_counts.to_dict(),
            "years": yr_counts.to_dict(),
            "figures": fig_counts.to_dict(),
            "places": plc_counts.to_dict(),
            "printed_page": pg_counts.to_dict(),
        },
        "length_stats": predictions["length_stats"],
        "page_errors": page_errors,
    }


def run_evaluation(
    ground_truth_path: Path,
    pdf_dir: Path,
    db_url: Optional[str] = None,
    read_only_db: bool = False,
    include_empty: bool = False,
) -> Dict[str, Any]:
    """Chạy ETL trên các PDF có mặt trong ground_truth vào database test PostgreSQL riêng và chấm điểm."""
    gt_data = json.loads(ground_truth_path.read_text(encoding="utf-8"))
    gt_pages = gt_data.get("pages", [])
    target_files = sorted({str(p["file_name"]) for p in gt_pages})

    eval_db_url = db_url or os.environ.get("TEST_DB_URL", "").strip()
    if not eval_db_url:
        raise RuntimeError(
            "Thiếu TEST_DB_URL (hoặc --db-url) trỏ tới database PostgreSQL test riêng (không dùng database suviet)."
        )

    if read_only_db:
        preds = load_predictions_from_postgres(eval_db_url)
        return evaluate_predictions(gt_pages, preds, include_empty=include_empty)

    from etl.config import ETLConfig
    from etl.pipeline import run_etl

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cfg = ETLConfig(
            pdf_dir=pdf_dir,
            db_url=eval_db_url,
            output_dir=tmp / "output",
            log_dir=tmp / "logs",
        )
        for fname in target_files:
            fpath = pdf_dir / fname
            if fpath.exists():
                run_etl(cfg, single_file=fpath, force=True)

        preds = load_predictions_from_postgres(eval_db_url)
        return evaluate_predictions(gt_pages, preds, include_empty=include_empty)


def format_report(report: Dict[str, Any]) -> str:
    lines = [
        f"Trang đã chấm: {report['evaluated_pages']} / {report['total_template_pages']}",
        "",
        "=== PRECISION / RECALL / F1 ===",
        f"{'Hạng mục':<15} {'TP':>5} {'FP':>5} {'FN':>5} {'Prec':>8} {'Rec':>8} {'F1':>8}",
    ]
    for name, m in report["metrics"].items():
        lines.append(
            f"{name:<15} {m['tp']:>5} {m['fp']:>5} {m['fn']:>5} "
            f"{m['precision']:>8.3f} {m['recall']:>8.3f} {m['f1']:>8.3f}"
        )
    lines.append("")
    lines.append("=== ĐỘ DÀI NỘI DUNG ===")
    lines.append(f"{'Trường':<18} {'Tổng':>6} {'Có ND':>6} {'Rỗng':>6} {'TB ký tự':>10} {'TB từ':>8} {'Max':>8}")
    for field_name, st in report["length_stats"].items():
        lines.append(
            f"{field_name:<18} {st['total']:>6} {st['non_empty']:>6} {st['empty']:>6} "
            f"{st['avg_chars']:>10.1f} {st['avg_words']:>8.1f} {st['max_chars']:>8}"
        )
    return "\n".join(lines)


def format_comparison(before: Dict[str, Any], after: Dict[str, Any]) -> str:
    lines = [
        "=== SO SÁNH CHẤT LƯỢNG (TRƯỚC -> SAU) ===",
        f"{'Hạng mục':<15} {'F1 Trước':>10} {'F1 Sau':>10} {'Chênh':>10}",
    ]
    for name in before["metrics"]:
        b_f1 = before["metrics"][name]["f1"]
        a_f1 = after["metrics"][name]["f1"]
        diff = a_f1 - b_f1
        lines.append(f"{name:<15} {b_f1:>10.3f} {a_f1:>10.3f} {diff:>+10.3f}")
    lines.append("")
    lines.append(f"{'Trường':<18} {'TB ký tự Trước':>15} {'TB ký tự Sau':>15} {'Chênh':>10}")
    for field_name in before["length_stats"]:
        b_avg = before["length_stats"][field_name]["avg_chars"]
        a_avg = after["length_stats"][field_name]["avg_chars"]
        lines.append(f"{field_name:<18} {b_avg:>15.1f} {a_avg:>15.1f} {a_avg - b_avg:>+10.1f}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Đánh giá chất lượng trích xuất ETL trên PostgreSQL test database.")
    p.add_argument("--ground-truth", type=Path, default=Path("eval/ground_truth_template.json"), help="File JSON đáp án chuẩn")
    p.add_argument("--pdf-dir", type=Path, default=Path("data/pdf"), help="Thư mục PDF")
    p.add_argument("--db-url", type=str, default=None, help="Chuỗi kết nối PostgreSQL test riêng (hoặc set TEST_DB_URL)")
    p.add_argument("--read-only-db", action="store_true", help="Chỉ đọc dữ liệu có sẵn trong DB, không chạy lại ETL")
    p.add_argument("--include-empty", action="store_true", help="Chấm cả các trang chưa điền đáp án")
    p.add_argument("--output", type=Path, default=None, help="Lưu kết quả JSON để so sánh giữa các nhánh")
    p.add_argument("--compare", nargs=2, type=Path, metavar=("BEFORE_JSON", "AFTER_JSON"), help="So sánh 2 file báo cáo JSON")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.compare:
        before = json.loads(args.compare[0].read_text(encoding="utf-8"))
        after = json.loads(args.compare[1].read_text(encoding="utf-8"))
        print(format_comparison(before, after))
        return 0

    report = run_evaluation(
        ground_truth_path=args.ground_truth,
        pdf_dir=args.pdf_dir,
        db_url=args.db_url,
        read_only_db=args.read_only_db,
        include_empty=args.include_empty,
    )
    print(format_report(report))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
