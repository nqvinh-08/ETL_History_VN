# PHASE 6B - Backtest report

## Executed

| Test | Status | Evidence |
| --- | --- | --- |
| Export-only UTF-8/provenance/no-overwrite | PASS | 5 source tests |
| Real Tap 1 PDF export-only | PASS structural | 673 pages, 290 chunks, 290 chunks with page spans |
| OCR fallback on existing Tap 1 page | PASS smoke | nonempty Unicode/Vietnamese OCR |
| OCR languages/tools | PASS | vie/eng installed |
| Scan/low-quality/multi-column ground truth | BLOCKED | fixtures/expected text absent |
| Cairo fixtures | BLOCKED | project 3.12 lacks compatible binding |
| Live ingest/export PDF | NOT RUN/BLOCKED | export PDF needs fixture/DB-free verification; no ingest |
| DB integration/persistence | BLOCKED | prohibited |

## Cairo re-run

Project venv: `ModuleNotFoundError: No module named cairo`.

System Python can import cairo but is Python 3.14 and lacks project dependencies. No environment was changed.

## Export

Source export-only test passed. Real Tap 1 export was read back: 673 pages, 290 chunks, 290 chunks with page spans. Raw offline pdftotext had 669 text-bearing pages; export cleaned/body had 668, requiring one-page difference investigation. Provenance consistency remains not fully verified against human ground truth.

## Acceptance

Phase 6B source-level export/OCR smoke: PARTIAL/PASS.

Overall source-level acceptance: **BLOCKED** for complete OCR/Cairo/real-PDF export proof.
