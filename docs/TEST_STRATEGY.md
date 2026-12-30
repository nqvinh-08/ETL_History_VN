# Test strategy

## Safe baseline

- Backend unit tests not requiring PostgreSQL.
- Frontend Vitest and TypeScript/Vite build.
- Static route/schema inventory.
- dbt parse with nonconnecting placeholder environment.
- ETL config unit tests.

## Forbidden in the current environment

- Migration/seed on `su_viet`.
- DB INSERT/UPDATE/DELETE/reset/restore.
- Docker volume reset/change/start for project/shared targets.
- PostgreSQL integration tests unless explicitly configured against an approved isolated clone.
- Load/stress against production/shared databases.

## Required gates by type

| Type | Rule |
| --- | --- |
| Unit | Run affected suite and regression subset. |
| Integration | Only isolated approved PostgreSQL; fail closed if environment flags/DB name/role are unsafe. |
| Regression | Run affected backend/frontend/dbt/ETL suites based on change scope. |
| Backtest | Historical/data/ETL requires documented ground truth and human-reviewed samples. |
| Security | Source/static tests plus isolated DAST/authorization tests; no claims from source-only review. |

## PostgreSQL integration guardrails

Integration suite must refuse to run if:

- isolated DB URL/confirmation/disposable/write approval are missing or mismatched;
- database is `su_viet`, `suviet`, `postgres`, template or known shared/system DB;
- target is read-only or lacks isolated privileges;
- migration 005 is not present and verified.

## Phase 0 baseline

- Backend 48 passed.
- Frontend 8 passed.
- Frontend build passed.
- ETL config 3 passed.
- dbt parse passed with placeholders.
- PDF pipeline tests blocked because `cairo` missing.
- PostgreSQL integration blocked/not approved.

## Evidence policy

No `SKIP` may be reported as PASS. Integration success requires real DB execution, not mocks. HTTP 200 and successful builds are not sufficient for data correctness or end-to-end acceptance.
