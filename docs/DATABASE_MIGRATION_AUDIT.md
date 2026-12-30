# Phase 1 - Database and migration readiness audit

**Date:** 2026-12-28

## Overall phase status

**BLOCKED** for migration execution and PostgreSQL integration.

Source/static validation scope is substantially complete, but the phase as a whole cannot be PASS until an owner-approved isolated PostgreSQL environment exists and migration execution/integration is authorized. No migration or database mutation was performed.

## Read-only live inspection

Session PostgreSQL:

- Database: `su_viet`
- `transaction_read_only=on`
- Migration ledger: `init.sql`, `001_historical_knowledge_db.sql`, `002_fix_etl_data_quality.sql`, `003_stage4_evidence_and_content_drafts.sql`, `004_aliases_and_review.sql`
- Migration 005: absent
- app tables: 23
- raw tables: 8
- admin tables: 0
- 005 archive/override columns: absent
- app/raw constraints: 98 catalog constraints (16 check, 35 FK, 31 primary, 16 unique)
- app/raw indexes: 59

This confirms prior audit evidence and was read-only. Counts/constraints should be rechecked after any approved migration.

## Migration source inventory

| Migration | Purpose | Source risk |
| --- | --- | --- |
| `init.sql` | Base raw/app schema | Foundation; runner/ledger compatibility needs review |
| `001` | Historical model, citations, timelines, conflicts, indexes | Broad additive/alter; sequence reset; references existing tables |
| `002` | Source/file-page citation PK/data quality | Updates rows, drops/readds PK constraint, must be compatible with live data |
| `003` | Passages, cache, content drafts/claims | Creates FK-linked tables and unique constraints |
| `004` | Aliases and period_text | Additive, indexes |
| `005` | Admin auth tables, archive/override columns | Additive in source, broad app API dependency, no rollback script |

## Cross-schema and app/raw/dbt relationships

- Backend public/admin and dbt models depend on `app`/`raw`.
- Migration 005 adds columns directly queried by public/admin SQL: `app.events.admin_archived_at`, figure/place archive/override columns.
- Without 005, public and admin routes can fail schema mismatch or be unable to operate.
- dbt models/marts are separate serving candidates and must not be assumed refreshed or publication-complete.
- Live prior audit documented stale/ineligible publish mart evidence; Phase 1 source/DB read-only inventory did not authorize dbt build.

## Constraints/defaults/nullability

- 005 admin tables have PK/FK/check/unique constraints source-defined.
- `admin_users.username` and role constraints; active default true.
- refresh token hash PK and user FK cascade.
- audit actor FK set null.
- archive columns nullable.
- figure/place overrides JSONB not null default `{}` and override status default/check.
- Live catalog cannot validate 005 objects because they are absent.

## Rollback

No down/rollback migration accompanies 005. Source statements are additive, but PostgreSQL is not guaranteed to leave a fully consistent state if a later statement fails unless wrapped/controlled. Migration runner/transaction policy and restore/forward rollback must be approved.

## Idempotency

005 uses `IF NOT EXISTS`/`ADD COLUMN IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS`, so re-running object creation is source-friendly. It does not prove ledger/checksum correctness or partial-application recovery. Migration 002 uses dynamic PK replacement and data updates; idempotency and live-data compatibility require isolated execution.

## 005/Auth/RBAC compatibility

Source and backend references agree on:

- `app.admin_users`
- `app.admin_refresh_tokens`
- `app.admin_audit_logs`
- live role/is_active lookup
- archive/override columns

The migration is compatible in source shape, but live integration is not verified.

## Tests that may write

- `backend/tests/test_postgres_integration.py` writes and deletes test data and refuses known shared/system DB names. It is opt-in and has explicit isolated environment guards.
- `tests/test_etl_pipeline.py` contains DB setup/migration behaviors and must not be run against `su_viet`.
- Migration/seed CLI is not run.

## Test environment

No approved isolated PostgreSQL test environment exists in the available evidence. Per current instruction, no database was created or used; only `su_viet` read-only catalog inspection was performed.

## Findings

### High

- Migration 005 absent and API/schema mismatch remains.
- No approved backup/restore/rollback rehearsal and owner declined backup.
- No isolated clone for migration execution.

### Medium

- 005 has no rollback/down strategy.
- Partial application/re-run policy needs explicit runner transaction/ledger handling.
- Migration 002 changes constraints and updates citation rows, requiring isolated data backtest.

### Low

- Static checks can drift unless migration-source tests remain synchronized.

## Phase acceptance

Source/static validation: **PASS**.

Migration execution: **BLOCKED**.

PostgreSQL integration: **BLOCKED**.

Overall Phase 1: **BLOCKED**, not PASS.
