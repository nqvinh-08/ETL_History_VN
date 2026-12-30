# Project master plan - Sử Việt

**Updated:** 2026-12-28

## Current phase

PHASE 0 discovery/baseline completed; PHASE 1 database/migration readiness is **BLOCKED** pending an approved isolated PostgreSQL clone and approved migration/rollback process.

## Phase roadmap

| Phase | Objective | State |
| --- | --- | --- |
| 0 | Repository/database/source baseline | PASS |
| 1 | Migration/schema readiness | BLOCKED - no approved isolated test DB; owner declined backup |
| 2 | Auth/RBAC completion | SOURCE REVIEW COMPLETE; live integration BLOCKED |
| 3 | Backend API completion | NOT STARTED / partial source |
| 4 | Frontend completion | NOT STARTED / partial source |
| 5 | Historical data/model quality | NOT STARTED; live data audit exists |
| 6 | PDF ETL completion | NOT STARTED / partial source |
| 7 | Review/publishing workflow | NOT STARTED / partial source |
| 8 | Quiz system | NOT STARTED |
| 9 | E2E/regression | BLOCKED without approved test environment |
| 10 | Performance/security audit | PARTIAL |
| 11 | Deployment readiness | BLOCKED |

## PHASE 0 scope

- Repository and module inventory.
- Backend public/admin route inventory.
- Frontend route/component inventory.
- Migration and dbt/ETL inventory.
- Existing documentation and prior live read-only audit.
- Safe baseline tests.

## Quality gates

No phase advances past a quality gate if mandatory tests are skipped or not runnable. `SKIP` is not `PASS`. Database writes require explicit separate approval.

## Operating constraints

- Only `su_viet` is identified as the current target; canonical/Compose-target ambiguity remains.
- Owner declined backup; migration/database writes are not authorized.
- No migration, seed, account bootstrap or DB mutation was performed.
- No Docker volume reset/start/restore or `.env` edit was performed.
- No commit/push/reset/checkout was performed.
