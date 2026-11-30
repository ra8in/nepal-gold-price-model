"""
app.py
------
Streamlit dashboard: Nepal Gold Price

Works completely without an API key for all charts and tables.
The optional "Ask the Agent" tab uses OPENROUTER_API_KEY from .env, env, or Streamlit secrets.

Run locally: streamlit run app.py
"""

import os
import sqlite3

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import load_env

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "data", "db", "gold.db")
TOLA_GRAMS = 11.6638
FENEGOSIDA_HELP = (
    "FENEGOSIDA (Federation of Nepal Gold & Silver Dealers' Association) is the trade body "
    "that sets and publishes Nepal's official daily fine-gold (Chhapawal / 24K) benchmark rate "
    "each trading morning without a published formula."
)

load_env(os.path.join(ROOT, ".env"))

st.set_page_config(
    page_title="Nepal Gold Price: Fair?",
    page_icon="🪙",
    layout="wide",
)
st.html(
    "<style>"
    '[data-testid="stMetric"] [data-testid="stMetricValue"], '
    '[data-testid="stMetric"] [data-testid="stMetricValue"] p '
    "{ font-size: clamp(1.4rem, 1.85vw, 1.95rem); }"
    "</style>"
)


@st.cache_data
def load_table(name, date_cols=None, db_mtime=0.0):
    # db_mtime busts the cache automatically whenever gold.db is rebuilt
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH)
    try:
        return pd.read_sql(f"SELECT * FROM {name}", conn, parse_dates=date_cols or [])
    except (sqlite3.Error, pd.errors.DatabaseError):
        return pd.DataFrame()
    finally:
        conn.close()


def format_duty(kind, value):
    if kind == "percent":
        return f"{value * 100:.0f}% of landed"
    return f"Rs {int(value):,} / 10g"


def fmt_rs(val, signed=False):
    if signed:
        sign = "+" if val >= 0 else "-"
        return f"{sign}Rs {abs(val):,.2f}"
    return f"Rs {val:,.2f}"


def active_quota_text(day, policy_df):
    """Return the NRB daily import quota in force on `day`, if known."""
    if policy_df.empty:
        return "Unknown"
    quotas = policy_df[(policy_df["item"] == "import_quota") & (policy_df["effective_date"] <= day)]
    if quotas.empty:
        return "Unknown"
    val = int(quotas.sort_values("effective_date").iloc[-1]["value"])
    return f"{val} kg / day"


