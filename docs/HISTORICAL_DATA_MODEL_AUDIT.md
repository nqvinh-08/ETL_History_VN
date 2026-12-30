# Historical data model audit

**Date:** 2026-12-28

## Scope

Source/schema and read-only `su_viet` audit. Session `transaction_read_only=on`; no writes.

## Entity model

- Events have stable `code` and versioned `event_versions`.
- Figures/places use stable integer IDs and source/alias tables.
- Sources/documents/pages/passages/citations are represented across app/raw.
- Event↔Figure/Place and source junction tables exist.
- Event↔Event table exists but no live rows.
- Direct Figure↔Place/figure relation tables were not identified.

## Time

- Version supports year/month/day and text/period fields.
- Live invalid range/month in audited rows: 0.
- Unknown/approximate time remains possible and should not be forced to exact dates.

## Provenance

- Page-level source junctions exist for events, figures and places.
- File-page and printed-page separation exists; printed/file mapping may differ and must remain explicit.
- Passages link document/file page in raw.

## Content review

- Event versions have status/verification/conflict fields.
- 779 versions; 654 draft needs_review conflict-free, 125 draft needs_review conflicted.
- 0 published+verified+conflict-free.
- Migration 005 archive/override/admin tables absent, so live public/archive audit is incomplete.

## Gaps

- No direct Figure↔Place relation contract/table identified.
- Review/confidence/reliability semantics are inconsistent across entities.
- 005 and geographic/provenance policy remain migration blockers.
