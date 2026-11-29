"""
build_db.py
-----------
Loads all four CSV files into a single SQLite database (gold.db).
Safe to re-run: existing tables are replaced, not duplicated.

Run:  python build_db.py
      (run after all fetch_*.py and build_policy.py have finished)

Output: gold.db
"""

import os
import sqlite3
import pandas as pd

DB = "gold.db"


def load_csv(path, parse_dates=None):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing: {path}  — run the matching fetch script first.")
    return pd.read_csv(path, parse_dates=parse_dates)


def run():
    conn = sqlite3.connect(DB)

    # ── gold_prices (Nepal daily rate from FENEGOSIDA) ────────────────────────
    gp = load_csv("data/negosida_raw.csv")
    gp = gp[["date", "price_per_tola"]].dropna()
    gp.to_sql("gold_prices", conn, if_exists="replace", index=False)
    print(f"gold_prices: {len(gp)} rows")

    # ── fx_rates (NRB USD/NPR) ────────────────────────────────────────────────
    fx = load_csv("data/nrb_fx.csv")
    fx = fx[["date", "usd_buy", "usd_sell"]].dropna()
    fx.to_sql("fx_rates", conn, if_exists="replace", index=False)
    print(f"fx_rates:    {len(fx)} rows")

    # ── world_gold (USD per troy ounce) ───────────────────────────────────────
    wg = load_csv("data/world_gold.csv")
    wg = wg[["date", "usd_per_oz"]].dropna()
    wg.to_sql("world_gold", conn, if_exists="replace", index=False)
    print(f"world_gold:  {len(wg)} rows")

    # ── policy_changes (hand-built) ───────────────────────────────────────────
    pc = load_csv("data/policy_changes.csv")
    pc.to_sql("policy_changes", conn, if_exists="replace", index=False)
    print(f"policy_changes: {len(pc)} rows")

    conn.commit()
    conn.close()
    print(f"\nAll tables written → {DB}")


if __name__ == "__main__":
    run()
