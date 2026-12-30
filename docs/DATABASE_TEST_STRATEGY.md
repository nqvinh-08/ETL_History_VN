# Database test strategy

## Current status

No approved isolated PostgreSQL test database is available. No database was created or used for writes. Read-only inspection of `su_viet` was permitted and performed with `default_transaction_read_only=on`.

## Safe static tests

- Migration source inventory and dependency order.
- 005 object/backend-contract checks.
- 005 idempotency/object syntax review.
- Migration 005 destructive-command source check.
- Unit suites that mock DB or do not connect.

## Integration guard

Do not run write integration unless all are present:

- Owner-approved disposable clone.
- exact URL and database-name confirmation.
- explicit disposable/write approval.
- not read-only.
- database name not shared/system/project production.
- least-privilege migration/runtime roles.
- migration 005 applied only in approved clone.

`backend/tests/test_postgres_integration.py` currently has these safeguards and refuses known shared/system database names. It was run for environment gating and skipped: 5 skipped.

## Tests that can write

- `backend/tests/test_postgres_integration.py`
- ETL DB/migration tests depending on environment
- migration/seed CLI
- dbt build/execute

They must not run against `su_viet` in this phase.

## Required when authorized

1. Catalog snapshot before 005.
2. Migration apply and ledger verification.
3. Second apply/re-run behavior.
4. Backend readiness, auth/RBAC/audit/refresh.
5. Constraint/index/null/default catalog assertions.
6. Orphan and FK integrity reads.
7. Rollback/forward recovery rehearsal.
8. Cleanup only in disposable clone.