def render_day_breakdown(
    row, policy_df, chart_key, unit_label="tola", scale=1.0, qty=1.0, scope_label="per tola"
):
    """Show headline metrics, detailed rupee breakdown table, and build-up charts for one day."""
    day_str = row["date"].strftime("%Y-%m-%d")
    is_gram = unit_label == "g"
    show_decimals = is_gram or (qty % 1 != 0)
    num_fmt = ",.2f" if show_decimals else ",.0f"

    actual = float(row["actual_npr"]) * scale
    w_tola = float(row["world_tola_npr"]) * scale
    freight = float(row["freight_npr"]) * scale
    duty = float(row["duty_npr"]) * scale
    margin = float(row["margin_npr"]) * scale
    fair = float(row["fair_npr"]) * scale
    extra_world = float(row["extra_vs_world_npr"]) * scale
    gap = float(row["gap_vs_fair_npr"]) * scale
    prem_pct = float(row["premium"]) * 100
    extra_pct = (extra_world / w_tola * 100) if w_tola else 0.0

    # Keep values compact so st.metric never truncates them with "..."
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"FENEGOSIDA ({scope_label})", f"Rs {actual:{num_fmt}}", help=FENEGOSIDA_HELP)
    c2.metric(f"World base ({scope_label})", f"Rs {w_tola:{num_fmt}}")
    c3.metric(
        "Total extra over world",
        f"{extra_world:+{num_fmt}} Rs",
        delta=f"{extra_pct:+.1f}% vs world",
        delta_color="off",
    )
    c4.metric(
        f"Model fair price ({scope_label})",
        f"Rs {fair:{num_fmt}}",
        delta=f"{prem_pct:+.2f}% ({gap:+{num_fmt}} Rs gap)",
        delta_color="inverse",
    )

    st.caption(
        f"Date: **{day_str}** · "
        f"World gold: **USD {row['world_usd_oz']:,.2f}/oz** · "
        f"NRB sell rate: **Rs {row['usd_sell']:,.2f}/USD** · "
        f"Customs duty: **{format_duty(row['duty_kind'], row['duty_value'])}** · "
        f"NRB quota: **{active_quota_text(row['date'], policy_df)}**"
    )

    qty_mult = f" × {qty:g}" if qty != 1.0 else ""
    world_formula = (
        f"USD {row['world_usd_oz']:,.2f} × Rs {row['usd_sell']:,.2f} / 31.1035"
        if is_gram
        else f"USD {row['world_usd_oz']:,.2f} × Rs {row['usd_sell']:,.2f} × 11.6638 / 31.1035"
    ) + qty_mult
    if row["duty_kind"] == "percent":
        duty_rule = f"{row['duty_value'] * 100:.0f}% of (World + Freight)"
    elif is_gram:
        duty_rule = f"Rs {int(row['duty_value']):,}/10g ÷ 10{qty_mult}"
    else:
        duty_rule = f"Rs {int(row['duty_value']):,}/10g × 1.16638{qty_mult}"

    rs_col = f"NPR ({scope_label})"
    breakdown_rows = [
        {
            "Component": "1. World gold base (W)",
            "Rule / calculation": world_formula,
            rs_col: fmt_rs(w_tola),
            "Share of actual": f"{w_tola / actual * 100:.1f}%",
        },
        {
            "Component": "2. Freight & insurance",
            "Rule / calculation": "0.8% of world base",
            rs_col: fmt_rs(freight, signed=True),
            "Share of actual": f"{freight / actual * 100:.1f}%",
        },
        {
            "Component": "3. Customs duty",
            "Rule / calculation": duty_rule,
            rs_col: fmt_rs(duty, signed=True),
            "Share of actual": f"{duty / actual * 100:.1f}%",
        },
        {
            "Component": "4. Bank & dealer margin",
            "Rule / calculation": "1.0% (0.5% bank + 0.5% dealer)",
            rs_col: fmt_rs(margin, signed=True),
            "Share of actual": f"{margin / actual * 100:.1f}%",
        },
        {
            "Component": "= Model fair price",
            "Rule / calculation": "World + Freight + Duty + Margin",
            rs_col: fmt_rs(fair),
            "Share of actual": f"{fair / actual * 100:.1f}%",
        },
        {
            "Component": "5. Leftover gap (Actual − Fair)",
            "Rule / calculation": "Unexplained by formula (quota / lag / market)",
            rs_col: fmt_rs(gap, signed=True),
            "Share of actual": f"{gap / actual * 100:+.1f}%",
        },
        {
            "Component": "= FENEGOSIDA actual rate",
            "Rule / calculation": "Published Nepal daily fine-gold rate",
            rs_col: fmt_rs(actual),
            "Share of actual": "100.0%",
        },
        {
            "Component": "Summary: Total extra over world",
            "Rule / calculation": "Freight + Duty + Margin + Gap (Actual − W)",
            rs_col: fmt_rs(extra_world, signed=True),
            "Share of actual": f"{extra_world / actual * 100:.1f}%",
        },
    ]

    st.subheader("Detailed rupee breakdown")
    st.dataframe(pd.DataFrame(breakdown_rows), width="stretch", hide_index=True)

    left, right = st.columns(2)
    with left:
        st.subheader(f"Full price build-up (NPR {scope_label})")
        y_top = max(actual, fair, w_tola) * 1.18
        fig = go.Figure(go.Waterfall(
            orientation="v",
            measure=["absolute", "relative", "relative", "relative", "total", "relative", "total"],
            x=["World", "Freight", "Duty", "Margin", "Fair", "Gap", "Actual"],
            y=[w_tola, freight, duty, margin, 0, gap, 0],
            text=[
                f"{w_tola:{num_fmt}}",
                f"+{freight:{num_fmt}}",
                f"+{duty:{num_fmt}}",
                f"+{margin:{num_fmt}}",
                f"{fair:{num_fmt}}",
                f"{gap:+{num_fmt}}",
                f"{actual:{num_fmt}}",
            ],
            textposition="outside",
            cliponaxis=False,
            increasing={"marker": {"color": "#1E88E5"}},
            decreasing={"marker": {"color": "#43A047"}},
            totals={"marker": {"color": "#FFB300"}},
        ))
        fig.update_layout(
            yaxis_title=f"NPR ({scope_label})",
            yaxis={"range": [0, y_top]},
            margin={"t": 35, "b": 30},
            showlegend=False,
            height=380,
        )
        st.plotly_chart(fig, width="stretch", key=f"{chart_key}_waterfall")

    with right:
        st.subheader(f"Extra cost layers only (NPR {scope_label})")
        extra_labels = ["Freight (0.8%)", "Customs duty", "Margin (1.0%)", "Gap (Actual − Fair)"]
        extra_vals = [freight, duty, margin, gap]
        extra_colors = ["#42A5F5", "#EF5350", "#FFA726", "#66BB6A" if gap <= 0 else "#AB47BC"]
        y_min = min(0.0, gap) * 1.35 if gap < 0 else 0.0
        y_max = max(freight, duty, margin, gap, 1.0) * 1.22

        fig_extra = go.Figure(go.Bar(
            x=extra_labels,
            y=extra_vals,
            marker_color=extra_colors,
            text=[f"{v:+{num_fmt}} Rs" for v in extra_vals],
            textposition="outside",
            cliponaxis=False,
        ))
        fig_extra.update_layout(
            yaxis_title=f"NPR ({scope_label})",
            yaxis={"range": [y_min, y_max]},
            margin={"t": 35, "b": 30},
            showlegend=False,
            height=380,
        )
        st.plotly_chart(fig_extra, width="stretch", key=f"{chart_key}_extras")


