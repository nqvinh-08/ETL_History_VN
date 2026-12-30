# PDF ETL architecture audit

## Pipeline

`Discover → ensure schema → extract PDF → transform → validate → load → audit log`

Source modules: CLI, pipeline, pdf_reader/adapters/base/chunker, transform, validate, load.

## Findings

- PDF text uses Poppler `pdfinfo/pdftotext`; OCR fallback uses `pdftoppm+tesseract`.
- Table extraction via text/bbox.
- Generic and tabular adapters; registry chooses max score.
- Generic adapter always 0.6, so can win ties/unknown structure.
- Chunking is section/chapter/reign-aware then word/sentence bounded.
- Pipeline writes schema/log/data and has no verified export-only/dry-run mode.
- Retry uses failed file paths from loader and can reprocess.

## Missing/risks

- No document classification before extraction beyond adapter scoring.
- Page statuses not consistently modeled in source (quality helpers proposed).
- OCR availability and scan quality not fully verified.
- Checkpoint/resume per page not implemented.
- Pipeline ensure_schema/load is not safe for dry-run.

## Local baseline

Offline `pdfinfo/pdftotext` for Tap 1: 673 file pages; 669 pages had text; 4 empty/whitespace.
