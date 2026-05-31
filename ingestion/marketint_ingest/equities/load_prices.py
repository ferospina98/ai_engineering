"""Load equity OHLCV from Yahoo Finance into BigQuery.

Lands:
  raw.yf_prices (ticker, price_date, open, high, low, close, adj_close,
                 volume, _loaded_at)

Incremental: fetches from the last stored date forward per ticker; full
history on first load. Idempotent on (ticker, price_date).

Run:  uv run python -m marketint_ingest.equities.load_prices
"""
from __future__ import annotations

import yfinance as yf
import pandas as pd

from marketint_ingest.common.bq import client, load_config, replace_window, RAW_DATASET


def _last_dates(bq) -> dict:
    table = f"{bq.project}.{RAW_DATASET}.yf_prices"
    try:
        bq.get_table(table)
    except Exception:
        return {}
    rows = bq.query(
        f"SELECT ticker, MAX(price_date) AS d FROM `{table}` GROUP BY ticker"
    ).result()
    return {r["ticker"]: r["d"] for r in rows}


def fetch_prices(ticker: str, period: str, start=None) -> pd.DataFrame:
    tk = yf.Ticker(ticker)
    hist = tk.history(period=period, start=start, auto_adjust=False)
    if hist.empty:
        return pd.DataFrame()
    df = hist.reset_index().rename(columns={
        "Date": "price_date", "Open": "open", "High": "high", "Low": "low",
        "Close": "close", "Adj Close": "adj_close", "Volume": "volume",
    })
    df["ticker"] = ticker
    df["price_date"] = pd.to_datetime(df["price_date"]).dt.date
    return df[["ticker", "price_date", "open", "high", "low",
               "close", "adj_close", "volume"]]


def run() -> dict:
    cfg = load_config()
    period = cfg["yfinance"].get("price_history_period", "5y")
    bq = client()
    last = _last_dates(bq)

    frames = []
    for ticker in cfg["yfinance"]["tickers"]:
        df = fetch_prices(ticker, period=period, start=last.get(ticker))
        if not df.empty:
            frames.append(df)

    if not frames:
        return {"prices": 0}

    prices = pd.concat(frames, ignore_index=True)
    n = replace_window(
        bq, prices, "yf_prices",
        key_cols=["ticker", "price_date"], partition_col="price_date",
    )
    return {"prices": n}


def main() -> None:
    print(run())


def cloud_entry(request):
    return run()


if __name__ == "__main__":
    main()