st.sidebar.title("🪙 Nepal Gold Price")
st.sidebar.markdown(
    f'Measures how far <abbr title="{FENEGOSIDA_HELP}" '
    'style="text-decoration: underline dotted; cursor: help;">FENEGOSIDA</abbr>\'s '
    "daily rate sits above world price + exchange rate + customs duty, and why the gap moves.",
    unsafe_allow_html=True,
    help=FENEGOSIDA_HELP,
)
unit_choice = st.sidebar.radio(
    "Display unit",
    ["Per Tola (11.6638 g)", "Per Gram (1 g)"],
    index=0,
)
is_gram = unit_choice.startswith("Per Gram")
unit_label = "g" if is_gram else "tola"
unit_word = "gram" if is_gram else "tola"
unit_plural = "grams" if is_gram else "tolas"
scale = (1.0 / TOLA_GRAMS) if is_gram else 1.0

st.sidebar.markdown("---")
st.sidebar.subheader("🧮 Custom quantity")
qty = st.sidebar.number_input(
    f"Quantity ({unit_plural})",
    min_value=0.01,
    value=1.0,
    step=0.5,
    format="%.2f",
    help=f"Multiply daily prices by this quantity to calculate cost for any number of {unit_plural}.",
)
qty_unit = "g" if is_gram else ("tola" if qty <= 1.0 else "tolas")
qty_label = f"{qty:g} {qty_unit}"
scope_label = f"per {unit_word}" if qty == 1.0 else f"for {qty_label}"
equiv_text = f"{qty / TOLA_GRAMS:.2f} tolas" if is_gram else f"{qty * TOLA_GRAMS:.2f} g"
st.sidebar.caption(f"Showing prices **{scope_label}** ({qty_label} = {equiv_text}).")
total_scale = scale * qty

# Auto-build (or refresh) gold.db on cloud deploy whenever CSVs are newer than gold.db
source_csvs = [
    os.path.join(ROOT, "data", name)
    for name in ("fenegosida_raw.csv", "nrb_exchange_rate.csv", "world_gold.csv", "policy_changes.csv")
]
if os.path.exists(source_csvs[0]):
    db_time = os.path.getmtime(DB_PATH) if os.path.exists(DB_PATH) else 0.0
    latest_csv_time = max(os.path.getmtime(p) for p in source_csvs if os.path.exists(p))
    if latest_csv_time > db_time:
        from src import analyse, build_db

        build_db.run()
        analyse.run()

