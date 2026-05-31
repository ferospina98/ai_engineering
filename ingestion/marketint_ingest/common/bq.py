"""Shared BigQuery helpers for all loaders.

Design goals:
- Idempotent: re-running a load for the same keys does not duplicate rows
  (delete-by-key + insert).
- Cloud-Function-ready: credentials come from the ambient environment
  (ADC locally via `gcloud auth application-default login`, service account in CF).
- Self-describing: every row carries _loaded_at for freshness/lineage.
"""
from __future__ import annotations

import os
import pathlib
from datetime import datetime, timezone

import pandas as pd
import yaml
from google.cloud import bigquery

PROJECT = os.environ.get("BQ_PROJECT")
RAW_DATASET = os.environ.get("BQ_RAW_DATASET", "raw")
LOCATION = os.environ.get("BQ_LOCATION", "US")

# config/series.yml lives two levels up from this file:
# ingestion/marketint_ingest/common/bq.py -> ingestion/config/series.yml
CONFIG_PATH = pathlib.Path(__file__).resolve().parents[2] / "config" / "series.yml"


def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def client() -> bigquery.Client:
    return bigquery.Client(project=PROJECT)


def ensure_dataset(bq: bigquery.Client, dataset: str = RAW_DATASET) -> None:
    ds_id = f"{bq.project}.{dataset}"
    try:
        bq.get_dataset(ds_id)
    except Exception:
        ds = bigquery.Dataset(ds_id)
        ds.location = LOCATION
        bq.create_dataset(ds, exists_ok=True)


def _stamp(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["_loaded_at"] = datetime.now(timezone.utc)
    return df


def replace_window(
    bq: bigquery.Client,
    df: pd.DataFrame,
    table: str,
    key_cols: list[str],
    partition_col: str | None = None,
) -> int:
    """Idempotent load: stage -> delete matching keys -> insert.

    Re-running with the same data yields the same final state (no dupes),
    which is what makes scheduled ingestion safe.
    """
    if df.empty:
        return 0

    ensure_dataset(bq)
    target = f"{bq.project}.{RAW_DATASET}.{table}"
    df = _stamp(df)

    # Load the full (correctly-typed) frame into a staging table first.
    tmp = f"{target}__staging"
    bq.load_table_from_dataframe(
        df, tmp,
        job_config=bigquery.LoadJobConfig(
            write_disposition="WRITE_TRUNCATE", autodetect=True
        ),
    ).result()

    # First run: create the target with the SAME schema as staging (correct
    # types), declaring partitioning in DDL. Using CREATE TABLE ... WHERE 1=0
    # avoids inferring types from an empty DataFrame (which mis-typed DATE as
    # INT64). We partition by MONTH, not day: daily series since 1962 would
    # exceed BigQuery's 4000-partition cap, and month-grain matches how
    # time-series gets scanned anyway.
    partition_clause = (
        f"PARTITION BY DATE_TRUNC({partition_col}, MONTH)" if partition_col else ""
    )
    create_sql = f"""
    CREATE TABLE IF NOT EXISTS `{target}`
    {partition_clause}
    AS SELECT * FROM `{tmp}` WHERE 1 = 0;
    """
    bq.query(create_sql).result()

    # Idempotent upsert: delete matching keys, insert staged rows, drop staging.
    key_pred = " AND ".join([f"t.{k} = s.{k}" for k in key_cols])
    upsert_sql = f"""
    DELETE FROM `{target}` t
    WHERE EXISTS (SELECT 1 FROM `{tmp}` s WHERE {key_pred});
    INSERT INTO `{target}` SELECT * FROM `{tmp}`;
    DROP TABLE `{tmp}`;
    """
    bq.query(upsert_sql).result()
    return len(df)