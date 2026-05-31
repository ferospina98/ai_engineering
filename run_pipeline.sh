#!/usr/bin/env bash
# Cloud Run Job entrypoint: run the full pipeline in order.
set -euo pipefail

echo "=== marketint pipeline starting $(date -u) ==="

cd /app/ingestion
echo "--- [1/3] FRED loader ---"
uv run python -m marketint_ingest.fred.load_fred

echo "--- [2/3] equities loader ---"
uv run python -m marketint_ingest.equities.load_prices

cd /app/dbt/marketint
export DBT_PROFILES_DIR=/app/dbt/marketint
echo "--- [3/3] dbt build ---"
uv run dbt seed
uv run dbt run
uv run dbt test

echo "=== marketint pipeline finished OK $(date -u) ==="