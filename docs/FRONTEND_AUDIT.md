# Frontend audit

**Date:** 2026-12-28

## Structure

React 18 + TypeScript + Vite; public/admin routes; API client; AuthProvider; Leaflet map.

## Public routes

Home, events list/detail, figures list/detail, places list/detail, timeline, periods, dynasties, sources, source detail, map and search.

Source/API contract: public pages consume backend. No historical mock dataset found in source.

## Admin routes

Login, protected shell, dashboard, data quality, events/figures/places, sources, map, ETL, users and audit logs.

## Findings

- Route guard verifies `/auth/me`; privileged users/audit direct routes now have frontend role guards.
- Backend remains authoritative; frontend guards are not security controls.
- Users/audit nav and actions are role-filtered.
- Token storage remains `localStorage`; CSP/XSS risk is documented, cookie migration not partially applied.
- Loading/empty/error/retry states exist across public/admin source.
- Source/detail/citation UI depends on backend 005/live schema and public source-page rights.
- Quiz and direct relations have no complete executable FE/API integration.
- No mock historical dataset was found for public pages.

## Missing/blocked

- Live API/e2e browser against migrated isolated DB.
- Full admin sources/citations/review/publish UX.
- Quiz UI because 501/contract only.
- Direct relation UI beyond existing data-derived relations.
- Responsive/accessibility full matrix and live-role e2e.
