# Database connection root cause

## Read-only evidence

- The local `.env` connection target resolves to database `su_viet`, role `superset`, on `localhost:5432`. Its `DB_URL` fields match the configured `PGHOST`, `PGPORT`, `PGUSER`, and `PGDATABASE`; credential values are intentionally omitted.
- A read-only PostgreSQL query connected successfully to that target (PostgreSQL 17.10). The target contains 31 base tables in `app`/`raw`; its migration ledger ends at `004_aliases_and_review.sql` plus `init.sql`.
- Docker metadata identifies the listener on host port 5432 as the running `superset-db-1` container, backed by volume `superset_db_home`.
- The project Compose database is a separate PostgreSQL 16 container, `su-viet-etl-postgres-1`, currently stopped and attached to `su-viet-etl_pgdata`. The volume is labelled as the Compose project's `pgdata` volume. Its stored cluster contents and original credentials have not been inspected.
- Before the connection changes below, Compose reused the host `.env` `PG*` values both to initialize the project PostgreSQL service and to configure the backend. A persisted PostgreSQL volume does not recreate its original user/database/password from changed `POSTGRES_*` environment values.

## Root cause

The repository has two distinct database targets that were represented by the same environment variables:

1. The host `.env` currently targets the active Superset PostgreSQL container and database `su_viet`.
2. The application Compose stack targets its own stopped PostgreSQL container and persistent `su-viet-etl_pgdata` volume.

The first target is reachable and contains Sử Việt tables, so the evidence does **not** support a network outage to the configured `.env` database. The unresolved problem is target identity and credential/configuration reuse: the configured database is not the dedicated project volume, and the existing volume's initialized credentials are unknown. Starting Compose with the host target's credentials could leave the project database health check or backend unable to authenticate. No volume was started, mounted for inspection, changed, or deleted.

## Safe code changes

- ETL connection-string fallback now uses psycopg's `make_conninfo`; absent `DB_URL` and incomplete `PG*` settings fail explicitly instead of silently targeting a default `postgres` account/database.
- dbt no longer supplies default host/user/password/database values. When the ETL runner invokes dbt, it requires `PG*` settings and rejects a `DB_URL` that does not describe the same target.
- Compose now requires a separate `COMPOSE_POSTGRES_USER`, `COMPOSE_POSTGRES_PASSWORD`, and `COMPOSE_POSTGRES_DB` for both its database and backend. The template documents these as credentials for that volume, not as substitutes for checking the volume's original initialization settings.

These changes were validated with focused config tests, shell syntax validation, dbt project parsing, and `docker compose config`; no container was started and no database was written.

## Blocked operational steps

Before using the project volume, an operator must identify the intended canonical database, confirm the existing volume's original database/user and authorized password through the normal secret-management process, and arrange a backup/restore rehearsal or isolated clone. Only then can connection, migration, and application checks safely target that volume. Do not infer the volume's contents or credentials from `.env`, Compose YAML, or the stopped container's initialization environment.
