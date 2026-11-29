"""
src/build_db.py
---------------
Loads the four CSV files into a single SQLite database (data/db/gold.db).
Safe to re-run: tables are dropped and recreated so no duplicates appear.

Run:    python src/build_db.py
Output: data/db/gold.db
"""

import csv
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "db", "gold.db")


def read_csv_rows(filename):
    """Read a CSV from data/ and return a list of dict rows."""
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Missing {path} — run the matching fetcher or src/build_policy.py first."
        )
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def run():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 1. FENEGOSIDA daily fine-gold rate (NPR per tola)
    cur.execute("DROP TABLE IF EXISTS gold_prices")
    cur.execute("CREATE TABLE gold_prices (date TEXT PRIMARY KEY, price_per_tola REAL)")
    gp_rows = [(r["date"], float(r["price_per_tola"])) for r in read_csv_rows("fenegosida_raw.csv") if r["date"]]
    cur.executemany("INSERT OR REPLACE INTO gold_prices VALUES (?, ?)", gp_rows)
    print(f"gold_prices:    {len(gp_rows)} rows")

    # 2. NRB USD/NPR exchange rates
    cur.execute("DROP TABLE IF EXISTS fx_rates")
    cur.execute("CREATE TABLE fx_rates (date TEXT PRIMARY KEY, usd_buy REAL, usd_sell REAL)")
    fx_rows = [(r["date"], float(r["usd_buy"]), float(r["usd_sell"])) for r in read_csv_rows("nrb_exchange_rate.csv") if r["date"]]
    cur.executemany("INSERT OR REPLACE INTO fx_rates VALUES (?, ?, ?)", fx_rows)
    print(f"fx_rates:       {len(fx_rows)} rows")

    # 3. World gold price (USD per troy ounce)
    cur.execute("DROP TABLE IF EXISTS world_gold")
    cur.execute("CREATE TABLE world_gold (date TEXT PRIMARY KEY, usd_per_oz REAL)")
    wg_rows = [(r["date"], float(r["usd_per_oz"])) for r in read_csv_rows("world_gold.csv") if r["date"]]
    cur.executemany("INSERT OR REPLACE INTO world_gold VALUES (?, ?)", wg_rows)
    print(f"world_gold:     {len(wg_rows)} rows")

    # 4. Hand-built policy timeline
    cur.execute("DROP TABLE IF EXISTS policy_changes")
    cur.execute(
        "CREATE TABLE policy_changes "
        "(effective_date TEXT, item TEXT, kind TEXT, value REAL, source_url TEXT, note TEXT)"
    )
    pc_rows = [
        (r["effective_date"], r["item"], r["kind"], float(r["value"]), r["source_url"], r["note"])
        for r in read_csv_rows("policy_changes.csv")
    ]
    cur.executemany("INSERT INTO policy_changes VALUES (?, ?, ?, ?, ?, ?)", pc_rows)
    print(f"policy_changes: {len(pc_rows)} rows")

    conn.commit()
    conn.close()
    print(f"\nAll tables written -> {DB_PATH}")


if __name__ == "__main__":
    run()
