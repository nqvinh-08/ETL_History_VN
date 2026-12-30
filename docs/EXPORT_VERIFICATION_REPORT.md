# Export-only verification report

## Source implementation

CLI supports `--export-only --export-dir`. `export_documents()`:

- extracts without constructing `DatabaseClient`;
- does not call `run_etl`;
- creates destination;
- refuses existing output filename;
- exports `dataclasses.asdict(ExtractedDocument)` JSON UTF-8.

## Executed

Unit tests use an independent `.txt` fixture (no historical claim) and verify:

- JSON file created;
- Vietnamese UTF-8 preserved;
- metadata file name and file/page mapping;
- no overwrite.

`5 passed` for export/ETL quality source tests.

## Limitations

- Real Tap 1 PDF export was executed to `/tmp/phase6b_export`, not repository/database.
- Export JSON 673 pages, 290 chunks, 668 pages with body, 290 chunks with page spans and metadata hash.
- Offline raw pdftotext reported 669 text-bearing pages; adapter cleaned/body count 668, requiring further comparison for lost/removed one-page content.
- JSON readback/provenance is checked structurally, not against human ground truth.
- No CSV export contract exists.
- Exported OCR status/provenance is not fully modeled.
