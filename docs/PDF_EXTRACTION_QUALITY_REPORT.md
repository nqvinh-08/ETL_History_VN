# PDF extraction quality report

## Baseline PDF

`Lich-su-Viet-Nam-tap-1.pdf`: 673 PDF file pages; 669 text-bearing; 4 empty/whitespace via offline Poppler check. This does not prove 4 pages are visually blank or scan pages.

Live raw ETL log for run #1:

- pages_total/pages_extracted: 673/673
- tables_extracted: 68
- records_extracted: 305
- records_loaded: 257
- records_skipped: 699

## Counter interpretation

Source indicates:

- `records_extracted` is transform `_merge_event`/candidate counting and is not page count or event row count.
- `records_loaded` in loader increments for loaded event records, not all entities/passages/pages/tables.
- `records_skipped` combines transform skipped + validation rejected in loader.

The exact historical report 305/257/699 cannot be interpreted as pages or passages without run provenance and source code at that run. Later runs have different counters and should not be conflated.

## Verification limits

No OCR/scan ground truth was run. The 4 whitespace pages require visual/OCR diagnosis. No ingestion was rerun.
