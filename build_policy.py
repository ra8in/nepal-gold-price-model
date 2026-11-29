"""
build_policy.py
---------------
Creates the hand-built policy_changes table from the duty timeline,
quota history and luxury-tax timeline in the research notes.

Every row has a source URL so the numbers can be verified.

Run:  python build_policy.py
Output: data/policy_changes.csv
"""

import os
import pandas as pd

OUT_CSV = os.path.join("data", "policy_changes.csv")
os.makedirs("data", exist_ok=True)

# ── Customs duty ─────────────────────────────────────────────────────────────
# kind = "flat_per_10g" → value is NPR per 10 g (bank import rate)
# kind = "percent"      → value is the ad-valorem rate (e.g. 0.15 = 15%)

DUTY = [
    # effective_date, kind, value, source_url, note
    ("2013-01-01", "flat_per_10g", 2300,
     "https://myrepublica.nagariknetwork.com/news/gold-rs-3-600-per-tola-expensive-than-global-price",
     "Opening rate (~Rs 2,682/tola ÷ 1.16638); in force before Jan 2013"),

    ("2013-01-24", "flat_per_10g", 3000,
     "https://www.sharesansar.com/newsdetail/nrb-allows-registered-individual-traders-to-buy-one-kilogram-gold-a-day",
     "Raised from Rs 2,682 to Rs 3,500/tola after India hiked duty 4%→6%"),

    ("2013-09-13", "flat_per_10g", 5200,
     "https://newbusinessage.com",
     "Cabinet +44%: Rs 3,000→5,200/10g to curb smuggling to India (India duty ~10%)"),

    ("2015-07-16", "flat_per_10g", 4200,
     "https://kathmandupost.com",
     "FY 2072/73 budget: Rs 1,000 cut after unsold bank stock; FENEGOSIDA lobbied"),

    ("2017-07-16", "flat_per_10g", 4300,
     "https://nagariknetwork.com",
     "FY 2074/75 Finance Act: small step-up Rs 4,200→4,300/10g"),

    ("2019-05-29", "flat_per_10g", 5000,
     "https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/",
     "FY 2076/77 budget announced; market repriced same day (formal effect Jul 16)"),

    ("2019-11-01", "flat_per_10g", 6500,
     "https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/",
     "Kartik 2076 cabinet: Rs 5,000→6,500/10g (+30%), +Rs 1,100/tola same day"),

    ("2020-05-29", "flat_per_10g", 8500,
     "https://kathmandupost.com/money/2020/08/01/as-gold-price-soars-to-six-digit-figure-sales-plummet",
     "FY 2077/78 budget (announced May 29, formal Jul 16 2020): Rs 6,500→8,500/10g"),

    ("2023-06-01", "percent", 0.15,
     "https://kathmandupost.com/money/2023/06/02/gold-surges-to-rs113-300-after-announcement-of-import-duty",
     "FY 2080/81 budget: flat rate replaced by 15% of landed value; Rs 113,300/tola"),

    ("2024-05-30", "percent", 0.20,
     "https://kathmandupost.com/money/2024/05/31/customers-shy-away-as-gold-price-soars",
     "FY 2081/82 budget: 15%→20%; formal Jul 16 2024; toward record Rs 142,200"),

    ("2024-11-25", "percent", 0.10,
     "https://kathmandupost.com/money/2024/11/25/gold-prices-drop-by-rs15-900-per-tola-after-customs-duty-reduced",
     "Mangsir 2081 cabinet: 20%→10% to curb India smuggling; −Rs 15,900 same day"),

    ("2026-05-28", "percent", 0.20,
     "https://risingnepaldaily.com/news/81211",
     "FY 2083/84 budget: 10%→20%; +Rs 20,500 same day to Rs 311,100/tola"),
]

# ── Import quota ──────────────────────────────────────────────────────────────
# kind = "kg_per_day", value = daily limit in kg

QUOTA = [
    ("2011-07-01", "kg_per_day", 15,
     "https://www.sharesansar.com/newsdetail/nrb-allows-registered-individual-traders-to-buy-one-kilogram-gold-a-day",
     "NRB 2068 BS circular baseline; exact start date approximate"),

    ("2019-11-01", "kg_per_day", 20,
     "https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/",
     "In force Nov 2019; exact raise date before this not confirmed"),

    ("2020-04-01", "kg_per_day", 10,
     "https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply",
     "COVID-19: halved to conserve forex reserves; exact date ~Apr 2020"),

    ("2021-04-03", "kg_per_day", 20,
     "https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply",
     "Demand recovered; reserves stabilised"),

    ("2022-03-06", "kg_per_day", 10,
     "https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply",
     "Ukraine war + trade deficit pressure; festival shortage reported"),

    ("2023-09-27", "kg_per_day", 20,
     "https://kathmandupost.com/money/2023/10/13/nepalis-have-no-money-to-spend-on-gold-say-traders",
     "External sector stabilised; Ministry of Industry recommended raise"),

    ("2025-10-10", "kg_per_day", 25,
     "https://english.pardafas.com/nepal-rastra-bank-increases-daily-gold-import-quota-to-25-kg-raises-remittance-limit-to-rs-2-5-million/",
     "Pre-Tihar; strong forex reserves"),
]

# ── Luxury tax ────────────────────────────────────────────────────────────────
# kind = "luxury_tax_percent"; value = rate (0.02 = 2%)
# In the daily rate only briefly; treat as outside-rate flag for now.

LUXURY = [
    ("2023-07-16", "luxury_tax_percent", 0.02,
     "https://kathmandupost.com/money/2023/05/30/budget-ups-luxury-tax-on-high-end-goods-services",
     "FY 2080/81: 2% luxury tax on gold purchases above Rs 10 lakh; at shop counter"),

    ("2025-07-16", "luxury_tax_percent", 0.02,
     "https://english.onlinekhabar.com/gold-and-silver-traders-stage-protest-against-luxury-tax-and-vat.html",
     "FY 2082/83: threshold removed; 2% at every level incl. banks. Suspended Jul 11 2025 by agreement."),

    ("2025-09-01", "luxury_tax_percent", 0.00,
     "https://ekantipur.com/business/2025/09/01/en/the-luxury-charge-in-gold-is-now-only-from-the-consumer-52-00.html",
     "Finance Act 2082 amended: tax only once, at consumer counter; effectively 0 in daily rate"),

    ("2026-05-28", "luxury_tax_percent", 0.00,
     "https://risingnepaldaily.com/news/81211",
     "FY 2083/84 budget: 2% luxury tax on gold abolished entirely"),
]


def build():
    rows = []
    for date, kind, value, url, note in DUTY:
        rows.append({"effective_date": date, "item": "customs_duty",
                     "kind": kind, "value": value, "source_url": url, "note": note})
    for date, kind, value, url, note in QUOTA:
        rows.append({"effective_date": date, "item": "import_quota",
                     "kind": kind, "value": value, "source_url": url, "note": note})
    for date, kind, value, url, note in LUXURY:
        rows.append({"effective_date": date, "item": "luxury_tax",
                     "kind": kind, "value": value, "source_url": url, "note": note})

    df = pd.DataFrame(rows).sort_values("effective_date")
    df.to_csv(OUT_CSV, index=False)
    print(f"Saved {len(df)} rows → {OUT_CSV}")


if __name__ == "__main__":
    build()
