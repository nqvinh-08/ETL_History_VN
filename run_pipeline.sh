
#!/usr/bin/env bash
# Dùng:
#   ./run_pipeline.sh                  (quét toàn bộ data/pdf/)
#   ./run_pipeline.sh data/pdf/a.pdf   (chỉ chạy 1 file)

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

# Sử dụng môi trường Python riêng của dự án
PYTHON="$PROJECT_DIR/.venv/bin/python"
DBT="$PROJECT_DIR/.venv/bin/dbt"

if [[ ! -x "$PYTHON" ]]; then
    echo "[ERROR] Không tìm thấy Python: $PYTHON"
    exit 1
fi

if [[ ! -x "$DBT" ]]; then
    echo "[ERROR] Không tìm thấy dbt: $DBT"
    exit 1
fi

# Load environment
if [[ -f "$PROJECT_DIR/.env" ]]; then
    set -a
    # shellcheck disable=SC1091
    source "$PROJECT_DIR/.env"
    set +a
fi

export PGHOST="${PGHOST:-localhost}"
export PGPORT="${PGPORT:-5432}"
export PGUSER="${PGUSER:-postgres}"
export PGPASSWORD="${PGPASSWORD:-postgres}"
export PGDATABASE="${PGDATABASE:-su_viet}"

export DB_URL="${DB_URL:-host=$PGHOST port=$PGPORT user=$PGUSER password=$PGPASSWORD dbname=$PGDATABASE}"

echo "[INFO] Python: $("$PYTHON" --version)"
echo "[INFO] Database: $PGDATABASE"

# Step 1: ETL
if [[ $# -ge 1 ]]; then
    TARGET="$(realpath "$1")"

    if [[ -d "$TARGET" ]]; then
        "$PYTHON" -m etl.cli --pdf-dir "$TARGET"
    else
        "$PYTHON" -m etl.cli --file "$TARGET"
    fi
else
    "$PYTHON" -m etl.cli --pdf-dir "data/pdf"
fi

# Step 2: dbt + Publish
if [[ "$DB_URL" != sqlite* ]]; then
    echo "[INFO] Running dbt build..."

    (
        cd "$PROJECT_DIR/dbt"
        "$DBT" build --profiles-dir .
    )

    echo "[INFO] Publishing data..."
    "$PYTHON" "$PROJECT_DIR/ingestion/publish.py"
fi

echo "[SUCCESS] Pipeline completed!"
