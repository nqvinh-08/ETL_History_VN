# Chunking and passage design

## Current

Chunker prioritizes chapter/reign headings, then sentence boundaries and word limits 1500–2500 with overlap.

## Strengths

- Keeps file/printed page spans.
- Preserves headings and multi-page spans.
- Overlap is explicit.

## Risks

- Fixed word limits can still split semantically unrelated sections.
- Heading detection regex is conservative/heuristic.
- Page headings are matched against cleaned body and may miss layout variants.
- Passage extraction should be validated against raw/cleaned text and footnotes.

## Required improvement

- Classification by paragraph/section first.
- Sentence split fallback only.
- No crossing unrelated event/section unless policy explicitly allows overlap.
- Raw text hash and offsets retained.
- Source-level tests for heading, footnote, Vietnamese punctuation and multi-page events.