db_mtime = os.path.getmtime(DB_PATH) if os.path.exists(DB_PATH) else 0.0
df = load_table("analysis", date_cols=["date"], db_mtime=db_mtime)
policy = load_table("policy_changes", date_cols=["effective_date"], db_mtime=db_mtime)
decomp = load_table("decomposition", db_mtime=db_mtime)

if df.empty:
    st.warning(
        "No analysis data found in `data/db/gold.db`. Run the fetchers, "
        "`python src/build_policy.py`, `python src/build_db.py`, and `python src/analyse.py` first."
    )
    st.stop()

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📈 Today's Price",
    "📅 Past Day-Wise Prices",
    "📊 Premium History",
    "🔍 World vs Rupee",
    "🤖 Ask the Agent",
])

# ── Tab 1: Latest day detailed breakdown ──────────────────────────────────────
with tab1:
    valid = df.dropna(subset=["premium"])
    if valid.empty:
        st.info("No valid fair-price rows computed yet.")
    else:
        latest = valid.iloc[-1]
        st.header(f"Latest gold price breakdown ({latest['date'].strftime('%Y-%m-%d')})")

        # Tell the user when the newest FENEGOSIDA rate is not yet analysed
        gold = load_table("gold_prices", date_cols=["date"], db_mtime=db_mtime)
        if not gold.empty and gold["date"].max() > latest["date"]:
            st.warning(
                f"FENEGOSIDA has a rate for {gold['date'].max():%Y-%m-%d}, but the world gold "
                "or NRB rate for it is not in the data yet, so the breakdown shows "
                f"{latest['date']:%Y-%m-%d}. It updates after the daily refresh."
            )
        st.caption(
            "World gold = previous day's New York close (FENEGOSIDA sets its rate "
            "in the Nepal morning, before New York trades that day)."
        )
        render_day_breakdown(
            latest,
            policy,
            chart_key="today",
            unit_label=unit_label,
            scale=total_scale,
            qty=qty,
            scope_label=scope_label,
        )
        st.info(
            "A premium is **not** proof of overcharging — it reflects fixed assumptions "
            "(0.8% freight, 1.0% bank/dealer margin), import quotas, and cross-border "
            "demand. Store-counter making charges (jyala/jarti) and 13% VAT on making "
            "charges are outside this daily rate. Not financial advice."
        )

