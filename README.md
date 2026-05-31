# marketint — AI-Native Market Intelligence Platform

A long-term, evolving AI Engineering sandbox on continuously-updating macro
(FRED) + equity (Yahoo Finance) data. **Phase 0** = ingestion + the dbt
semantic foundation in BigQuery.

```
marketint/
├── ingestion/                      # uv project #1 (loaders)
│   ├── pyproject.toml
│   ├── config/series.yml           # scope: which series + tickers
│   └── marketint_ingest/
│       ├── common/bq.py            # shared BQ load helpers (idempotent)
│       ├── fred/load_fred.py
│       └── equities/load_prices.py # (pkg named `equities` to avoid shadowing yfinance)
└── dbt/marketint/                  # uv project #2 (dbt)
    ├── pyproject.toml
    ├── dbt_project.yml
    ├── profiles.yml
    ├── seeds/                      # ticker_catalog, metric_definitions
    └── models/                     # staging → intermediate → marts
```

Two separate `uv` environments by design: dbt and the loaders have different
(and somewhat conflicting) dependency trees, and in production they run in
different places (dbt in CI, loaders as Cloud Functions).

---

## 0. GCP project setup (one time)

```bash
# Pick a globally-unique project id.
export BQ_PROJECT="marketint-$(whoami)-dev"
export BQ_LOCATION="US"

# Create the project and link billing (billing account id from `gcloud billing accounts list`).
gcloud projects create "$BQ_PROJECT"
gcloud billing projects link "$BQ_PROJECT" --billing-account=XXXXXX-XXXXXX-XXXXXX

# Enable the APIs we use.
gcloud services enable bigquery.googleapis.com --project="$BQ_PROJECT"

# Auth for local dev: user creds (dbt) + application-default creds (loaders).
gcloud auth login
gcloud auth application-default login
gcloud config set project "$BQ_PROJECT"
```

Get a FRED API key (free): https://fred.stlouisfed.org/docs/api/api_key.html

```bash
export FRED_API_KEY="your_key_here"
```

Persist `BQ_PROJECT`, `BQ_LOCATION`, `FRED_API_KEY` in your shell profile or a
`.env` you source — every command below needs them.

The `raw` dataset is created automatically by the loaders; dbt creates its
`*_staging`, `*_intermediate`, `*_marts`, `*_seeds` datasets on first run.

---

## 1. Install uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Restart your terminal (or `source ~/.zshrc`), then verify:

```bash
uv --version
```

---

## 2. Run ingestion (uv project #1)

```bash
cd ingestion
uv sync                 # creates .venv, installs loader deps
uv run python -m marketint_ingest.fred.load_fred
uv run python -m marketint_ingest.equities.load_prices
```

`uv run` executes inside the project venv without needing to activate it.
Each loader prints a row count, e.g. `{'observations': 12000, 'series': 5}`.

---

## 3. Run dbt (uv project #2)

```bash
cd ../dbt/marketint
uv sync                 # creates .venv, installs dbt-core + dbt-bigquery + dev tools
source .venv/bin/activate
export DBT_PROFILES_DIR=$(pwd)

dbt --version
sqlfluff --version

dbt debug               # check BigQuery connection
dbt compile             # compile without running
dbt seed                # load ticker_catalog + metric_definitions
dbt run                 # build staging → intermediate → marts
dbt test                # run schema tests
dbt docs generate && dbt docs serve   # lineage graph
```

---

## What you end up with
- `raw.*` — landed API data
- `*_staging.*` — typed views, 1:1 with sources
- `*_intermediate.int_observations_unified` — macro + equity in one grain
- `*_marts.dim_entity` — entities + descriptions (Phase 1 embedding material)
- `*_marts.fct_observations` — unified time-series fact
- `*_marts.fct_metrics` — mom_pct, yoy_pct, daily_return, rolling_vol_30d, drawdown, zscore_90d

## Roadmap
P0 (this) foundation · P1 embeddings + vector search · P2 text-to-analysis
copilot · P3 LangGraph agents/tools · P4 memory · P5 anomaly detection ·
P6 eval + observability (built alongside from P2).
