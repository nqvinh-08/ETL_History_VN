# Environment dependency audit

## Backend

Backend requirements parse and tests run in `.venv312`.

## Frontend

Node dependencies installed; test/build/lint pass.

## dbt

dbt parse passes with placeholder env; build/execute requires approved DB.

## Docker

Compose static config passes with placeholder required variables; not started.

## OCR/Cairo/PDF

- Poppler, Tesseract, vie/eng available.
- Cairo missing from project `.venv312`; system binding is CPython 3.14 vs project 3.12.
- Cairo-dependent fixture suites are BLOCKED.
- No system/user environment was changed.

## Missing

Approved isolated PostgreSQL environment, migration/secret provisioning and production/staging infrastructure.
