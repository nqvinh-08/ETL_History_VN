# PDF ETL verification gaps

## OCR

Tools and Vietnamese language are installed. Direct `_ocr_single_page` on page 1 of existing Tap 1 PDF produced nonempty Vietnamese OCR text. A complete scan-PDF/low-quality/multi-column fixture matrix remains BLOCKED.

## Cairo

Cairo Python binding exists for system Python 3.14, while project `.venv312` is Python 3.12 and cannot import it. No system/user environment change was made.

## Export-only

Source CLI now supports `--export-only --export-dir` and export_documents has tests for UTF-8, provenance, and no-overwrite. Pipeline export constructs no DatabaseClient and does not call run_etl.

Real Tap 1 export to `/tmp` produced 673 pages and 290 chunks with page spans. Raw pdftotext reported 669 text-bearing pages versus 668 export pages with body, a one-page difference requiring investigation. Pipeline export constructs no DatabaseClient and does not call run_etl.

## Database

No database integration performed.
