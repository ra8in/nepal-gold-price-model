"""
fetch_nrb.py
------------
Downloads USD/NPR daily exchange rates from the Nepal Rastra Bank public API.
No API key needed.

API: https://www.nrb.org.np/api/forex/v1/rates
     ?from=YYYY-MM-DD&to=YYYY-MM-DD&per_page=366&page=N

Run:  python fetch_nrb.py
Output: data/nrb_fx.csv   (date, usd_buy, usd_sell)
"""

import os
import math
import requests
import pandas as pd

OUT_CSV = os.path.join("data", "nrb_fx.csv")
API_URL = "https://www.nrb.org.np/api/forex/v1/rates"
START   = "2013-01-01"
END     = "2026-11-29"      # update to today when you run

os.makedirs("data", exist_ok=True)


def fetch_page(from_date, to_date, page, per_page=366):
    """Call the NRB API for one page of results. Returns the JSON payload."""
    params = {
        "from":     from_date,
        "to":       to_date,
        "per_page": per_page,
        "page":     page,
    }
    resp = requests.get(API_URL, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def extract_usd(payload_list):
    """Pull (date, usd_buy, usd_sell) from each day's entry."""
    rows = []
    for entry in payload_list:
        date = entry["date"]
        for rate in entry["rates"]:
            if rate["currency"]["iso3"] == "USD":
                rows.append({
                    "date":     date,
                    "usd_buy":  float(rate["buy"]),
                    "usd_sell": float(rate["sell"]),
                })
                break  # only one USD row per day
    return rows


def run():
    all_rows = []
    page = 1

    # first call to find out total number of records
    data = fetch_page(START, END, page=1, per_page=366)
    total = data["data"]["pagination"]["total"]
    per_page = 366
    total_pages = math.ceil(total / per_page)
    print(f"Total records: {total} across {total_pages} page(s)")

    all_rows.extend(extract_usd(data["data"]["payload"]))

    for page in range(2, total_pages + 1):
        print(f"  fetching page {page}/{total_pages}…")
        data = fetch_page(START, END, page=page, per_page=per_page)
        all_rows.extend(extract_usd(data["data"]["payload"]))

    df = pd.DataFrame(all_rows)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df = df.sort_values("date").drop_duplicates("date")
    df.to_csv(OUT_CSV, index=False)
    print(f"Saved {len(df)} rows → {OUT_CSV}")


if __name__ == "__main__":
    run()
