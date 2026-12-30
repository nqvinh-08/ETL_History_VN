# ETL idempotency and recovery

## Current source

- File hash skip unless force/retry.
- Loader reload cleanup and upserts.
- Raw document pages deleted/reinserted for reload.
- ETL run/file logs record status/error.

## Risks

- Reprocessing changed PDFs and stale cleanup need isolated DB verification.
- Pipeline has no page-level checkpoint/resume.
- Ensure schema and load happen before/within CLI, with no verified export-only mode.
- Retry can depend on database state and failed file paths.

## Proposed states

`discovered`, `metadata_ok`, `extracting`, `page_success/page_failed`, `ocr_needed`, `ocr_failed`, `transforming`, `validated`, `load_pending`, `completed`, `failed`, `skipped_unchanged`.

Checkpoint document/page plus raw/cleaned text and adapter metadata. Do not discard successful page output on later page failure.
