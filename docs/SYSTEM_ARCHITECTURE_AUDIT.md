# System architecture audit

## Real implemented source

```mermaid
flowchart LR
  PDF[PDF sources] --> ETL[Python ETL]
  ETL --> RAW[PostgreSQL raw]
  ETL --> APP[PostgreSQL app]
  DBT[dbt models/seeds] --> APP
  APP --> API[FastAPI public/admin]
  API --> WEB[React/Vite public/admin]
  AUTH[JWT/RBAC] --> API
```

## Module status

- PDF/ETL source exists; live ingest/export and DB integration not approved.
- FastAPI public/admin source exists; migration 005/live DB blocked.
- PostgreSQL schemas/migrations 001–004 known; 005 not applied.
- dbt parse possible; build/execute not live-approved.
- Frontend public/admin source exists; live E2E blocked.
- Quiz executable schema/API absent; contract-only 501 and pure source guards.
- Direct relations and unified review are partial/design.
