# Data integrity root cause

## Scope and evidence

All live database observations below came from a read-only transaction against the configured `.env` target (`su_viet` on the active Superset PostgreSQL service), not the stopped project Compose volume. No ETL, evaluator, dbt build, migration, or write API was run.

- `raw.schema_migrations` contains `init.sql` and migrations 001–004, but not `005_web_admin_security.sql`.
- The target has 31 of the 34 `app`/`raw` base tables in the current SQL design. The three absent tables are the admin users, refresh-token, and audit-log tables defined by migration 005.
- `app.event_versions` has 779 rows; none currently satisfies `status='published'`, `verification_status='verified'`, and `has_conflict=false`.
- The physical `dbt_marts.publish_events` table has 23 rows; zero rows match a currently publishable event version when joined back to `app`.
- dbt declares marts as tables, while `run_pipeline.sh` only runs `dbt build` when explicitly given `--with-dbt`. Ordinary ETL updates `app`/`raw` without refreshing the marts. Public API SQL reads `app` directly; it does not consume these mart tables.
- The production-readiness audit observed 13 public API routes returning 503 because their SQL references archive/override columns from migration 005, which are absent on the configured target. The readiness endpoint now reports the missing migration rather than declaring the target ready after `SELECT 1`.

## Root causes

1. **Application schema is behind the checked-in web migration.** The API and migration 005 were introduced, but the configured database's migration ledger was not advanced. This explains the observed SQL failures; it does not establish whether that database is the intended deployment target.
2. **Publish marts can become stale.** Their table materialization is refreshed by dbt, not by the ETL loader. Since dbt is opt-in and public API does not read marts, ETL success alone does not imply current publish marts. The 23 physical rows are not evidence of verified/public content.
3. **No event is presently eligible for publication on the inspected target.** This follows from zero matching event versions, not from the absence of extracted data. Source pages and candidate records exist, but human verification/publishing has not been completed.

## Safe recovery sequence

1. Confirm which database is canonical and resolve the separate host `.env` versus project-volume targets using [DATABASE_CONNECTION_ROOT_CAUSE.md](DATABASE_CONNECTION_ROOT_CAUSE.md).
2. Take and verify a backup, then restore a clone into an isolated database. Do not apply migration 005 or rebuild marts against an unconfirmed target.
3. On the clone, compare the catalog to all current migrations, apply the missing forward migration, run backend integration and public/admin contract checks, then build dbt marts using an explicitly verified profile.
4. Compare the rebuilt marts with their source queries and check that public endpoints expose only verified, published, conflict-free data.
5. Schedule any production migration/refresh only after the owner approves the target, backup, maintenance window, and rollback plan.

No data correction or database write was performed during this investigation.
