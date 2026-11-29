"""
fetch_world_gold.py
-------------------
Downloads daily gold prices (USD per troy ounce) using yfinance.
Ticker: GC=F  (COMEX continuous Gold Futures — a free proxy for LBMA PM Fix)

No API key or account needed.

Run:  python fetch_world_gold.py
Output: data/world_gold.csv   (date, usd_per_oz)
"""

import os
import yfinance as yf
import pandas as pd

OUT_CSV = os.path.join("data", "world_gold.csv")
START   = "2013-01-01"

os.makedirs("data", exist_ok=True)


def run():
    print("Downloading gold prices via yfinance (GC=F)…")
    raw = yf.download("GC=F", start=START, auto_adjust=True, progress=False)

    # keep only the closing price; rename to something clear
    df = raw[["Close"]].copy()
    df.columns = ["usd_per_oz"]
    df.index.name = "date"
    df = df.reset_index()
    df["date"] = pd.to_datetime(df["date"]).dt.date

    # forward-fill weekends / US holidays so every calendar day has a price
    # this matters when joining to FENEGOSIDA which publishes on Nepali working days
    full_index = pd.date_range(START, df["date"].max(), freq="D")
    df = (
        df.set_index("date")
          .reindex(full_index)
          .ffill()
          .reset_index()
          .rename(columns={"index": "date"})
    )
    df["date"] = pd.to_datetime(df["date"]).dt.date

    df.to_csv(OUT_CSV, index=False)
    print(f"Saved {len(df)} rows → {OUT_CSV}")
    print("Note: GC=F futures price is used as a free proxy for the LBMA PM Fix.")


if __name__ == "__main__":
    run()
