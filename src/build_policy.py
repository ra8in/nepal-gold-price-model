"""
src/build_policy.py
-------------------
Builds the hand-curated policy_changes table from news sources and
Nepal Finance Acts (customs duty, NRB import quota, and luxury tax).

Every row includes a source URL; rows still missing an exact article
are marked UNCONFIRMED in the note.

Run:    python src/build_policy.py
Output: data/policy_changes.csv
"""

import csv
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_CSV = os.path.join(ROOT, "data", "policy_changes.csv")

# Customs duty:
#   "flat_per_10g" -> value is NPR per 10 g (bank import rate, until May 2023)
#   "percent"      -> value is ad-valorem rate, e.g. 0.15 = 15% (from June 2023)
DUTY = [
    ("2013-01-01", "flat_per_10g", 2300,
     "https://myrepublica.nagariknetwork.com/news/gold-rs-3-600-per-tola-expensive-than-global-price",
     "Opening rate (~Rs 2,682/tola / 1.16638); in force before Jan 2013"),
    ("2013-01-24", "flat_per_10g", 3000,
     "https://www.sharesansar.com/newsdetail/nrb-allows-registered-individual-traders-to-buy-one-kilogram-gold-a-day",
     "Raised from Rs 2,682 to Rs 3,500/tola after India hiked duty 4%->6% (source covers the quota; duty article still to link)"),
    ("2013-09-13", "flat_per_10g", 5200,
     "https://newbusinessage.com",
     "UNCONFIRMED (no article link yet; local price fell that day, so date/value doubtful). Cabinet +44%: Rs 3,000->5,200/10g to curb smuggling to India"),
    ("2015-07-16", "flat_per_10g", 4200,
     "https://kathmandupost.com",
     "UNCONFIRMED (no article link yet). FY 2072/73 budget: Rs 1,000 cut after unsold bank stock built up"),
    ("2017-07-16", "flat_per_10g", 4300,
     "https://nagariknetwork.com",
     "UNCONFIRMED (no article link yet). FY 2074/75 Finance Act: small step-up Rs 4,200->4,300/10g"),
    ("2019-05-29", "flat_per_10g", 5000,
     "https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/",
     "FY 2076/77 budget announced; market repriced on announcement day"),
    ("2019-11-01", "flat_per_10g", 6500,
     "https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/",
     "Kartik 2076 cabinet: Rs 5,000->6,500/10g (+Rs 1,100/tola same day)"),
    ("2020-05-29", "flat_per_10g", 8500,
     "https://kathmandupost.com/money/2020/08/01/as-gold-price-soars-to-six-digit-figure-sales-plummet",
     "FY 2077/78 budget announced May 29 (formal effect Jul 16, 2020)"),
    ("2023-06-01", "percent", 0.15,
     "https://kathmandupost.com/money/2023/06/02/gold-surges-to-rs113-300-after-announcement-of-import-duty",
     "FY 2080/81 budget: flat duty replaced by 15% of landed value"),
    ("2024-05-30", "percent", 0.20,
     "https://kathmandupost.com/money/2024/05/31/customers-shy-away-as-gold-price-soars",
     "FY 2081/82 budget: 15%->20% (formal effect Jul 16, 2024)"),
    ("2024-11-25", "percent", 0.10,
     "https://kathmandupost.com/money/2024/11/25/gold-prices-drop-by-rs15-900-per-tola-after-customs-duty-reduced",
     "Mangsir 2081 cabinet: 20%->10% to curb India smuggling (-Rs 15,900/tola)"),
    ("2026-05-31", "percent", 0.20,
     "https://risingnepaldaily.com/news/81211",
     "FY 2083/84 budget: 10%->20%; FENEGOSIDA repriced May 31 (+Rs 20,500 to Rs 311,100)"),
]

# NRB daily import quota (kg_per_day)
QUOTA = [
    ("2011-07-01", "kg_per_day", 15,
     "https://www.sharesansar.com/newsdetail/nrb-allows-registered-individual-traders-to-buy-one-kilogram-gold-a-day",
     "NRB 2068 BS circular baseline (exact start date approximate)"),
    ("2019-11-01", "kg_per_day", 20,
     "https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/",
     "In force Nov 2019; exact raise date prior to 2019 unconfirmed"),
    ("2020-04-01", "kg_per_day", 10,
     "https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply",
     "COVID-19: halved to 10 kg/day to conserve forex reserves (~Apr 2020)"),
    ("2021-04-03", "kg_per_day", 20,
     "https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply",
     "Demand recovered; reserves stabilised"),
    ("2022-03-06", "kg_per_day", 10,
     "https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply",
     "Forex pressure from trade deficit; caused festival shortages"),
    ("2023-09-27", "kg_per_day", 20,
     "https://kathmandupost.com/money/2023/10/13/nepalis-have-no-money-to-spend-on-gold-say-traders",
     "External sector stabilised; quota restored to 20 kg/day"),
    ("2025-10-10", "kg_per_day", 25,
     "https://english.pardafas.com/nepal-rastra-bank-increases-daily-gold-import-quota-to-25-kg-raises-remittance-limit-to-rs-2-5-million/",
     "Raised to 25 kg/day before Tihar on strong forex reserves"),
]

# Luxury tax (outside the daily bank rate; tracked for policy context)
LUXURY = [
    ("2023-07-16", "luxury_tax_percent", 0.02,
     "https://kathmandupost.com/money/2023/05/30/budget-ups-luxury-tax-on-high-end-goods-services",
     "FY 2080/81: 2% luxury tax only above Rs 10 lakh at shop counter"),
    ("2025-07-16", "luxury_tax_percent", 0.02,
     "https://english.onlinekhabar.com/gold-and-silver-traders-stage-protest-against-luxury-tax-and-vat.html",
     "FY 2082/83: threshold removed (2% on all sales); protests and partial suspension reported from Jul 11 2025 until the Sep 2025 amendment"),
    ("2025-09-01", "luxury_tax_percent", 0.00,
     "https://ekantipur.com/business/2025/09/01/en/the-luxury-charge-in-gold-is-now-only-from-the-consumer-52-00.html",
     "Finance Act 2082 amended: collected once at consumer counter (0 in daily rate)"),
    ("2026-05-28", "luxury_tax_percent", 0.00,
     "https://risingnepaldaily.com/news/81211",
     "FY 2083/84 budget: 2% luxury tax abolished entirely"),
]


def build():
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    rows = []
    for effective_date, kind, value, url, note in DUTY:
        rows.append((effective_date, "customs_duty", kind, value, url, note))
    for effective_date, kind, value, url, note in QUOTA:
        rows.append((effective_date, "import_quota", kind, value, url, note))
    for effective_date, kind, value, url, note in LUXURY:
        rows.append((effective_date, "luxury_tax", kind, value, url, note))

    rows.sort(key=lambda r: r[0])

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["effective_date", "item", "kind", "value", "source_url", "note"])
        writer.writerows(rows)

    print(f"Saved {len(rows)} rows -> {OUT_CSV}")


if __name__ == "__main__":
    build()