# ── Tab 2: Past day-wise lookup + full daily table ────────────────────────────
with tab2:
    valid = df.dropna(subset=["premium"]).sort_values("date").reset_index(drop=True)
    st.header("Past day-wise prices & extra cost breakdown")

    min_date = valid["date"].min().date()
    max_date = valid["date"].max().date()
    picked = st.date_input(
        "Pick any date to inspect its exact breakdown:",
        value=max_date,
        min_value=min_date,
        max_value=max_date,
    )

    picked_ts = pd.Timestamp(picked)
    exact = valid[valid["date"] == picked_ts]
    if exact.empty:
        prior = valid[valid["date"] <= picked_ts]
        chosen_row = prior.iloc[-1] if not prior.empty else valid.iloc[0]
        st.warning(
            f"No rate published on {picked} (holiday or lockdown). "
            f"Showing nearest earlier trading day: **{chosen_row['date'].strftime('%Y-%m-%d')}**."
        )
    else:
        chosen_row = exact.iloc[0]

    render_day_breakdown(
        chosen_row,
        policy,
        chart_key="past",
        unit_label=unit_label,
        scale=total_scale,
        qty=qty,
        scope_label=scope_label,
    )

    st.divider()
    st.subheader(f"All past daily prices (Rs {scope_label}, day by day)")

    years = sorted(valid["date"].dt.year.unique(), reverse=True)
    col_f1, col_f2 = st.columns([1, 2])
    selected_year = col_f1.selectbox("Filter by year", ["All years"] + [str(y) for y in years])

    table_df = valid if selected_year == "All years" else valid[valid["date"].dt.year == int(selected_year)]
    table_df = table_df.sort_values("date", ascending=False).copy()

    show_decimals = is_gram or (qty % 1 != 0)

    def _scale_col(series):
        s = series * total_scale
        return s.round(2) if show_decimals else s.round(0).astype(int)

    rs_fmt = "%.2f" if show_decimals else "localized"
    display_df = pd.DataFrame({
        "Date": table_df["date"].dt.strftime("%Y-%m-%d"),
        "FENEGOSIDA (Rs)": _scale_col(table_df["actual_npr"]),
        "World Base (Rs)": _scale_col(table_df["world_tola_npr"]),
        "Freight (Rs)": _scale_col(table_df["freight_npr"]),
        "Duty (Rs)": _scale_col(table_df["duty_npr"]),
        "Margin (Rs)": _scale_col(table_df["margin_npr"]),
        "Fair Price (Rs)": _scale_col(table_df["fair_npr"]),
        "Extra vs World (Rs)": _scale_col(table_df["extra_vs_world_npr"]),
        "Gap vs Fair (Rs)": _scale_col(table_df["gap_vs_fair_npr"]),
        "Premium (%)": (table_df["premium"] * 100).round(2),
        "Duty Rule": [format_duty(k, v) for k, v in zip(table_df["duty_kind"], table_df["duty_value"])],
        "World ($/oz)": table_df["world_usd_oz"].round(2),
        "NRB Sell": table_df["usd_sell"].round(2),
    })

    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
        column_config={
            "FENEGOSIDA (Rs)": st.column_config.NumberColumn(format=rs_fmt, help=FENEGOSIDA_HELP),
            "World Base (Rs)": st.column_config.NumberColumn(format=rs_fmt),
            "Freight (Rs)": st.column_config.NumberColumn(format=rs_fmt),
            "Duty (Rs)": st.column_config.NumberColumn(format=rs_fmt),
            "Margin (Rs)": st.column_config.NumberColumn(format=rs_fmt),
            "Fair Price (Rs)": st.column_config.NumberColumn(format=rs_fmt),
            "Extra vs World (Rs)": st.column_config.NumberColumn(format=rs_fmt),
            "Gap vs Fair (Rs)": st.column_config.NumberColumn(format=rs_fmt),
            "Premium (%)": st.column_config.NumberColumn(format="%.2f%%"),
            "World ($/oz)": st.column_config.NumberColumn(format="dollar"),
            "NRB Sell": st.column_config.NumberColumn(format="%.2f"),
        },
    )
    qty_tag = unit_label if qty == 1.0 else f"{qty:g}{unit_label}"
    col_f2.download_button(
        "Download filtered table (CSV)",
        data=display_df.to_csv(index=False).encode("utf-8"),
        file_name=f"nepal_gold_daily_{qty_tag}_{selected_year.replace(' ', '_').lower()}.csv",
        mime="text/csv",
    )

