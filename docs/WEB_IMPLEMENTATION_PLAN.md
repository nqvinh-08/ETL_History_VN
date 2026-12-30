# Web platform implementation plan

## Audit facts and safety boundary

- The repository currently contains Python ETL, PostgreSQL DDL/migrations, dbt models and tests. There was no backend or frontend project at audit time.
- Executable ETL schema is in `sql/init.sql` and `sql/migrations/001`–`004`; `CSDL.md` is a larger product design, not the live DDL. The core tables are `app.events`, `app.event_versions`, `app.figures`, `app.places`, `app.sources`, `app.periods`, `app.dynasties` and their source/junction tables; ETL metadata is in `raw.*`.
- PostgreSQL container `su-viet-etl-postgres-1` was stopped during the audit. No database query was run; row counts, null rates, current columns, FK integrity and actual materialized dbt objects remain unverified.
- The root `.env` contains credentials and a provider key. Keep it private, do not print it, mount it into the frontend or commit it. Public pages must report empty database results rather than substituting demo content.
- Keep existing PostgreSQL volume and ETL tables. Schema changes are additive migrations only. Public API reads only verified/published records. Administrative event edits create a new event version; figure/place edits are stored as separate overrides and audited.
- No administrative boundary GeoJSON or verified province mapping is present in the inspected data. The first map iteration can render only database places with non-null coordinates; do not draw fabricated boundaries or island markers.

## Data mapping

| Feature | Existing database source | Public visibility / write policy |
| --- | --- | --- |
| Dashboard counts | `app.events` + latest `app.event_versions`; `app.figures`; `app.places`; `app.sources` | Count only published verified conflict-free events and verified figures/places; never hardcode counts |
| Event list/detail/timeline | `app.events`, latest `app.event_versions`, `app.event_version_sources`, `app.event_version_figures`, `app.event_version_places`, `app.event_version_dynasties`, `app.event_timelines` | Read only latest `published` + `verified` + `NOT has_conflict`; source/page metadata retained |
| Figures | `app.figures`, `app.figure_sources`, `app.event_version_figures`, verified event versions | Public list only verified figures; admin edits use an override field, do not overwrite ETL facts |
| Places/map points | `app.places`, `app.place_names`, `app.place_sources`, event version place junctions | Public only verified place with actual coordinates; no polygons unless sourced geographic data is provided |
| Periods/dynasties | `app.periods`, `app.dynasties`, `app.event_version_dynasties` | Read actual catalog; verified-only dynasties |
| Sources | `app.sources`, `raw.pdf_documents`, verified citations and passages | Expose bibliographic fields and page references only; do not return local file paths or full extracted copyrighted pages |
| Search | Verified event/figure/place/source fields above | Parameterized PostgreSQL queries; accent-insensitive search requires an approved extension/index and is not assumed |
| Admin/quality/ETL | `app.*`, `raw.etl_runs`, `raw.etl_file_logs`, `raw.document_pages` | Protected API; monitoring is read-only; no automatic ETL run from page load |
| Authentication/audit | No current operational auth/audit tables | Add an additive migration for admin accounts, refresh-token hashes and audit log; bootstrap first admin only through a password-prompt CLI |

## Delivery phases and acceptance

1. **Backend:** versioned FastAPI routes, direct parameterized PostgreSQL access, public verified-only queries, admin RBAC/JWT, soft archive/versioned writes, data quality and ETL read-only monitoring. Do not run migrations automatically on API startup.
2. **Frontend:** React/TypeScript routing, responsive public and separate admin layouts, API-only data, loading/empty/error states, filters and pagination. No seeded production data.
3. **Map:** render real coordinate points with attribution; disclose missing coordinate/polygon data. Province click interaction and Hoàng Sa/Trường Sa boundaries remain blocked until a licensed, authoritative geographic source is available.
4. **Integration:** add API/frontend containers without replacing or deleting the existing database volume. Validate configuration, health checks, permissions, and isolated database behavior.
5. **Documentation:** update README with actual run commands, migration/bootstrap process, API routes and explicit incomplete features.

### Completion gates

- Backend unit/API tests pass; DB integration tests pass only against an explicitly isolated test database.
- Migration is additive and preserves `raw.*` and existing `app.*`; existing versions remain unchanged after administrative edits.
- Public endpoints never return drafts, conflicted or unverified rows.
- Frontend production build succeeds and consumes API responses; empty/error states do not invent content or counts.
- Docker services are health checked and never run migrations or ETL implicitly.
- Live row counts, migrations and real-data acceptance remain unverified until a safe database instance is available.
