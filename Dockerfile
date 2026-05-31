# Single container that runs the whole marketint pipeline as a Cloud Run Job.
FROM python:3.12-slim

# uv: fast installer/runner, same tool you use locally.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# System deps: git is needed by dbt; ca-certificates for HTTPS.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy pyproject + lockfiles first so Docker caches the dependency layer.
COPY ingestion/pyproject.toml ingestion/uv.lock ./ingestion/
COPY dbt/marketint/pyproject.toml dbt/marketint/uv.lock ./dbt/marketint/

# Install each project's locked dependencies into its own .venv.
RUN cd /app/ingestion && uv sync --frozen --no-dev
RUN cd /app/dbt/marketint && uv sync --frozen --no-dev

# Copy source (changes here don't bust the dep cache above).
COPY ingestion/ ./ingestion/
COPY dbt/marketint/ ./dbt/marketint/
COPY run_pipeline.sh ./run_pipeline.sh
RUN chmod +x ./run_pipeline.sh

ENTRYPOINT ["/app/run_pipeline.sh"]
