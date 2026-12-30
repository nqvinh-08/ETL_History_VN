# PHASE 3 - Backend API completion

**Date:** 2026-12-28

## Scope

Source/API inventory and safe backend contract/regression work. No database mutation or migration.

## Completed/source

- Public events now expose `event_type` filter and fixed `status=published` parameter.
- Event↔Event public read contract and contract-only 501 Quiz routes added.
- Quiz and broader direct relations documented as missing executable schema, not mocked.
- Existing public event list/detail/figures/places/sources/map/search/timeline routes inventoried.
- Existing admin auth/dashboard/events/figures/places/sources/ETL/users/audit routes inventoried.
- Event relations admin route exists.
- Public published/verified/conflict-free and archive checks remain in SQL source.

## Remaining/not implemented

- Quiz API absent executable schema/routes; 501 contract only.
- Direct Figure↔Place relation API absent.
- Figure↔Figure/Event↔Event relation scope incomplete.
- Public PDF passages/full source-page contract incomplete and rights need approval.
- Response models should be added for some figure/place/source/dynasty/map endpoints.

## Security

- Admin routes source-protected with RBAC.
- Public routes exclude archived/draft where filters are applied.
- No integration proof of live public visibility or RBAC.

## Performance

- Source public search uses ILIKE and prior audit found no GIN/trigram/full-text index in live target.
- Large result/pagination and N+1 need isolated DB EXPLAIN and integration.
- No schema/index change is proposed or executed in this phase.

## Phase status

Source-level acceptance: **PARTIAL/PASS for inventory and safe event contract**.

Integration: **BLOCKED**.

Overall PHASE 3: **BLOCKED** pending approved isolated PostgreSQL and missing quiz/relation/schema product decisions.
