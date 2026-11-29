"""
fetchers/nrb_exchange_rate.py
-----------------------------
Downloads daily USD/NPR exchange rates from Nepal Rastra Bank's public Forex API.
No API key needed.

API: https://www.nrb.org.np/api/forex/v1/rates
     ?from=YYYY-MM-DD&to=YYYY-MM-DD&per_page=100&page=N

Run:    python fetchers/nrb_exchange_rate.py
Output: data/nrb_exchange_rate.csv   (date, usd_buy, usd_sell)
"""

import argparse
import csv
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_CSV = os.path.join(ROOT, "data", "nrb_exchange_rate.csv")

API_URL = "https://www.nrb.org.np/api/forex/v1/rates"
START = "2013-01-01"
PER_PAGE = 100  # NRB API rejects larger page sizes (e.g. 366 returns empty payload)
NPT = ZoneInfo("Asia/Kathmandu")


def fetch_page(from_date, to_date, page):
    """Fetch one page of NRB Forex rates and return the parsed JSON."""
    params = {
        "from": from_date,
        "to": to_date,
        "per_page": PER_PAGE,
        "page": page,
    }
    for attempt in range(3):
        try:
            resp = requests.get(API_URL, params=params, timeout=30)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(1.0)


def extract_usd(payload_list):
    """Return {date: (usd_buy, usd_sell)} for all USD entries on this page."""
    rows = {}
    for entry in payload_list or []:
        day = entry["date"]
        for rate in entry.get("rates", []):
            if rate["currency"]["iso3"] == "USD":
                buy, sell = rate.get("buy"), rate.get("sell")
                if buy is not None and sell is not None:
                    rows[day] = (float(buy), float(sell))
                break  # one USD entry per day
    return rows


def load_existing_csv():
    """Load existing FX rows from OUT_CSV if present so daily updates only fetch recent days."""
    by_date = {}
    if not os.path.exists(OUT_CSV):
        return by_date
    with open(OUT_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("date") and row.get("usd_buy") and row.get("usd_sell"):
                by_date[row["date"]] = (float(row["usd_buy"]), float(row["usd_sell"]))
    return by_date


def run(full=False):
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    today = datetime.now(NPT).date()
    end_date = today.isoformat()

    if not full and os.path.exists(OUT_CSV):
        by_date = load_existing_csv()
        from_date = (today - timedelta(days=30)).isoformat()
    else:
        by_date = {}
        from_date = START

    first = fetch_page(from_date, end_date, page=1)
    pagination = first["pagination"]
    total_pages = pagination["pages"]
    print(f"NRB records ({from_date} to {end_date}): {pagination['total']} across {total_pages} page(s)")

    by_date.update(extract_usd(first["data"]["payload"]))

    for page in range(2, total_pages + 1):
        print(f"  fetching page {page}/{total_pages}...")
        data = fetch_page(from_date, end_date, page=page)
        by_date.update(extract_usd(data["data"]["payload"]))
        time.sleep(0.2)  # polite delay

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "usd_buy", "usd_sell"])
        for day in sorted(by_date):
            buy, sell = by_date[day]
            writer.writerow([day, buy, sell])

    print(f"Saved {len(by_date)} rows -> {OUT_CSV}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch NRB daily USD/NPR exchange rates.")
    parser.add_argument("--full", action="store_true", help="Re-fetch full history from 2013-01-01")
    run(full=parser.parse_args().full)

