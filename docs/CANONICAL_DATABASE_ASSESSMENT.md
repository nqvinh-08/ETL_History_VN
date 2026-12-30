# Canonical database assessment

**Observed:** 2026-12-28  
**Conclusion:** **BLOCKED — no database is confirmed canonical.** No PostgreSQL data directory or volume was started, mounted, altered, or deleted for this assessment.

## Targets and evidence

| Target | Read-only evidence | Assessment |
| --- | --- | --- |
| Database selected by local `.env` | `su_viet` on PostgreSQL 17, host port 5432; the active server is `superset-db-1` and mounts `superset_db_home`. A read-only connection succeeds. | This is the current Backend target, not proof it is the intended/canonical project database. |
| Project Compose PostgreSQL | `su-viet-etl-postgres-1` is stopped; container metadata identifies PostgreSQL 16, `PGDATA=/var/lib/postgresql/data`, and mount `su-viet-etl_pgdata`. Initialization metadata includes database `suviet`; stored cluster contents and original credentials were not inspected. | Project-volume database; unavailable for comparison without a separately approved access/clone plan. |
| Canonical database | No owner confirmation, verified backup, or safe clone of both targets was available. | **Not established.** |
| Database containing the latest ETL data | The accessible `su_viet` contains 6 PDF documents, 1,372 page records, 2,564 passages and 9 ETL-run records. The stopped project volume was not inspected. | `su_viet` is the only target whose current ETL data was observed; latest-versus-volume cannot be compared. |

No password, connection string, API key, or other secret is reproduced here. Database commands were read-only; the separate local API reproduction used `PGOPTIONS` to enforce read-only transactions and only issued GET requests.

## Schema and data comparison

The accessible `su_viet` database has 31 of the 34 current `app`/`raw` tables. Its migration ledger contains `init.sql` and migrations 001–004, not `005_web_admin_security.sql`. The missing migration defines `app.admin_users`, `app.admin_refresh_tokens`, and `app.admin_audit_logs`, and adds archive/override columns used by the web API and dbt publication models.

Read-only aggregates on this target:

| Measure | Observed |
| --- | ---: |
| Events / event versions | 779 / 779 |
| Event versions in draft + needs-review state | 779 |
| Verified / published / superseded versions | 0 / 0 / 0 |
| Event versions with conflicts | 125 |
| Event versions missing parent event or source relation | 0 / 0 |
| Event-version citations | 783; 0 verified |
| Figures / places / dynasties | 458 / 761 / 38 |
| Sources / PDF documents / passages | 6 / 6 / 2,564 |
| Physical `dbt_marts.publish_events` rows | 23; 0 currently match an eligible version |

Prior read-only checks found all 783 event citation source/page references point to existing PDF pages. These figures describe only `su_viet`; they say nothing about the contents or freshness of `su-viet-etl_pgdata`.

## Canonical-target decision

The following identities must remain distinct:

- Backend target: the target assembled from `.env` and used by the local Backend process.
- `.env` target: currently `su_viet` on the active Superset PostgreSQL service.
- Project-volume database: the stopped PostgreSQL container backed by `su-viet-etl_pgdata`.
- Canonical database: **unknown** until the project owner identifies the system of record and confirms an approved access path.

Because the volume has not been safely compared, do not migrate `su_viet`, start Compose, reset credentials, run ETL, or rebuild marts on either target. It is not possible to conclude which target contains the newest or complete dataset.

## Safe next steps

1. Have the owner designate the canonical target and name its operational owner/consumers.
2. Confirm credentials through the existing secret-management channel; do not infer them from `.env`, Compose, or container initialization metadata.
3. Before inspecting the stopped volume, agree on a backup/restore or isolated-clone procedure that avoids concurrent PostgreSQL instances on the same data directory.
4. Compare PostgreSQL version, database/schema inventory, migration ledger, row counts, event states, source/page provenance, and ETL run timestamps from read-only clones.
5. Record the comparison and approve the destination before applying migration 005 or refreshing marts.

### Migration 005 execution plan (not executed)

`etl/db.py::DatabaseClient.ensure_schema()` applies every not-yet-recorded SQL file under `sql/migrations/` in sorted order and records its checksum in `raw.schema_migrations`. ETL pipeline and content-generation paths call `ensure_schema()`, so running them against an unconfirmed target could apply migration 005 implicitly. They must remain stopped until the target is approved.

- **Prechecks:** confirm canonical database identity and service consumers; inspect existing columns/tables and migration checksums on the approved target; confirm schema backup and successful restore to an isolated clone; confirm PostgreSQL lock/maintenance constraints; save a read-only pre-migration inventory.
- **Backup:** take a database backup with the authorized operational procedure, protect it as sensitive data, and prove it can be restored to a clone. Do not rely on a volume snapshot alone unless consistency/restore has been demonstrated.
- **Apply:** run the approved migration runner once against the approved target, not the general ETL pipeline. Confirm the migration ledger/checksum and the 3 admin tables plus archive/override columns.
- **Rollback:** migration 005 has no checked-in down migration. Rollback means restore the pre-migration backup to a controlled target and switch service configuration only after validation; do not attempt to reverse DDL manually or drop objects.
- **Postchecks:** compare all prior data counts and checksums/identifiers; verify new schema objects and constraints; call `/health/ready` and safe public GET endpoints; inspect application errors; preserve the original backup and migration logs.

No migration, database write, Compose startup, ETL, or dbt build was performed.

## Latest read-only API recheck

The configured `.env` target remains the observed `su_viet` database, but it is **not confirmed canonical**. A temporary Sử Việt FastAPI process on loopback port 8011 used `PGOPTIONS=-c default_transaction_read_only=on`; a GET to `/api/v1/events` reached PostgreSQL and returned HTTP 503, code `database_schema_mismatch`. Backend logs recorded SQLSTATE `42703` and `column e.admin_archived_at does not exist`, confirming migration 005 is still missing on that configured target. The temporary process was stopped after the check.

The unrelated application on host port 8000 that answered the earlier 404 is not evidence about either PostgreSQL target. The project volume `su-viet-etl_pgdata` remains stopped and unexamined; no volume was mounted, Compose was not started, and no comparison was made. Canonical identity and the database with the newest ETL contents therefore remain **BLOCKED**. `WEB_TEST_DB_URL` and `TEST_DB_URL` are unset, so no isolated database or Admin CRUD target is available.
