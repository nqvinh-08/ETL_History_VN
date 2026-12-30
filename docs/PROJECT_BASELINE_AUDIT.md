# Phase 0 - Project baseline audit

**Date:** 2026-12-28

## A. Scope

Repository structure and source were inventoried. Existing production/security/auth reports were read. No database mutation or migration was performed.

## B. Repository inventory

- Backend: `backend/app`, FastAPI, psycopg, JWT/RBAC, CLI and unit/integration tests.
- Frontend: React/TypeScript/Vite pages, public/admin routes, auth and API client.
- ETL: `etl/`, PDF discovery/extraction/chunking/loading/review/content modules.
- dbt: staging/intermediate/marts/seeds/tests.
- SQL: bootstrap `sql/init.sql`, migrations 001–005.
- Documentation: architecture, database, API/event, auth and production audits.

## C. Source baseline

### Backend

Public API modules: 16 route operations in `app/api/public.py`.

Admin API modules: authentication plus dashboard/data-quality/map/events/figures/places/sources/ETL/users/audit routes in `app/api/admin.py`.

Protected routes use role dependencies; login/refresh/logout are public auth flows and `/auth/me` uses live DB role lookup.

### Frontend

Public routes include home, event/figure/place/timeline/source/search/map and detail pages. Admin routes include login, protected shell, dashboard, data quality, event/figure/place management, sources/map, ETL, users and audit log.

### SQL/dbt/ETL

- Migrations 001–004 source and 005 web-admin-security migration exist.
- dbt contains staging/intermediate/marts/seeds and tests.
- ETL has PDF readers/adapters/chunker/pipeline/load/validate/review/content modules.

## D. Baseline tests executed

| Test | Result | Note |
| --- | --- | --- |
| Backend safe unit selection | 48 passed | No integration tests |
| Frontend Vitest | 8 passed | |
| Frontend production build | PASS | `tsc --noEmit && vite build` |
| Root ETL config | 3 passed | |
| Root PDF pipeline tests | BLOCKED | collection lacks `cairo` in environment |
| dbt parse | PASS | with nonconnecting placeholder env vars |
| dbt build/execute | NOT RUN | would require DB and/or mutate |
| PostgreSQL integration | BLOCKED/SKIPPED | no approved isolated `WEB_TEST_DB_URL` |
| Live DB read/write | NOT RUN | prior read-only audits documented |

## E. Known blockers

- Migration 005 is absent in the known live target and not approved for execution.
- No approved isolated PostgreSQL clone or integration environment.
- Owner declined backup.
- JWT secret observed in prior audit not adequate.
- Live admin tables/accounts absent/not verified.
- PDF pipeline test dependency `cairo` missing.
- dbt build and live integration are not verified.
- Production data/publication has incomplete verified content and stale mart evidence documented separately.

## F. Acceptance criteria

- Repository/module inventory: PASS.
- Backend/frontend/API/route inventory: PASS.
- Migration/dbt/ETL inventory: PASS.
- Actual baseline test execution: PASS with explicit BLOCKED items.
- Major blockers identified: PASS.
- Database live mutation avoided: PASS.

## G. Conclusion

**PASS** for PHASE 0 baseline.

PHASE 1 starts source audit but is **BLOCKED** for migration execution/integrity and live clone backtest until an approved isolated PostgreSQL environment, backup/restore or owner-approved alternative and rollback plan exist.
