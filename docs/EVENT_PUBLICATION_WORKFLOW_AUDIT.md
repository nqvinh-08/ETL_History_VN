# Event publication workflow audit

**Observed:** 2026-12-28  
**Scope:** checked-in API/schema/dbt logic and read-only aggregates for configured `su_viet`. Admin writes and live publication were not exercised.

## State distinctions

These are different records/states and must not be reported as equivalent:

- `app.events`: stable event identity/code.
- `app.event_versions`: versioned event content and its `status`, `verification_status`, conflict flag and timestamps.
- A verified event version: `verification_status='verified'` and no conflict; this alone does not mean it is published.
- A public event version: published, verified, conflict-free, attached to an active event, and selected as the current eligible version.
- Event source relations: `app.event_version_sources` citations for a particular version; `verified` is separate from the event's version status.
- dbt publish tables: derived materialized outputs, not source-of-truth event versions.

On the configured `su_viet` target, all 779 versions are drafts/needs-review; 125 have conflicts; there are 0 verified, 0 published and 0 superseded versions. There are 783 event-version source relations and none is verified. No event version is currently publishable. This describes that database only; canonical status remains blocked.

## Public selection logic

`backend/app/api/public.py` defines `CURRENT_VERSIONS` as:

1. Filter `app.event_versions` to `status='published'`, `verification_status='verified'`, and `has_conflict=false`.
2. Select one eligible version per event using descending `version_no`, then `id`.
3. Join that selection to `app.events` and filter archived events.
4. Search, year filters, sort, count, and pagination use the same event/version filters.
5. Figure/place summaries are correlated subqueries over verified entities; they do not fan out event rows.

Thus a newer draft does not hide the most recent still-published version, and old non-published versions are not included. The list currently filters year ranges against `start_year` only; ranges overlapping a requested year while starting earlier will not match. That behavior needs a product decision before changing the historical range semantics.

On a correctly migrated schema with no eligible versions, `_page_result` returns a normal empty page and the typed response model accepts it. This is unit-tested. The configured target cannot reach that branch because the missing `events.admin_archived_at` column causes SQLSTATE 42703 first.

## Admin write/review/publish logic

Source inspection shows:

- Create makes event version 1 with `status='draft'` and `verification_status='needs_review'`.
- Editing creates a new version rather than overwriting the existing event version. Existing relations are copied; source citations copied to the new version are reset to unverified.
- Relation updates validate source/page existence and normalized quotation text against page body/footnotes, validate related IDs, write relations transactionally, reset source verification, and audit the change.
- `POST /admin/events/{code}/versions/{version_id}/publish` is restricted to admin roles. It rejects archived/missing versions, conflicts, missing title/content/time, years not covered by `app.periods`, and missing/invalid source pages. In one transaction it verifies source citations and timelines, marks the version `published` + `verified`, and writes an audit log.
- Figure/place verification has separate endpoints; it validates chronology/content and requires source citations containing quotes. Public event summaries include only verified figures/places.
- Admin event list/detail currently expose the latest version, not a browsable full version history. The source-page endpoint exists, but end-to-end Admin evidence review (version history, citations, page body/PDF, relations) is not confirmed in the UI.

The workflow is implemented in source, but **not proven operationally**: migration 005 tables/columns are missing on the inspected target, JWT configuration was previously found below the minimum signing-key length, no admin credentials were supplied, and no isolated `WEB_TEST_DB_URL` exists. No login or write request was sent.

## dbt mart integrity

The publish mart models are configured as tables, not incremental models. A successful dbt build recreates the table; ordinary ETL does not refresh dbt. The inspected physical `dbt_marts.publish_events` had 23 rows and 0 matched currently eligible source versions, so those rows are stale relative to the current source state. Public API reads `app` directly, not dbt marts.

This change adds archive filters to event, figure, and place publication models. Two singular dbt tests compare:

- the complete event mart with the currently eligible, non-archived event versions; and
- all three relation marts with the currently eligible, verified, non-archived relations, including verified source pages.

These tests and models now depend on migration 005's archive columns. `dbt parse` passed without connecting to PostgreSQL; no dbt build, data test, or full-refresh was run. Database-backed validation is blocked until the canonical target and a migrated isolated clone are available.

## Gaps and required verification

| Area | Current evidence | Status / next safe verification |
| --- | --- | --- |
| Version selection / no public drafts | Predicate and query unit assertions; no eligible live source versions | PARTIAL. Run PostgreSQL integration tests on a migrated isolated DB with multiple versions per event. |
| No duplicates / pagination / search / sorting | Count and page query use shared filters; response page contract unit-tested | PARTIAL. Verify with seeded fixtures in isolated DB, including page boundaries and tied sort keys. |
| Citation/page provenance | Relation validation checks text against page body/footnotes; aggregate references valid on `su_viet` | PARTIAL. Exercise admin review with test PDF pages and verify returned page/source details. |
| Admin auth/RBAC/CRUD/audit | Source code present; unauthenticated route unit test; no live login/mutation | UNVERIFIED. Run `backend/tests/test_postgres_integration.py` only with `WEB_TEST_DB_URL` and `DB_URL` pointing to the same migrated isolated test DB and a test-only JWT secret of at least 32 bytes. |
| Separate event verification then publication | Publish endpoint validates and verifies/publishes atomically | PARTIAL. Confirm whether owner requires a distinct verified-but-unpublished state/action. |
| Mart freshness | Existing physical rows stale; table materialization and equality tests checked in | BLOCKED. Run dbt tests/build on an approved migrated clone only. |

## Latest API routing and live-query evidence

The browser's `GET /api/v1/events` 404 came from the Vite proxy's upstream being the unrelated application on port 8000; it did not exercise this publication query. After the proxy was pointed at the Sử Việt API on loopback port 8011, a read-only GET reached this API and PostgreSQL. The request failed before returning rows with SQLSTATE `42703` because `app.events.admin_archived_at` is absent on the configured database (migration 005 is unapplied). The query builder's count executes first and includes the active-event archive predicate.

The code still selects the latest eligible published version per event, not the latest draft, and excludes conflict, unverified, and archived event records. `GET /api/v1/events/{code}` now declares the `PublicEventDetail` response schema and uses that same current-version CTE. The list returns a typed page, including a valid `200` empty page once its required schema exists. These are source/unit-test findings; no live publication result is available because the query currently returns 503.

No event state, citation verification, or publication state was modified. No Admin user was created: the isolated `WEB_TEST_DB_URL` is unset and the configured database is not confirmed canonical. Admin verification/publication and all database-backed anti-duplicate/current-version tests remain **BLOCKED** pending a migrated isolated test database.
