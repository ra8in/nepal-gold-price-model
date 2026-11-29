"""
analyse.py
----------
Computes the fair price and premium for every day in the database.

Formula
-------
Unit conversion constant:
    TOLA_PER_OZ = 11.6638 / 31.1035   (1 tola = 11.6638 g, 1 troy oz = 31.1035 g)

World price per tola in NPR:
    W = usd_per_oz × usd_sell × TOLA_PER_OZ

Flat-duty era (duty is NPR per 10 g, until 2023-05-31):
    fair = ( W × (1 + FREIGHT) + 1.16638 × duty_per_10g ) × (1 + MARGIN)

Percentage-duty era (duty is a fraction of landed value, from 2023-06-01):
    fair = W × (1 + FREIGHT) × (1 + duty_rate) × (1 + MARGIN)

Premium:
    premium = (actual - fair) / fair

Assumptions (stated in README so they are transparent):
    FREIGHT = 0.008   (0.8% for freight, insurance, local handling)
    MARGIN  = 0.010   (1.0% = 0.5% bank + 0.5% dealer, per NRB 2011 rules)

Run:  python analyse.py
Output: data/analysis.csv   (all daily rows with fair price and premium)
        data/decomposition.csv  (year-level decomposition of price rise)
"""

import sqlite3
import pandas as pd

DB      = "gold.db"
FREIGHT = 0.008   # freight + insurance assumption
MARGIN  = 0.010   # bank + dealer margin assumption
TOLA_PER_OZ = 11.6638 / 31.1035


# ── helpers ───────────────────────────────────────────────────────────────────

def load_tables():
    conn = sqlite3.connect(DB)
    gp = pd.read_sql("SELECT date, price_per_tola FROM gold_prices",   conn, parse_dates=["date"])
    fx = pd.read_sql("SELECT date, usd_sell          FROM fx_rates",    conn, parse_dates=["date"])
    wg = pd.read_sql("SELECT date, usd_per_oz        FROM world_gold",  conn, parse_dates=["date"])
    pc = pd.read_sql("SELECT * FROM policy_changes WHERE item='customs_duty'", conn, parse_dates=["effective_date"])
    conn.close()
    return gp, fx, wg, pc


def duty_on_date(date, duty_df):
    """Return the duty row in force on a given date (most recent change ≤ date)."""
    past = duty_df[duty_df["effective_date"] <= date]
    if past.empty:
        return None
    return past.iloc[-1]


def fair_price(world_tola_npr, duty_row):
    """Compute the fair price per tola given the world price (in NPR) and duty row."""
    if duty_row is None:
        return None

    landed = world_tola_npr * (1 + FREIGHT)

    if duty_row["kind"] == "flat_per_10g":
        # flat duty: add NPR amount per 10 g, scaled to per tola
        duty_npr = 1.16638 * duty_row["value"]
        return (landed + duty_npr) * (1 + MARGIN)
    else:
        # percentage duty: multiply landed value
        return landed * (1 + duty_row["value"]) * (1 + MARGIN)


# ── main ──────────────────────────────────────────────────────────────────────

def run():
    gp, fx, wg, pc = load_tables()

    # merge all three time series on date
    df = gp.merge(fx, on="date", how="inner") \
           .merge(wg, on="date", how="inner")

    df = df.sort_values("date").reset_index(drop=True)

    # sort duty changes so we can do a backward lookup
    pc = pc.sort_values("effective_date").reset_index(drop=True)

    results = []
    for _, row in df.iterrows():
        d = row["date"]
        w_tola_npr = row["usd_per_oz"] * row["usd_sell"] * TOLA_PER_OZ
        duty_row   = duty_on_date(d, pc)
        fp         = fair_price(w_tola_npr, duty_row)

        premium = None
        if fp and fp > 0:
            premium = (row["price_per_tola"] - fp) / fp

        results.append({
            "date":            d,
            "actual_npr":      row["price_per_tola"],
            "world_usd_oz":    row["usd_per_oz"],
            "usd_sell":        row["usd_sell"],
            "world_tola_npr":  w_tola_npr,
            "fair_npr":        fp,
            "premium":         premium,
            "duty_kind":       duty_row["kind"]  if duty_row is not None else None,
            "duty_value":      duty_row["value"] if duty_row is not None else None,
        })

    out = pd.DataFrame(results)
    out.to_csv("data/analysis.csv", index=False)
    print(f"Saved {len(out)} rows → data/analysis.csv")

    # ── decomposition: year-level attribution ─────────────────────────────────
    # How much of the price rise each year came from (a) world gold and (b) weaker rupee?
    # Method: hold one factor at its base-year level and see how much price changes.
    base = out[out["date"].dt.year == 2013].agg(
        {"world_usd_oz": "mean", "usd_sell": "mean"}
    )

    yearly = out.groupby(out["date"].dt.year).agg(
        avg_actual =("actual_npr",    "mean"),
        avg_world  =("world_usd_oz",  "mean"),
        avg_fx     =("usd_sell",      "mean"),
        avg_premium=("premium",       "mean"),
    ).reset_index().rename(columns={"date": "year"})

    # counterfactual: price if only world gold changed (FX frozen at 2013 avg)
    yearly["cf_world_only"] = yearly["avg_world"] * base["usd_sell"] * TOLA_PER_OZ
    # counterfactual: price if only FX changed (world gold frozen at 2013 avg)
    yearly["cf_fx_only"]    = base["world_usd_oz"] * yearly["avg_fx"]  * TOLA_PER_OZ

    yearly.to_csv("data/decomposition.csv", index=False)
    print(f"Saved {len(yearly)} rows → data/decomposition.csv")


if __name__ == "__main__":
    run()
