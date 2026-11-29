"""
fetchers/world_gold.py
----------------------
Downloads daily gold prices (USD per troy ounce) using yfinance.
Ticker: GC=F (COMEX continuous Gold Futures — free proxy for LBMA PM Fix).

No API key or account needed.

Run:    python fetchers/world_gold.py
Output: data/world_gold.csv   (date, usd_per_oz)
"""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_CSV = os.path.join(ROOT, "data", "world_gold.csv")
START = "2013-01-01"
NPT = ZoneInfo("Asia/Kathmandu")


def run():
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    print("Downloading gold prices via yfinance (GC=F)...")
    raw = yf.download("GC=F", start=START, auto_adjust=True, progress=False)
    if raw.empty:
        raise RuntimeError("yfinance returned no data for GC=F.")

    # Handle both single-column Series and MultiIndex DataFrame returned by newer yfinance
    close = raw["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]

    df = close.rename("usd_per_oz").reset_index()
    df.columns = ["date", "usd_per_oz"]
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()

    # Forward-fill weekends, US holidays, and Nepal's Sunday trading days up to today (NPT)
    today_npt = pd.Timestamp(datetime.now(NPT).date())
    end_date = max(df["date"].max(), today_npt)
    full_index = pd.date_range(START, end_date, freq="D")
    df = (
        df.set_index("date")
        .reindex(full_index)
        .ffill()
        .dropna()
        .reset_index()
        .rename(columns={"index": "date"})
    )
    df["date"] = df["date"].dt.strftime("%Y-%m-%d")

    df.to_csv(OUT_CSV, index=False)
    print(f"Saved {len(df)} rows -> {OUT_CSV}")
    print("Note: GC=F futures price is used as a free proxy for the LBMA PM Fix.")


if __name__ == "__main__":
    run()
