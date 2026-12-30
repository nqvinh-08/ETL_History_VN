# Provenance and citation audit

## Traversal

The source model can represent:

`entity → app.*_sources/event_version_sources → app.sources → raw.pdf_documents → raw.document_pages/source_passages`.

File-page and printed-page fields are distinct concepts and must not be conflated.

## Read-only findings

- Event citations: 783/783 point to an existing source/document/file-page match.
- Figure citations: 907/907.
- Place citations: 1809/1809.
- Source passages: 2564/2564 have document/page join in the audited check.
- No missing citation source in three junctions.
- 0 citations are verified.
- Figure/place quote_text missing: 0.
- Source bibliographic metadata is incomplete.

## Limitations

This proves referential/page linkage, not whether quote/citation proves the attached historical claim. Relevance and human verification remain needed.

## Status model

Suggested states:

- VERIFIED: human review + adequate source evidence.
- NEEDS_REVIEW: data present without enough verification.
- CONFLICTED: multiple source disagreement.
- INSUFFICIENT_EVIDENCE: missing/weak evidence.
- REJECTED: reviewer rejection.

Existing schema has partial verification/status fields, not consistently all states. A separate migration proposal is required for a canonical evidence/review model.
