# Data quality report

**Database:** `su_viet` read-only

## Counts

| Domain | Count |
| --- | --- |
| events | 779 |
| event_versions | 779 |
| figures | 458 |
| places | 761 |
| sources | 6 |
| event relations | 0 |
| event↔figure junction | 315 |
| event↔place junction | 579 |
| event citations | 783 |
| figure citations | 907 |
| place citations | 1809 |
| source passages | 2564 |
| PDF documents/pages | 6 / 1372 |

## Findings

- Missing event code/ID: 0.
- Missing version title/no summary-content/status: 0.
- Invalid event year range/month: 0.
- Exact normalized duplicate event/figure codes/names: 0.
- Place candidate duplicate groups: 3 (`Sông Cái`, `Sông Cầu`, `Sông Đào`)—not merged.
- Junction orphan rows: 0 for event/figure/place/source junctions checked.
- Event relation orphan/self-reference: 0 (table 0 rows).
- Citation missing source: 0.
- Passage missing document/page: 0.
- PDF duplicate/missing hash: 0.
- Verified figures/places: 0.
- Published+verified+conflict-free versions: 0.
- Verified event/figure/place citations: 0.
- Source bibliography missing: authors 6, publisher 5, published year 5, URL 6.
- Figure/place citations: no missing quote_text in 907/1809 rows.

## Citation-page checks

Event/figure/place citation file-page values all matched source/document/page in the audited aggregate: 783/783, 907/907, 1809/1809.

This is lineage integrity, not proof of citation relevance or human verification.

## Script/query summary

Read-only SELECTs covered catalog counts, required fields, status distributions, date contradictions, normalized duplicate candidates, FK anti-joins, relation integrity, citation source/page existence, passage/document/page joins and PDF hashes. Session used `PGOPTIONS=-c default_transaction_read_only=on`.

No DB write was performed.
