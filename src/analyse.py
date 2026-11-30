"""
src/analyse.py
--------------
Computes the fair price and premium for every trading day in gold.db,
plus a year-level decomposition (world gold vs weaker rupee).

Formula
-------
    TOLA_PER_OZ = 11.6638 / 31.1035
    W = usd_per_oz * usd_sell * TOLA_PER_OZ
    (usd_per_oz = previous day's close, because FENEGOSIDA sets its rate
     in the Nepal morning, before New York trades that day)

    Flat-duty era (until May 2023):
        fair = ( W * (1 + FREIGHT) + 1.16638 * duty_per_10g ) * (1 + MARGIN)

    Percentage-duty era (from June 2023):
        fair = W * (1 + FREIGHT) * (1 + duty_rate) * (1 + MARGIN)

    premium = (actual - fair) / fair

Fixed assumptions (kept constant so premium shifts come from the data):
    FREIGHT = 0.008  (0.8% freight, insurance, local handling)
    MARGIN  = 0.010  (1.0% = 0.5% bank + 0.5% dealer, per NRB 2011 rules)

Run:    python src/analyse.py
Output: data/db/gold.db tables (analysis, decomposition)
        data/analysis.csv, data/decomposition.csv
"""

import os
import sqlite3

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "db", "gold.db")

FREIGHT = 0.008
MARGIN = 0.010
TOLA_PER_OZ = 11.6638 / 31.1035


def load_tables(conn):
    gp = pd.read_sql("SELECT date, price_per_tola FROM gold_prices", conn, parse_dates=["date"])
    fx = pd.read_sql("SELECT date, usd_sell FROM fx_rates", conn, parse_dates=["date"])
    wg = pd.read_sql("SELECT date, usd_per_oz FROM world_gold", conn, parse_dates=["date"])
    pc = pd.read_sql(
        "SELECT * FROM policy_changes WHERE item='customs_duty'",
        conn,
        parse_dates=["effective_date"],
    )
    return gp, fx, wg, pc


def duty_on_date(day, duty_df):
    """Return the latest customs_duty row effective on or before `day`."""
    past = duty_df[duty_df["effective_date"] <= day]
    return None if past.empty else past.iloc[-1]


def cost_breakdown(world_tola_npr, duty_row):
    """Return (freight_npr, duty_npr, margin_npr, fair_npr) for one day."""
    if duty_row is None:
        return None, None, None, None
    freight_npr = world_tola_npr * FREIGHT
    landed = world_tola_npr + freight_npr
    if duty_row["kind"] == "flat_per_10g":
        duty_npr = 1.16638 * duty_row["value"]
    else:
        duty_npr = landed * duty_row["value"]
    after_duty = landed + duty_npr
    margin_npr = after_duty * MARGIN
    fair_npr = after_duty + margin_npr
    return freight_npr, duty_npr, margin_npr, fair_npr


def run():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    gp, fx, wg, pc = load_tables(conn)

    # FENEGOSIDA sets the rate on a Nepal morning, before New York trades that day,
    # so each Nepal date is matched with the PREVIOUS day's world close.
    wg["date"] = wg["date"] + pd.Timedelta(days=1)

    # Inner join keeps only days where all three time series exist
    df = gp.merge(fx, on="date", how="inner").merge(wg, on="date", how="inner")
    df = df.sort_values("date").reset_index(drop=True)
    pc = pc.sort_values("effective_date").reset_index(drop=True)

    rows = []
    for _, row in df.iterrows():
        day = row["date"]
        actual = row["price_per_tola"]
        w_tola = row["usd_per_oz"] * row["usd_sell"] * TOLA_PER_OZ
        duty = duty_on_date(day, pc)
        freight, duty_npr, margin, fp = cost_breakdown(w_tola, duty)

        extra_vs_world = actual - w_tola
        gap_vs_fair = (actual - fp) if fp is not None else None
        prem = (gap_vs_fair / fp) if fp and fp > 0 else None

        rows.append({
            "date": day.strftime("%Y-%m-%d"),
            "actual_npr": actual,
            "world_usd_oz": row["usd_per_oz"],
            "usd_sell": row["usd_sell"],
            "world_tola_npr": round(w_tola, 2),
            "freight_npr": round(freight, 2) if freight is not None else None,
            "duty_npr": round(duty_npr, 2) if duty_npr is not None else None,
            "margin_npr": round(margin, 2) if margin is not None else None,
            "fair_npr": round(fp, 2) if fp is not None else None,
            "extra_vs_world_npr": round(extra_vs_world, 2),
            "gap_vs_fair_npr": round(gap_vs_fair, 2) if gap_vs_fair is not None else None,
            "premium": round(prem, 6) if prem is not None else None,
            "duty_kind": duty["kind"] if duty is not None else None,
            "duty_value": duty["value"] if duty is not None else None,
        })

    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(DATA_DIR, "analysis.csv"), index=False)
    out.to_sql("analysis", conn, if_exists="replace", index=False)

    # Year-level counterfactual decomposition: hold one factor fixed at base year (2013)
    dates_dt = pd.to_datetime(out["date"])
    out["year"] = dates_dt.dt.year
    base_year = int(out["year"].min())
    base = out[out["year"] == base_year].agg({"world_usd_oz": "mean", "usd_sell": "mean"})

    yearly = out.groupby("year", as_index=False).agg(
        avg_actual=("actual_npr", "mean"),
        avg_world=("world_usd_oz", "mean"),
        avg_fx=("usd_sell", "mean"),
        avg_premium=("premium", "mean"),
    )
    yearly["cf_world_only"] = yearly["avg_world"] * base["usd_sell"] * TOLA_PER_OZ
    yearly["cf_fx_only"] = base["world_usd_oz"] * yearly["avg_fx"] * TOLA_PER_OZ

    yearly.to_csv(os.path.join(DATA_DIR, "decomposition.csv"), index=False)
    yearly.to_sql("decomposition", conn, if_exists="replace", index=False)
    conn.close()

    valid = out.dropna(subset=["premium"])
    peak = valid.loc[valid["premium"].idxmax()]
    print(f"Analysed {len(out)} days ({out['date'].min()} to {out['date'].max()})")
    print(f"Average premium: {valid['premium'].mean() * 100:+.2f}%")
    print(f"Peak premium:    {peak['premium'] * 100:+.2f}% on {peak['date']}")


if __name__ == "__main__":
    run()