# ── Tab 3: Premium over time + policy events ──────────────────────────────────
with tab3:
    st.header("Premium over time")
    st.markdown("`premium = (actual - fair) / fair`. Dotted lines mark customs duty changes.")

    min_yr, max_yr = int(df["date"].dt.year.min()), int(df["date"].dt.year.max())
    year_range = st.slider("Year range", min_yr, max_yr, (min_yr, max_yr), step=1)

    plot_df = df[
        (df["date"].dt.year >= year_range[0]) & (df["date"].dt.year <= year_range[1])
    ].dropna(subset=["premium"])

    fig = px.line(
        plot_df,
        x="date",
        y="premium",
        labels={"premium": "Premium", "date": ""},
        color_discrete_sequence=["#FFB300"],
    )
    fig.update_yaxes(tickformat=".1%")

    duty_changes = policy[policy["item"] == "customs_duty"] if not policy.empty else pd.DataFrame()
    duty_in_range = duty_changes[
        (duty_changes["effective_date"].dt.year >= year_range[0])
        & (duty_changes["effective_date"].dt.year <= year_range[1])
    ]
    for idx, (_, row) in enumerate(duty_in_range.iterrows()):
        d = row["effective_date"]
        label = f"{row['value'] * 100:.0f}%" if row["kind"] == "percent" else f"Rs {int(row['value']):,}"
        fig.add_vline(
            x=d.timestamp() * 1000,
            line_dash="dot",
            line_color="red",
            opacity=0.45,
            annotation_text=label,
            annotation_position="top right" if idx % 2 == 0 else "bottom right",
        )

    st.plotly_chart(fig, width="stretch")

    st.subheader(f"Actual vs model fair price (NPR per {unit_word})")
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["actual_npr"] * scale,
                              name="Nepal actual (FENEGOSIDA)", line={"color": "#FFB300"}))
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["fair_npr"] * scale,
                              name="Model fair price", line={"color": "#1E88E5", "dash": "dash"}))
    fig2.update_layout(legend={"orientation": "h"}, yaxis_title=f"NPR per {unit_word}")
    st.plotly_chart(fig2, width="stretch")

    if not policy.empty:
        with st.expander("View hand-built policy_changes table (with sources)"):
            st.dataframe(policy, width="stretch", hide_index=True)

# ── Tab 4: World gold vs rupee decomposition ──────────────────────────────────
with tab4:
    st.header("What drove Nepal's gold price rise since 2013?")
    if decomp.empty:
        st.info("No decomposition table found.")
    else:
        st.markdown(
            "Counterfactual averages holding either the USD/NPR exchange rate or the "
            "USD world gold price fixed at its 2013 level."
        )
        fig3 = go.Figure()
        fig3.add_trace(go.Bar(x=decomp["year"], y=decomp["avg_actual"] * scale,
                              name="Actual average price", marker_color="#FFB300"))
        fig3.add_trace(go.Scatter(x=decomp["year"], y=decomp["cf_world_only"] * scale,
                                  name="If only world gold changed", line={"color": "#43A047"}))
        fig3.add_trace(go.Scatter(x=decomp["year"], y=decomp["cf_fx_only"] * scale,
                                  name="If only FX rate changed", line={"color": "#1E88E5", "dash": "dash"}))
        fig3.update_xaxes(dtick=1)
        fig3.update_layout(yaxis_title=f"NPR per {unit_word} (annual average)", legend={"orientation": "h"})
        st.plotly_chart(fig3, width="stretch")

# ── Tab 5: AI Agent ───────────────────────────────────────────────────────────
with tab5:
    st.header("🤖 Ask the agent")
    st.markdown("Answers come from fixed SQL tools over `gold.db` — no invented numbers.")

    try:
        from src import agent as ag

        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not api_key:
            try:
                api_key = st.secrets["OPENROUTER_API_KEY"]
            except (FileNotFoundError, KeyError):
                api_key = ""

        if not api_key:
            st.warning(
                "No `OPENROUTER_API_KEY` set. Add it to `.env`, `.streamlit/secrets.toml`, "
                "or your environment to enable the agent. Charts above work without any key."
            )
        else:
            st.caption(
                "Try: *What is the latest gold price?* · *What was the premium on 2024-11-25?* · "
                "*What was the average premium in 2020?* · *What customs duty applied on 2019-12-01?*"
            )

            if "agent_history" not in st.session_state:
                st.session_state.agent_history = []  # list of {"q": ..., "a": ...}

            # show history freely — no box, messages just flow on the page
            if st.session_state.agent_history:
                for turn in st.session_state.agent_history:
                    with st.chat_message("user"):
                        st.markdown(turn["q"])
                    with st.chat_message("assistant"):
                        st.markdown(turn["a"])

            # input bar sits right below the chat box
            question = st.chat_input("Ask a question about Nepal gold prices…")
            if question:
                st.session_state.agent_history.append({"q": question, "a": "…"})
                with st.spinner("Querying database…"):
                    answer = ag.ask(question, api_key)
                st.session_state.agent_history[-1]["a"] = answer
                st.rerun()

    except ImportError:
        st.info("src/agent.py not found — agent tab disabled.")
