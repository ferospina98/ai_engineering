"""Load FRED macro series into BigQuery.

Run:  uv run python -m marketint_ingest.fred.load_fred
"""
from __future__ import annotations

import os
import time

import pandas as pd
from fredapi import Fred

from marketint_ingest.common.bq import client, load_config, replace_window

PAUSE_BETWEEN_CALLS = 0.6
MAX_RETRIES = 5


def _with_retry(fn, *args):
    delay = 2.0
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return fn(*args)
        except Exception as e:
            msg = str(e).lower()
            is_rate = "too many requests" in msg or "rate limit" in msg or "429" in msg
            if not is_rate or attempt == MAX_RETRIES:
                raise
            print(f"  rate-limited (attempt {attempt}/{MAX_RETRIES}), backing off {delay:.0f}s...")
            time.sleep(delay)
            delay *= 2
    raise RuntimeError("unreachable")


def fetch_series(fred: Fred, series_id: str) -> pd.DataFrame:
    s = _with_retry(fred.get_series, series_id)
    df = s.reset_index()
    df.columns = ["obs_date", "value"]
    df["series_id"] = series_id
    df = df.dropna(subset=["value"])
    df["obs_date"] = pd.to_datetime(df["obs_date"]).dt.date
    return df[["series_id", "obs_date", "value"]]


def fetch_meta(fred: Fred, series_id: str) -> pd.DataFrame:
    info = _with_retry(fred.get_series_info, series_id)
    return pd.DataFrame([{
        "series_id": series_id,
        "title": info.get("title"),
        "units": info.get("units"),
        "frequency": info.get("frequency"),
        "seasonal_adjustment": info.get("seasonal_adjustment"),
        "notes": info.get("notes"),
        "last_updated": info.get("last_updated"),
    }])


def run() -> dict:
    cfg = load_config()
    fred = Fred(api_key=os.environ["FRED_API_KEY"])
    bq = client()

    obs_frames, meta_frames = [], []
    for entry in cfg["fred"]["series"]:
        sid = entry["id"]
        print(f"fetching {sid}...")
        obs_frames.append(fetch_series(fred, sid))
        time.sleep(PAUSE_BETWEEN_CALLS)
        meta_frames.append(fetch_meta(fred, sid))
        time.sleep(PAUSE_BETWEEN_CALLS)

    obs = pd.concat(obs_frames, ignore_index=True)
    meta = pd.concat(meta_frames, ignore_index=True)

    n_obs = replace_window(
        bq, obs, "fred_observations",
        key_cols=["series_id", "obs_date"], partition_col="obs_date",
    )
    n_meta = replace_window(bq, meta, "fred_series_meta", key_cols=["series_id"])
    return {"observations": n_obs, "series": n_meta}


def main() -> None:
    print(run())


def cloud_entry(request):
    return run()


if __name__ == "__main__":
    main()
