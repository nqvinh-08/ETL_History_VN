# ETL adapter design

## Current

Registry contains tabular timeline and generic history book adapters.

## Registry proposal

Add adapters only when structure differs and fixtures prove a need:

- history prose;
- chronicle/timeline/table;
- ancient/classic text;
- research document;
- administrative/statistical table;
- scan/OCR.

Each adapter declares recognition evidence, extraction/cleaning/chunking, metadata and validation.

Generic 0.6 fallback can mask misclassification; require unknown/low-confidence status instead of silently generic.
