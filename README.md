# Nepal Gold Price: Is It Fair?

Nepal's daily gold price is published each morning by **FENEGOSIDA** (Federation of Nepal Gold & Silver Dealers' Association) with no published formula. This project builds its own dataset from four public sources, reconstructs the theoretical "fair" price from first principles, and lets buyers see how wide the local premium is and why it moves.

**Live app →** https://nepal-gold-price-model.streamlit.app/

---

## The problem

Nepali families buy gold for weddings, Dashain, Tihar, and long-term savings, yet daily news only reports *"gold rose by Rs X today"* — never *"compared to what world prices, FX, and customs duty say it should cost."*

This project answers four questions:

1. **Is today's rate fair?** How far does FENEGOSIDA's rate sit above the landed + duty cost?
2. **How big is the premium over time?** When did it spike abnormally?
3. **World gold vs weaker rupee:** How much of gold's rise since 2013 came from global gold prices vs NPR depreciation against USD?
4. **Policy impact:** How did customs duty changes and NRB import quotas move the premium?

> A positive premium is **not** proof of overcharging — it reflects fixed transport/margin assumptions, import quota supply squeezes, and cross-border arbitrage with India.

---

## How the data was built

Data is collected directly from four public sources:

| Dataset | Public Source | How it is collected |
|---|---|---|
| Nepal daily gold rate | [FENEGOSIDA (`fenegosida.org`)](https://fenegosida.org/history) | `fetchers/fenegosida.py` queries FENEGOSIDA's public monthly history endpoint (`api.fenegosida.org`) from March 2013 onward, saves monthly JSON files under `data/raw/fenegosida/`, and extracts daily fine gold (Chhapawal) per tola. |
| USD/NPR exchange rate | [NRB Forex API v1](https://www.nrb.org.np/api/forex/v1/) | `fetchers/nrb_exchange_rate.py` downloads daily USD buying and selling rates from 2013 onward (`per_page=100`, no API key needed). |
| World gold price | Yahoo Finance (`GC=F`) | `fetchers/world_gold.py` downloads daily COMEX Gold Futures close prices (USD/oz) as a free proxy for the LBMA PM Fix and forward-fills weekend/holiday gaps. The analysis matches each Nepal date with the **previous day's** close, because FENEGOSIDA sets its rate in the Nepal morning, before New York trades that day. |
| Policy changes | Nepal budgets & news reports | `src/build_policy.py` builds 23 hand-built rows covering customs duty (12 rows), NRB daily import quotas (7 rows), and luxury tax (4 rows), each with a source URL. Rows still missing an exact article are marked `UNCONFIRMED` in the note. |

---

## Fair price formula

```text
TOLA_PER_OZ = 11.6638 / 31.1035        # 1 tola = 11.6638 g, 1 troy oz = 31.1035 g

W = usd_per_oz × usd_sell × TOLA_PER_OZ   # world gold price in NPR per tola
                                          # (usd_per_oz = previous day's close)

# Until May 2023 (flat duty in NPR per 10 g)
fair = ( W × 1.008 + 1.16638 × duty_per_10g ) × 1.010

# From June 2023 (percentage duty on landed value)
fair = W × 1.008 × (1 + duty_rate) × 1.010

premium = (actual - fair) / fair
```

**Fixed assumptions** (kept constant so changes in the premium come from the data, not tuning):
- Freight, insurance & local handling = `0.8%`
- Bank + dealer margin = `1.0%` (`0.5%` bank + `0.5%` dealer, consistent with NRB's 1% bank cap)

**Reading the premium:** the average premium comes out slightly negative (about −0.5%). That says more about the assumptions than about dealers: COMEX futures (`GC=F`) usually trade a little above spot, and the 0.8% + 1.0% costs are fixed estimates, not calibrated. So the **level** of the premium is approximate; the **changes** over time (around duty changes, quota cuts and festivals) are the useful signal.

**What the model leaves out:** FENEGOSIDA's committee sets the rate around 10:30 AM using the live Kitco price, and reportedly weights the international price 75% and the Indian market price 25%. This model uses 100% international and a daily close, so part of the premium is the India effect and intraday movement.

**Policy rows used in the formula:** only customs duty. Import quotas and luxury tax are kept in `policy_changes` and shown in the app for context, but are not part of the fair price.

---

## Project structure

Focused modules with one responsibility each:

```text
nepal-gold-price-model/
├── .github/workflows/
│   └── daily_update.yml      # GitHub Actions cron at 11:00 AM NPT daily
├── fetchers/
│   ├── __init__.py
│   ├── fenegosida.py         # fetch daily Chhapawal rates from FENEGOSIDA API (+ raw JSON cache)
│   ├── nrb_exchange_rate.py  # fetch daily USD/NPR rates from NRB Forex API
│   └── world_gold.py         # fetch daily world gold USD/oz via yfinance (GC=F)
├── src/
│   ├── __init__.py           # shared .env loader helper
│   ├── build_policy.py       # build policy_changes.csv with source URLs
│   ├── build_db.py           # load the 4 CSVs into SQLite (data/db/gold.db)
│   ├── analyse.py            # compute fair price, premium & yearly decomposition -> gold.db + CSVs
│   └── agent.py              # OpenRouter free-model AI agent with 4 SQL tools
├── data/
│   ├── raw/                  # cached raw JSON from FENEGOSIDA (gitignored)
│   ├── db/
│   │   └── gold.db           # SQLite database built on startup (gitignored)
│   └── *.csv                 # pre-collected CSV tables
├── app.py                    # 5-tab Streamlit + Plotly dashboard (today, past day-wise, history, decomposition, agent)
├── .env.example              # template for optional OPENROUTER_API_KEY
├── requirements.txt
└── README.md
```

---

## How to run

### 1 · Install & run the dashboard locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Pre-collected CSVs are already included under `data/`, and `app.py` builds `data/db/gold.db` automatically on startup. The first four tabs (*Today's Price*, *Past Day-Wise Prices*, *Premium History*, and *World vs Rupee*) work **with zero API keys**.

### 2 · Refresh data & rebuild database (optional)

Daily updates run automatically at **11:00 AM NPT (05:15 UTC)** via GitHub Actions ([daily_update.yml](.github/workflows/daily_update.yml)), committing updated CSVs back to `main`. To refresh manually from the public sources:

```bash
python fetchers/fenegosida.py         # recent months (--full to re-fetch from March 2013)
python fetchers/nrb_exchange_rate.py  # last 30 days (--full to re-fetch from 2013)
python fetchers/world_gold.py         # updates data/world_gold.csv
python src/build_policy.py            # rebuilds data/policy_changes.csv
python src/build_db.py                # reloads raw CSVs -> data/db/gold.db
python src/analyse.py                 # recomputes analysis & decomposition -> gold.db + CSVs
```

### 3 · Enable the optional AI agent locally

The **Ask the Agent** tab uses OpenRouter's free auto-router (`openrouter/free`), querying `gold.db` strictly through four fixed SQL tools (`get_premium_on_date`, `get_avg_premium_for_year`, `get_duty_on_date`, and `get_latest_price`) and handling free-tier rate limits gracefully.

To enable it in a local run, get a free API key at [openrouter.ai/keys](https://openrouter.ai/keys), copy `.env.example` to `.env` (gitignored), and add your key:

```bash
cp .env.example .env
# Edit .env and set OPENROUTER_API_KEY=sk-or-v1-...
streamlit run app.py
```

---

## Out of scope

- Dates before March 2013 (where FENEGOSIDA's digital history begins)
- Retail making charges (*jyala*), wastage (*jarti*), and 13% VAT on making charges (paid at the shop counter, outside the daily rate)
- Daily Indian retail prices (discussed as policy context for duty changes, not modelled)
- Price forecasting

> This project is for learning and analysis only. **Not financial advice.**

---

## Key sources

- FENEGOSIDA daily rate history: [fenegosida.org/history](https://fenegosida.org/history)
- NRB Forex API v1: [nrb.org.np/api-docs-v1](https://www.nrb.org.np/api-docs-v1)
- Customs duty changes: [Republica Nov 2019](https://myrepublica.nagariknetwork.com/news/govt-ups-customs-duty-on-gold-by-rs-2-000-per-tola/), [Kathmandu Post Jun 2023](https://kathmandupost.com/money/2023/06/02/gold-surges-to-rs113-300-after-announcement-of-import-duty), [Kathmandu Post Nov 2024](https://kathmandupost.com/money/2024/11/25/gold-prices-drop-by-rs15-900-per-tola-after-customs-duty-reduced), [Rising Nepal May 2026](https://risingnepaldaily.com/news/81211)
- Import quotas: [Kathmandu Post Sep 2022](https://kathmandupost.com/money/2022/09/19/festival-gold-sales-like-to-drop-on-low-supply), [Pardafas Oct 2025](https://english.pardafas.com/nepal-rastra-bank-increases-daily-gold-import-quota-to-25-kg-raises-remittance-limit-to-rs-2-5-million/)
- Cross-check reference only (not used as data): [nepal-bullion-price](https://github.com/pawanpaudel93/nepal-bullion-price)
