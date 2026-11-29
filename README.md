# Nepal Gold Price — Is It Fair?

Nepal's daily gold price is set by one body (FENEGOSIDA) with no published formula. This project collects data from four public sources, reconstructs the fair price from first principles, and shows buyers how big the gap is — and why it moves.

**Live app →** _(add your Streamlit Community Cloud link here after deploying)_

---

## The problem

Nepali families buy gold for weddings, Dashain, Tihar and savings. The only price available is "gold went up Rs X today." There is no easy way to check whether that price is reasonable given the world price, the exchange rate and the import duty.

This project answers four questions:

1. Is today's price fair?
2. How big is the premium over the fair price, and when was it unusually large?
3. How much of gold's rise since 2013 came from the world price, and how much from a weaker rupee?
4. How did duty changes and import quotas move the premium?

> A premium is **not** proof of overcharging. It includes import duty, freight, bank and dealer margins. This project shows its size and when it is unusual.

---

## Data — built from public sources

| Dataset | Source | How it was collected |
|---|---|---|
| Nepal daily gold rate | [negosida.org](https://negosida.org) | Scraped with `requests` + `BeautifulSoup`; raw HTML saved |
| USD/NPR exchange rate | [NRB Forex API](https://www.nrb.org.np/api/forex/v1/) | Fetched via the public REST API; no key needed |
| World gold price | Yahoo Finance (`GC=F`) | Downloaded with `yfinance`; free, no key |
| Policy changes | News sources (see table in research notes) | Hand-built from 11 duty rows, 7 quota rows, 4 luxury-tax rows |

### Fair price formula

```
TOLA_PER_OZ = 11.6638 / 31.1035   # unit conversion

W = usd_per_oz × usd_sell × TOLA_PER_OZ   # world price in NPR per tola

# Until May 2023 — flat duty (NPR per 10 g)
fair = ( W × 1.008 + 1.16638 × duty_per_10g ) × 1.010

# From June 2023 — percentage duty
fair = W × 1.008 × (1 + duty_rate) × 1.010

premium = (actual − fair) / fair
```

**Assumptions** (stated so they can be challenged):
- Freight + insurance = 0.8% of world price
- Bank + dealer margin = 1.0% (capped at 1% under NRB 2011 rules)

Calibrate these on a calm month, then keep them fixed.

---

## Project structure

```
goldprice/
├── fetch_negosida.py     scrape FENEGOSIDA daily gold rates
├── fetch_nrb.py          download NRB USD/NPR rates via API
├── fetch_world_gold.py   download world gold price via yfinance
├── build_policy.py       build hand-crafted policy_changes table
├── build_db.py           load all CSVs into gold.db (SQLite)
├── analyse.py            compute fair price and premium; save results
├── app.py                Streamlit dashboard
├── agent.py              AI agent (OpenRouter free model)
├── requirements.txt
└── data/
    ├── raw/negosida/     raw HTML pages (one per scraped page)
    ├── negosida_raw.csv
    ├── nrb_fx.csv
    ├── world_gold.csv
    ├── policy_changes.csv
    ├── analysis.csv
    └── decomposition.csv
```

One file, one job. Each script can be run on its own and re-run safely without creating duplicates.

---

## How to run

### 1 · Install dependencies

```bash
pip install -r requirements.txt
```

### 2 · Collect the data

```bash
python fetch_negosida.py      # scrapes negosida.org (takes a few minutes)
python fetch_nrb.py           # calls NRB API
python fetch_world_gold.py    # downloads gold futures via yfinance
python build_policy.py        # writes the hand-built policy table
```

### 3 · Build the database and run the analysis

```bash
python build_db.py    # loads all CSVs → gold.db
python analyse.py     # computes fair price, premium, decomposition
```

### 4 · Launch the app

```bash
streamlit run app.py
```

### 5 · AI agent (optional)

The agent uses a **free OpenRouter model** (`mistralai/mistral-7b-instruct:free`).
Add your key before running:

```bash
export OPENROUTER_API_KEY="sk-or-..."
streamlit run app.py
```

Or add to `.streamlit/secrets.toml`:

```toml
OPENROUTER_API_KEY = "sk-or-..."
```

If the free daily limit is reached, the app shows a friendly message instead of crashing.

---

## Deploying to Streamlit Community Cloud (free)

1. Push this repo to GitHub (public).
2. Go to [share.streamlit.io](https://share.streamlit.io) → New app → pick this repo.
3. Set `app.py` as the main file.
4. Add `OPENROUTER_API_KEY` in the app's Secrets panel (optional).

The app works without the agent key — only the "Ask the Agent" tab is disabled.

---

## Key findings (to be completed after data collection)

- Average premium since 2013: _% (to be filled)
- Largest premium spike: _date_, _%
- Duty changes explain most one-day jumps; the Sep 2013 (+44%) and Nov 2024 (−50%) changes show up most clearly
- The 10 kg quota periods (Apr 2020–Apr 2021, Mar 2022–Sep 2023) raised the premium during Dashain and Tihar when demand was 30–40 kg/day

---

## Out of scope

- Prices before 2013 (FENEGOSIDA history starts then)
- India prices (mentioned in README as context, not modelled)
- Making charges and VAT (paid at the shop counter, not in the daily rate)
- Price prediction

---

## Sources (selected)

- FENEGOSIDA / NEGOSIDA daily rates: negosida.org
- NRB Forex API: nrb.org.np/api/forex/v1
- Duty hike Nov 2019: [Republica](https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/)
- Duty cut Nov 2024: [Kathmandu Post](https://kathmandupost.com/money/2024/11/25/gold-prices-drop-by-rs15-900-per-tola-after-customs-duty-reduced)
- Duty hike May 2026: [Rising Nepal](https://risingnepaldaily.com/news/81211)
- Quota history: [Kathmandu Post Sep 2022](https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply), [Pardafas Oct 2025](https://english.pardafas.com/nepal-rastra-bank-increases-daily-gold-import-quota-to-25-kg-raises-remittance-limit-to-rs-2-5-million/)
- Cross-check formula: [nepal-bullion-price](https://github.com/pawanpaudel93/nepal-bullion-price) (not used as data source)
