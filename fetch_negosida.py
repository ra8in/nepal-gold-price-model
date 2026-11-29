"""
fetch_negosida.py
-----------------
Scrapes the daily fine-gold (Chhapawal) price from negosida.org and saves
each raw HTML page so the scrape can be verified later.

Run:  python fetch_negosida.py
Output: data/raw/negosida/<date>.html   (one file per page fetched)
        data/negosida_raw.csv           (date, price_per_tola)
"""

import os
import time
import requests
from bs4 import BeautifulSoup
import pandas as pd

RAW_DIR = os.path.join("data", "raw", "negosida")
OUT_CSV = os.path.join("data", "negosida_raw.csv")

HEADERS = {"User-Agent": "nepal-gold-research/1.0 (academic project)"}
BASE_URL = "https://www.negosida.org/gold-price/"  # adjust if slug differs

os.makedirs(RAW_DIR, exist_ok=True)


def fetch_page(url, page_num):
    """Download one listing page and save the raw HTML. Return the HTML text."""
    page_url = url if page_num == 1 else f"{url}page/{page_num}/"
    resp = requests.get(page_url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    # save raw HTML so we can inspect it offline
    path = os.path.join(RAW_DIR, f"page_{page_num:04d}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(resp.text)
    return resp.text


def parse_page(html):
    """
    Pull (date, price_per_tola) pairs from one listing page.
    negosida.org posts each day's rate as a table row or article entry.
    Adjust the CSS selectors below after inspecting the live HTML.
    Returns a list of dicts.
    """
    soup = BeautifulSoup(html, "html.parser")
    rows = []

    # --- adapt these selectors to the actual page structure ---
    # Common pattern: a <table> with columns Date | Chhapawal | Tejabi | Silver
    for tr in soup.select("table tr"):
        cells = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(cells) < 2:
            continue
        date_str = cells[0]   # e.g. "2026-11-28" or "Mangsir 13, 2083"
        price_str = cells[1]  # Chhapawal price per tola, e.g. "311,100"
        try:
            price = float(price_str.replace(",", ""))
            rows.append({"date_raw": date_str, "price_per_tola": price})
        except ValueError:
            continue  # skip header rows or non-numeric cells

    return rows


def run():
    all_rows = []
    page = 1

    while True:
        print(f"  fetching page {page}…")
        html = fetch_page(BASE_URL, page)
        rows = parse_page(html)

        if not rows:
            print("  no more data — stopping.")
            break

        all_rows.extend(rows)
        page += 1
        time.sleep(1.5)  # be polite: 1.5 s between requests

    df = pd.DataFrame(all_rows)
    # normalise dates to YYYY-MM-DD where possible; leave raw column too
    df["date"] = pd.to_datetime(df["date_raw"], errors="coerce").dt.date
    df = df.sort_values("date").drop_duplicates("date")
    df.to_csv(OUT_CSV, index=False)
    print(f"Saved {len(df)} rows → {OUT_CSV}")


if __name__ == "__main__":
    run()
