# Data integrity regression

## Source/pure tests

- historical date/entity/duplicate/relation/citation/provenance tests pass.
- ETL page status/provenance/hash and export tests pass.
- quiz revision/scoring guards pass.
- content workflow/citation/revision tests pass.

## Read-only live audit

No FK/citation junction orphan in checked live anti-joins; passage/document/page integrity pass; 3 place duplicate candidates; 0 publishable versions; 005 absent.

Live isolated repeat ingest/revision/archive/quiz integration remains BLOCKED.
