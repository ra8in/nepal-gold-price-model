"""
fetchers/fenegosida.py
----------------------
Fetches daily fine-gold (Chhapawal) prices from FENEGOSIDA's public history API
(backed by https://fenegosida.org/history) and saves each month's raw JSON.

Why we save raw files: so every scraped number can be inspected and verified
without hitting FENEGOSIDA's server again.

Run:    python fetchers/fenegosida.py
Output: data/raw/fenegosida/YYYY-MM.json   (one raw JSON file per month)
        data/fenegosida_raw.csv            (date, price_per_tola)
"""

import argparse
import csv
import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "data", "raw", "fenegosida")
OUT_CSV = os.path.join(ROOT, "data", "fenegosida_raw.csv")

API_URL = "https://api.fenegosida.org/api/website/v1/Dashboard/monthwisehistory"
HEADERS = {"User-Agent": "nepal-gold-research/1.0 (student finance project)"}
NPT = ZoneInfo("Asia/Kathmandu")

# FENEGOSIDA's public database starts at id=1 in March 2013
START_YEAR = 2013
START_MONTH = 3

# 1 tola = 11.6638 g (used when early 2013 months only list 10 g rates)
TOLA_PER_10G = 1.16638


def iter_months(start_year, start_month, end_date):
    """Yield 'YYYY-MM' strings from start_year/start_month up to end_date."""
    y, m = start_year, start_month
    while (y, m) <= (end_date.year, end_date.month):
        yield f"{y:04d}-{m:02d}"
        m += 1
        if m > 12:
            m = 1
            y += 1


def fetch_month(ym, refresh=False):
    """Return raw JSON records for one month, using local cache when already saved."""
    raw_path = os.path.join(RAW_DIR, f"{ym}.json")
    if os.path.exists(raw_path) and not refresh:
        with open(raw_path, "r", encoding="utf-8") as f:
            return json.load(f)

    resp = requests.get(API_URL, params={"date": ym}, headers=HEADERS, timeout=20)
    if resp.status_code == 204 or not resp.text.strip():
        records = []  # e.g. May 2020 COVID lockdown when no daily rates were issued
    else:
        resp.raise_for_status()
        records = resp.json()

    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    time.sleep(0.5)  # polite delay between requests
    return records


def extract_tola_rates(records):
    """
    Pick the daily fine-gold (Chhapawal) rate per tola from one month's records.
    Early 2013 months only recorded 10 g rates, so we convert those to per-tola.
    """
    per_day = {}
    for item in records:
        day = str(item.get("todayDate", ""))[:10]
        kind = item.get("rateType", "")
        val = item.get("baseRatePerGram")
        if not day or val is None:
            continue

        entry = per_day.setdefault(day, {})
        if kind == "छापावाल सुन (१ तोला)":
            entry["tola"] = float(val)
        elif kind == "छापावाल सुन (१० ग्राम)":
            entry["10g"] = float(val)

    rows = {}
    for day, vals in per_day.items():
        # Guard rare FENEGOSIDA typos (e.g. 2014-12-10, 2015-02-22) where tola < 10g rate
        if "tola" in vals and ("10g" not in vals or vals["tola"] >= vals["10g"]):
            rows[day] = vals["tola"]
        elif "10g" in vals:
            rows[day] = round(vals["10g"] * TOLA_PER_10G, 2)
    return rows


def load_existing_csv():
    """Load existing rows from OUT_CSV if present so CI runs only need recent months."""
    by_date = {}
    if not os.path.exists(OUT_CSV):
        return by_date
    with open(OUT_CSV, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("date") and row.get("price_per_tola"):
                by_date[row["date"]] = float(row["price_per_tola"])
    return by_date


def run(full=False):
    os.makedirs(RAW_DIR, exist_ok=True)
    today = datetime.now(NPT).date()
    months = list(iter_months(START_YEAR, START_MONTH, today))

    if not full and os.path.exists(OUT_CSV):
        # Seed past history from CSV and re-fetch only the last 2 months (handles month rollover)
        by_date = load_existing_csv()
        target_months = months[-2:]
        refresh_set = set(target_months)
    else:
        by_date = {}
        target_months = months
        refresh_set = {months[-1]}

    for ym in target_months:
        records = fetch_month(ym, refresh=(ym in refresh_set))
        by_date.update(extract_tola_rates(records))
        print(f"  {ym}: {len(by_date)} total days so far")

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "price_per_tola"])
        for day in sorted(by_date):
            writer.writerow([day, by_date[day]])

    print(f"Saved {len(by_date)} rows -> {OUT_CSV}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch FENEGOSIDA daily gold prices.")
    parser.add_argument("--full", action="store_true", help="Re-check all months from 2013-03")
    run(full=parser.parse_args().full)
