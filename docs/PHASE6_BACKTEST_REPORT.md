# PHASE 6 - PDF ETL backtest report

## Tests

| Test | Result |
| --- | --- |
| Phase 6 quality helpers | 3 passed |
| Stage 4 passage/content/entrypoint/review | 18 passed |
| PDF extraction adapter suites requiring cairo | BLOCKED: cairo/Python dependency unavailable |
| OCR/scan ground truth | BLOCKED: no fixtures/ground truth; tools exist but OCR not run |
| Live PDF ingestion | NOT RUN: would connect/load database |
| PDF text offline baseline | PASS: Poppler metadata/text check |

## Baseline

Tap 1: 673 file pages by pdfinfo/pdftotext; 669 text-bearing; 4 empty/whitespace. Live log run #1: 673/673 pages extracted; 68 tables; 305 extracted, 257 loaded, 699 skipped. Counter meaning requires run/source provenance; not interpreted as pages/passages.

## Source changes

- `etl/quality.py` page status/provenance/hash helpers.
- unit tests independent of DB.

## Remaining

- OCR fixtures and visual ground truth.
- Adapter/page/chunk fixtures for text, scan, columns, tables, headers, printed/file mismatch, corrupted PDF.
- Cairo environment.
- Export-only/dry-run verified behavior.
- PostgreSQL isolated idempotency/retry integration.

## Acceptance

Source-level architecture/provenance design: PARTIAL/PASS.

OCR and live/isolated integration: BLOCKED.

Overall Phase 6: BLOCKED, not PASS.
