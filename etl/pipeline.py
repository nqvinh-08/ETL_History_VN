"""Bộ điều phối chính của pipeline ETL (Discover -> Extract -> Transform -> Validate -> Load -> Audit Log)."""
from datetime import datetime, timezone
from dataclasses import asdict
import logging
import json
from pathlib import Path
from typing import List, Optional

from etl.config import ETLConfig
from etl.db import DatabaseClient
from etl.extract import extract_pdf_document
from etl.extract.adapters import AdapterRegistry
from etl.extract.pdf_reader import PDFExtractionError, compute_sha256
from etl.load import DatabaseLoader
from etl.transform import transform_document
from etl.validate import validate_bundle


def _setup_logger(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("su_viet_etl")
    logger.setLevel(logging.INFO)
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fh = logging.FileHandler(log_dir / f"etl_{ts}.log", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger


def discover_input_files(pdf_dir: Path, single_file: Optional[Path] = None) -> List[Path]:
    """Tự động quét tất cả file PDF trong thư mục (hoặc file chỉ định), không phụ thuộc CSV."""
    if single_file is not None:
        return [single_file.resolve()]
    if not pdf_dir.exists():
        return []
    return sorted(p.resolve() for p in pdf_dir.rglob("*.pdf") if p.is_file())


def export_documents(
    config: ETLConfig,
    single_file: Optional[Path] = None,
    export_dir: Optional[Path] = None,
) -> dict:
    """Extract documents and export JSON without constructing or contacting a database."""
    destination = (export_dir or config.output_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    files = discover_input_files(config.pdf_dir, single_file=single_file)
    registry = AdapterRegistry()
    exported = []
    for file_path in files:
        doc = extract_pdf_document(
            file_path,
            registry=registry,
            metadata_overrides=config.metadata_overrides,
            chunk_min_words=config.chunk_min_words,
            chunk_max_words=config.chunk_max_words,
            chunk_overlap_words=config.chunk_overlap_words,
        )
        output_path = destination / f"{file_path.stem}.json"
        if output_path.exists():
            raise FileExistsError(f"Export output already exists: {output_path}")
        payload = asdict(doc)
        with output_path.open("x", encoding="utf-8") as output:
            json.dump(payload, output, ensure_ascii=False, indent=2)
        exported.append({"source": str(file_path), "output": str(output_path), "pages": len(doc.pages)})
    return {"exported": exported, "total": len(exported)}


def run_etl(
    config: ETLConfig,
    single_file: Optional[Path] = None,
    force: bool = False,
    retry_failed: bool = False,
) -> dict:
    """Chạy toàn bộ pipeline ETL đa tài liệu PDF (Extract -> Transform -> Validate -> Load)."""
    logger = _setup_logger(config.log_dir)
    init_sql = config.project_root / "sql" / "init.sql"
    db = DatabaseClient(config.db_url, init_sql_path=init_sql)
    db.ensure_schema()

    loader = DatabaseLoader(db, config.seeds_dir)
    loader.seed_periods(config.seeds_dir)
    registry = AdapterRegistry()

    if retry_failed:
        files = [Path(p).resolve() for p in loader.get_failed_file_paths() if Path(p).exists()]
    else:
        files = discover_input_files(config.pdf_dir, single_file=single_file)

    logger.info("Phát hiện %d tài liệu đầu vào (backend=%s, retry_failed=%s).", len(files), db.backend, retry_failed)

    with db.transaction():
        db.execute("insert into raw.etl_runs(total_files, status) values (%s, 'running')", (len(files),))
        run_row = db.fetchone("select max(id) from raw.etl_runs")
        assert run_row is not None
        run_id = int(run_row[0])

    processed_files = 0
    skipped_files = 0
    failed_files = 0
    total_extracted = 0
    total_loaded = 0
    total_skipped = 0
    errors: List[str] = []

    for file_path in files:
        file_started = datetime.now(timezone.utc).isoformat()
        file_name = file_path.name
        file_size = file_path.stat().st_size if file_path.exists() else 0
        file_hash: Optional[str] = None
        adapter_name: Optional[str] = None
        pages_total = 0
        pages_extracted = 0
        tables_extracted = 0
        rec_extracted = 0
        rec_loaded = 0
        rec_skipped = 0
        error_stage: Optional[str] = None
        error_message: Optional[str] = None
        status = "failed"

        try:
            if not file_path.exists() or file_size == 0:
                raise PDFExtractionError(f"File không tồn tại hoặc rỗng (0 bytes): {file_name}")

            file_hash = compute_sha256(file_path)
            if not force and not retry_failed and loader.is_file_unchanged(file_hash):
                status = "skipped_unchanged"
                skipped_files += 1
                logger.info("[SKIP] %s (checksum không đổi: %s...)", file_name, file_hash[:12])
            else:
                error_stage = "extract"
                doc = extract_pdf_document(
                    file_path,
                    registry=registry,
                    metadata_overrides=config.metadata_overrides,
                    chunk_min_words=config.chunk_min_words,
                    chunk_max_words=config.chunk_max_words,
                    chunk_overlap_words=config.chunk_overlap_words,
                )
                adapter_name = doc.adapter_name
                pages_total = doc.metadata.page_count
                pages_extracted = len(doc.pages)
                tables_extracted = doc.total_tables
                for fw in doc.font_warnings:
                    logger.warning("[FONT] %s", fw)

                error_stage = "transform"
                bundle = transform_document(doc)
                rec_extracted = bundle.records_extracted
                all_drops = doc.dropped_logs + bundle.dropped_logs
                if all_drops:
                    logger.info("[DROP-AUDIT] %s: ghi nhận %d mục bị loại (extract=%d, transform=%d).", file_name, len(all_drops), len(doc.dropped_logs), len(bundle.dropped_logs))

                error_stage = "validate"
                report = validate_bundle(bundle)
                for w in report.warnings[:10]:
                    logger.warning("[VALIDATE] %s: %s", file_name, w)

                error_stage = "load"
                rec_loaded, rec_skipped = loader.load_bundle(bundle, report)

                error_stage = None
                status = "completed"
                processed_files += 1
                total_extracted += rec_extracted
                total_loaded += rec_loaded
                total_skipped += rec_skipped
                logger.info(
                    "[OK] %s | adapter=%s | pages=%d | chunks=%d | figures=%d | dynasties=%d | places=%d | events=%d (loaded=%d)",
                    file_name, adapter_name, pages_extracted, doc.total_chunks,
                    len(bundle.figures), len(bundle.dynasties), len(bundle.places),
                    rec_extracted, rec_loaded,
                )

        except Exception as exc:
            failed_files += 1
            error_message = str(exc)
            errors.append(f"{file_name} ({error_stage or 'init'}): {error_message}")
            logger.error("[FAIL] %s | stage=%s | error=%s", file_name, error_stage, error_message)
            loader.mark_file_failed(str(file_path), file_name, file_hash, error_message)

        finally:
            file_finished = datetime.now(timezone.utc).isoformat()
            with db.transaction():
                db.execute(
                    "insert into raw.etl_file_logs("
                    "run_id, file_name, file_path, file_hash, file_size, adapter_name, "
                    "started_at, finished_at, status, pages_total, pages_extracted, tables_extracted, "
                    "records_extracted, records_loaded, records_skipped, error_stage, error_message) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        run_id, file_name, str(file_path), file_hash, file_size, adapter_name,
                        file_started, file_finished, status, pages_total, pages_extracted, tables_extracted,
                        rec_extracted, rec_loaded, rec_skipped, error_stage, error_message,
                    ),
                )

    run_status = "completed"
    if len(files) == 0 and not retry_failed:
        run_status = "no_files_found"
        logger.warning("Không tìm thấy file PDF nào trong %s.", config.pdf_dir)
    elif failed_files > 0 and processed_files > 0:
        run_status = "completed_with_errors"
    elif failed_files > 0 and processed_files == 0 and skipped_files == 0:
        run_status = "failed"

    with db.transaction():
        db.execute(
            "update raw.etl_runs set finished_at=now(), status=%s, processed_files=%s, "
            "skipped_files=%s, failed_files=%s, records_extracted=%s, records_loaded=%s, "
            "records_skipped=%s, error_summary=%s where id=%s",
            (
                run_status, processed_files, skipped_files, failed_files,
                total_extracted, total_loaded, total_skipped,
                "\n".join(errors) if errors else None,
                run_id,
            ),
        )

    db.close()

    summary = {
        "run_id": run_id,
        "status": run_status,
        "total_files": len(files),
        "processed_files": processed_files,
        "skipped_files": skipped_files,
        "failed_files": failed_files,
        "records_extracted": total_extracted,
        "records_loaded": total_loaded,
        "records_skipped": total_skipped,
        "errors": errors,
    }
    logger.info("Kết thúc ETL run #%d: %s", run_id, summary)
    return summary
