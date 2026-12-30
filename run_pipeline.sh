#!/usr/bin/env bash
# Dùng:
#   ./run_pipeline.sh                  (quét toàn bộ thư mục data/pdf/)
#   ./run_pipeline.sh --force          (ép chạy lại toàn bộ PDF)
#   ./run_pipeline.sh --retry-failed   (chạy lại các file bị lỗi)
#   ./run_pipeline.sh data/pdf/a.pdf   (chỉ chạy 1 file)
set -euo pipefail
cd "$(dirname "$0")"

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

WITH_DBT=0
ARGS=()
for arg in "$@"; do
  if [[ "$arg" == "--with-dbt" ]]; then
    WITH_DBT=1
  else
    ARGS+=("$arg")
  fi
done

if [[ "$WITH_DBT" -eq 1 ]]; then
  : "${PGHOST:?Set PGHOST when running with --with-dbt}"
  : "${PGPORT:?Set PGPORT when running with --with-dbt}"
  : "${PGUSER:?Set PGUSER when running with --with-dbt}"
  : "${PGPASSWORD:?Set PGPASSWORD when running with --with-dbt}"
  : "${PGDATABASE:?Set PGDATABASE when running with --with-dbt}"
  if [[ -n "${DB_URL:-}" ]]; then
    python3 - <<'PY'
import os
import sys

from etl.config import validate_db_url_pg_settings

try:
    validate_db_url_pg_settings(os.environ["DB_URL"])
except ValueError as exc:
    print(str(exc), file=sys.stderr)
    raise SystemExit(2)
PY
  fi
fi

if [[ ${#ARGS[@]} -ge 1 && -e "${ARGS[0]}" ]]; then
  TARGET="$(realpath "${ARGS[0]}")"
  if [[ -d "$TARGET" ]]; then
    python3 -m etl.cli --pdf-dir "$TARGET" "${ARGS[@]:1}"
  else
    python3 -m etl.cli --file "$TARGET" "${ARGS[@]:1}"
  fi
else
  python3 -m etl.cli --pdf-dir "data/pdf" "${ARGS[@]}"
fi

if [[ "$WITH_DBT" -eq 1 ]] && command -v dbt >/dev/null 2>&1 && [[ "$DB_URL" != sqlite* ]]; then
  (cd dbt && dbt build --profiles-dir .)
fi
