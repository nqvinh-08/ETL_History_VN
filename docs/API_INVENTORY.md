# Backend API inventory

**Date:** 2026-12-28

## Public API

Prefix: `/api/v1`

| Group | Routes | State |
| --- | --- | --- |
| Health | `/health/live`, `/health/ready` | implemented |
| Public catalog | dashboard, periods, dynasties, sources | implemented/source |
| Events | list/detail/search/timeline; code-based detail | implemented; public only published/verified/conflict-free |
| Figures | list/detail with related events/places/sources | implemented/source |
| Places | list/detail/names/relations/sources | implemented/source |
| Sources | list/detail and citation-page references/documents | partial; no public full PDF/page passage contract |
| Map | markers/regions/region events | implemented/source; geometry boundary flag false |
| Search | global union search | implemented/source |
| Relations | Event↔Event read contract | implemented/source for existing table; broader relations partial |
| Quiz | contract-only 501 | schema missing; no mock/scoring |

Events public list now includes `event_type` and fixed `status=published` OpenAPI parameter. Status remains public-only published, not a draft/hidden filter.

## Admin API

Prefix `/api/v1/admin`

| Group | Routes | State |
| --- | --- | --- |
| Auth | login, refresh, logout, me | source implemented |
| Dashboard/quality/map | dashboard/data-quality/map | source implemented; auth/RBAC |
| Events | list/detail/create/update/relations/archive/restore/publish | source implemented |
| Figures | list/create/update/sources/verify/override/archive | source implemented |
| Places | list/create/update/sources/verify/override/archive | source implemented |
| Sources | list/page reader | partial |
| ETL | runs/logs | source implemented |
| Users | list/create/update | super_admin |
| Audit | logs | admin/super_admin |

## Relations

- Event↔Figure and Event↔Place: implemented through junction tables and admin relations update.
- Event↔Event: table `app.event_relations` exists; public read contract is now source-implemented and admin completion remains partial.
- Figure↔Place: only indirect via co-occurrence in event versions/public detail; no direct contract/table identified.
- Figure↔Figure: no required current source-table/API identified.

## Quiz

**MISSING executable schema/API.** CSDL.md describes target quiz schema, but executable SQL/API has no quiz tables/routes. Contract-only 501 routes and Pydantic contracts exist; do not implement mock quiz API or score in frontend.

## Gaps

- Public detail route contract uses event `code`, not numeric `id`.
- Source passages/page APIs are partial in source and public rights/scope need approval.
- Response models for figures/places/sources/dynasties/map are less consistent than event APIs.
- Quiz and direct relation contracts require schema/product approval.
- Integration evidence remains BLOCKED.
