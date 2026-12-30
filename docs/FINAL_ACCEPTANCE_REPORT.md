# Critical event-list fix — acceptance report

**Date:** 2026-12-28  
**Overall result:** **BLOCKED / NOT ACCEPTED FOR PRODUCTION.** The observed Event API 404 is fixed: the Vite proxy now reaches the Sử Việt FastAPI service when it is running on its configured target. The live request then exposes the actual missing-migration error. Canonical database identity and production acceptance remain unresolved. No production data was changed.

## Current root cause confirmed

The current `Not Found` came from a Vite proxy target mismatch, not from the Event router or PostgreSQL:

- Browser request: `GET http://127.0.0.1:5173/api/v1/events?page=1&page_size=4&sort=newest`.
- Vite forwarded the unchanged `/api/v1/events` path to port 8000. That port served an unrelated **Stock Web App**; its OpenAPI had no Sử Việt event route and it returned `404 {"detail":"Not Found"}`. The Sử Việt backend and PostgreSQL were not reached.
- Vite now defaults to Sử Việt's local API on port 8011, supports `VITE_API_PROXY_TARGET`, and reports an unavailable upstream as JSON `503 backend_unavailable`.
- A GET through Vite to the Sử Việt API then reached the configured PostgreSQL database and returned `503 database_schema_mismatch`. Backend logs show SQLSTATE `42703`, `column e.admin_archived_at does not exist`; migration 005 is still unapplied.

An earlier incident also involved a missing `/api` proxy and SPA HTML; that historical diagnosis is retained in `EVENT_LIST_API_ROOT_CAUSE.md`. It is not the cause of the later `Not Found`.

## Acceptance criteria

| Criterion | Result | Evidence / blocker |
| --- | --- | --- |
| Identify canonical database | **BLOCKED** | `.env` points to `su_viet` on Superset PostgreSQL; project PostgreSQL volume is stopped and was not inspected. |
| Backend connected to approved database | **BLOCKED** | Backend connects to `.env` target; its canonical status is not confirmed. |
| Event API response contract | **PARTIAL** | OpenAPI confirms list/detail paths, list query parameters, and typed detail response. Unit tests cover 200 empty/populated pages and 404/503 codes. Live GET reaches PostgreSQL but returns 503 for missing migration 005; no live 200 is verified. |
| Frontend API proxy and states | **PASS for routing/error behavior** | Browser request to `/api/v1/events` now reaches Sử Việt API. Wrong endpoint, unreachable backend, DB/schema error, empty state, and retry have distinct handling. Live data remains unavailable. |
| Publication selection/business rules | **PARTIAL** | Source uses latest eligible published/verified/conflict-free version; 779 inspected versions are drafts/needs-review and none publishable. Database-backed behavior is blocked. |
| No stale data in Public API | **PARTIAL** | API reads eligible `app` versions, not dbt tables; actual request blocked by migration. dbt filters/tests strengthened but not run. |
| Migration 005 safely handled | **NOT RUN** | Migration is additive; target/canonical DB and verified backup are unresolved. |
| Admin login/RBAC/CRUD/review/publish | **BLOCKED** | Admin tables missing; no test DB or supplied credentials. No write requests were sent. |
| Regression tests | **UNIT PASS; integration BLOCKED** | Latest full backend suite: 19 passed, 5 skipped because `WEB_TEST_DB_URL` is unset. Frontend: 7 passed; TypeScript and Vite production build passed. |
| Responsive event error state | **PASS (smoke check)** | Browser at 320, 375, 768, and 1280 px; no horizontal overflow. Schema and backend-unavailable messages were observed separately. |
| No data loss | **PASS for this work** | Only read-only SQL/GET requests were used; no ETL, migration, dbt build, or database mutation occurred. |

## Code/tests changed

- `frontend/vite.config.ts`: default proxy moved off the conflicting port 8000, configurable upstream, and structured backend-unavailable response.
- `backend/app/main.py`, `backend/app/db.py`: stable API error codes; schema mismatch, database unavailable, unknown endpoint, and missing resource are distinct.
- `backend/app/api/public.py`, `backend/app/schemas.py`: typed event-list and event-detail response contracts; current published-version selection unchanged.
- `backend/tests/test_public_events_unit.py`, `backend/tests/test_api_contract.py`: response shape, parameters, current-version predicates, pagination/search/sort, event detail/404, route 404, schema and database failures.
- `frontend/src/api.ts`, `frontend/src/public.tsx`, `frontend/src/public.test.tsx`: endpoint/database/network error classification, proper retry/error display, and regression tests.
- `README.md`: local Vite/API port guidance; states there is no default Admin credential and credentials must not be stored in README/Git.
- New report: `docs/EVENT_API_404_ROOT_CAUSE.md`; related canonical database, publication workflow, and production audit documents updated.
- `dbt/models/marts/publish_*.sql` and `dbt/tests/assert_publish_*_current.sql`: exclude archived records and detect stale/invalid publication rows.

No commits or pushes were made.

## Required before production acceptance

1. Owner confirms the canonical database and approves an isolated backup/clone path for the project volume; do not mount/start it against the same data directory concurrently.
2. Verify backup restore and compare schema/migration ledger and source/version counts on clones.
3. Apply migration 005 only to the owner-approved target with a backup, maintenance window, and restore-based rollback plan.
4. Configure `WEB_TEST_DB_URL` and `DB_URL` to the same migrated isolated test database (never the application target) and a test-only JWT signing key of at least 32 bytes; run API, frontend browser, publication, and Admin CRUD/auth/audit integration tests there.
5. Run dbt publication model tests and rebuild only on that isolated clone; compare marts with source rows and verify no stale or orphan relations.
6. Rotate the previously exposed Gemini key and database password through the provider/secret manager after reviewing dependent services; provide a valid JWT signing secret. No key/password was changed here.

The explicit request to create an Admin account was not performed: no isolated test database is configured, the `.env` target is not confirmed canonical, and database writes were not approved. No password was written to README or Git.

Until the database and integration blockers are resolved, API routing/error handling is verified but the product's live event listing and Admin workflow are not accepted for production.

### Migration execution safeguards

`DatabaseClient.ensure_schema()` automatically applies pending SQL migrations, and ETL/content-generation call that method. Therefore do not start ETL against an unconfirmed target as a way to apply 005. Migration 005 has no down migration; the rollback plan must be restoration of a tested pre-migration backup to a controlled target, not manual DDL reversal. No migration runner was invoked.
