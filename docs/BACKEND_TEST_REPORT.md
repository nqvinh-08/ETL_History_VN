# PHASE 3 - Backend test report

## Tests executed

| Test | Result |
| --- | --- |
| Backend API/unit/static selection | 61 passed |
| PostgreSQL integration | BLOCKED/SKIPPED - no approved isolated DB |
| Frontend Vitest/build | not changed in this phase; prior/available source build should be rerun in phase acceptance |
| Migration/seed/DB writes | NOT RUN |

## Backtest/source coverage

- Empty public event page, populated shape and pagination: source unit.
- Search/filter/count/rows: source unit.
- Missing route and DB/schema errors: source unit.
- Unauthorized admin route: source unit.
- Event type/status OpenAPI contract: source unit.
- Missing/invalid draft/archived live behavior: requires DB integration.

## Findings

- Event public status filter is fixed to published and should not expose drafts.
- Event detail uses code, not numeric id.
- Quiz API/schema absent.
- Direct relation and source passage contracts incomplete.
- Live public visibility cannot be claimed from mocks.

## Acceptance

Unit/source-level API contract: PASS for completed scope.

OpenAPI source: PASS for event inventory changes, not full API product completion.

PostgreSQL integration and live API: BLOCKED.

Overall: BLOCKED, not PASS.
