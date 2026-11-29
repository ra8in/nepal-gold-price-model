"""
app.py
------
Streamlit dashboard — What Makes Up Nepal's Gold Price?

Works completely without an API key for all charts and tables.
The optional "Ask the Agent" tab uses OPENROUTER_API_KEY from env or Streamlit secrets.

Run locally: streamlit run app.py
"""

import os
import sqlite3

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "data", "db", "gold.db")

st.set_page_config(
    page_title="Nepal Gold Price — Is It Fair?",
    page_icon="🪙",
    layout="wide",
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


def render_day_breakdown(row, policy_df, chart_key):
    """Show headline metrics, detailed rupee breakdown table, and build-up charts for one day."""
    day_str = row["date"].strftime("%Y-%m-%d")
    actual = float(row["actual_npr"])
    w_tola = float(row["world_tola_npr"])
    freight = float(row["freight_npr"])
    duty = float(row["duty_npr"])
    margin = float(row["margin_npr"])
    fair = float(row["fair_npr"])
    extra_world = float(row["extra_vs_world_npr"])
    gap = float(row["gap_vs_fair_npr"])
    prem_pct = float(row["premium"]) * 100
    extra_pct = (extra_world / w_tola * 100) if w_tola else 0.0

    # Keep values compact so st.metric never truncates them with "..."
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("FENEGOSIDA (Rs / tola)", f"Rs {actual:,.0f}")
    c2.metric("World base (Rs / tola)", f"Rs {w_tola:,.0f}")
    c3.metric(
        "Total extra over world",
        f"{extra_world:+,.0f} Rs",
        delta=f"{extra_pct:+.1f}% vs world",
        delta_color="off",
    )
    c4.metric(
        "Model fair price (Rs / tola)",
        f"Rs {fair:,.0f}",
        delta=f"{prem_pct:+.2f}% ({gap:+,.0f} Rs gap)",
        delta_color="inverse",
    )

    st.caption(
        f"Date: **{day_str}** · "
        f"World gold: **USD {row['world_usd_oz']:,.2f}/oz** · "
        f"NRB sell rate: **Rs {row['usd_sell']:,.2f}/USD** · "
        f"Customs duty: **{format_duty(row['duty_kind'], row['duty_value'])}** · "
        f"NRB quota: **{active_quota_text(row['date'], policy_df)}**"
    )

    duty_rule = (
        f"{row['duty_value'] * 100:.0f}% of (World + Freight)"
        if row["duty_kind"] == "percent"
        else f"Rs {int(row['duty_value']):,}/10g × 1.16638"
    )

    breakdown_rows = [
        {
            "Component": "1. World gold base (W)",
            "Rule / calculation": f"USD {row['world_usd_oz']:,.2f} × Rs {row['usd_sell']:,.2f} × 11.6638 / 31.1035",
            "NPR / tola": fmt_rs(w_tola),
            "Share of actual": f"{w_tola / actual * 100:.1f}%",
        },
        {
            "Component": "2. Freight & insurance",
            "Rule / calculation": "0.8% of world base",
            "NPR / tola": fmt_rs(freight, signed=True),
            "Share of actual": f"{freight / actual * 100:.1f}%",
        },
        {
            "Component": "3. Customs duty",
            "Rule / calculation": duty_rule,
            "NPR / tola": fmt_rs(duty, signed=True),
            "Share of actual": f"{duty / actual * 100:.1f}%",
        },
        {
            "Component": "4. Bank & dealer margin",
            "Rule / calculation": "1.0% (0.5% bank + 0.5% dealer)",
            "NPR / tola": fmt_rs(margin, signed=True),
            "Share of actual": f"{margin / actual * 100:.1f}%",
        },
        {
            "Component": "= Model fair price",
            "Rule / calculation": "World + Freight + Duty + Margin",
            "NPR / tola": fmt_rs(fair),
            "Share of actual": f"{fair / actual * 100:.1f}%",
        },
        {
            "Component": "5. Leftover gap (Actual − Fair)",
            "Rule / calculation": "Unexplained by formula (quota / lag / market)",
            "NPR / tola": fmt_rs(gap, signed=True),
            "Share of actual": f"{gap / actual * 100:+.1f}%",
        },
        {
            "Component": "= FENEGOSIDA actual rate",
            "Rule / calculation": "Published Nepal daily fine-gold rate",
            "NPR / tola": fmt_rs(actual),
            "Share of actual": "100.0%",
        },
        {
            "Component": "Summary: Total extra over world",
            "Rule / calculation": "Freight + Duty + Margin + Gap (Actual − W)",
            "NPR / tola": fmt_rs(extra_world, signed=True),
            "Share of actual": f"{extra_world / actual * 100:.1f}%",
        },
    ]

    st.subheader("Detailed rupee breakdown")
    st.dataframe(pd.DataFrame(breakdown_rows), width="stretch", hide_index=True)

    left, right = st.columns(2)
    with left:
        st.subheader("Full price build-up (NPR / tola)")
        y_top = max(actual, fair, w_tola) * 1.18
        fig = go.Figure(go.Waterfall(
            orientation="v",
            measure=["absolute", "relative", "relative", "relative", "total", "relative", "total"],
            x=["World", "Freight", "Duty", "Margin", "Fair", "Gap", "Actual"],
            y=[w_tola, freight, duty, margin, 0, gap, 0],
            text=[
                f"{w_tola:,.0f}",
                f"+{freight:,.0f}",
                f"+{duty:,.0f}",
                f"+{margin:,.0f}",
                f"{fair:,.0f}",
                f"{gap:+,.0f}",
                f"{actual:,.0f}",
            ],
            textposition="outside",
            cliponaxis=False,
            increasing={"marker": {"color": "#1E88E5"}},
            decreasing={"marker": {"color": "#43A047"}},
            totals={"marker": {"color": "#FFB300"}},
        ))
        fig.update_layout(
            yaxis_title="NPR per tola",
            yaxis={"range": [0, y_top]},
            margin={"t": 35, "b": 30},
            showlegend=False,
            height=380,
        )
        st.plotly_chart(fig, width="stretch", key=f"{chart_key}_waterfall")

    with right:
        st.subheader("Extra cost layers only (NPR / tola)")
        extra_labels = ["Freight (0.8%)", "Customs duty", "Margin (1.0%)", "Gap (Actual − Fair)"]
        extra_vals = [freight, duty, margin, gap]
        extra_colors = ["#42A5F5", "#EF5350", "#FFA726", "#66BB6A" if gap <= 0 else "#AB47BC"]
        y_min = min(0.0, gap) * 1.35 if gap < 0 else 0.0
        y_max = max(freight, duty, margin, gap, 1.0) * 1.22

        fig_extra = go.Figure(go.Bar(
            x=extra_labels,
            y=extra_vals,
            marker_color=extra_colors,
            text=[f"{v:+,.0f} Rs" for v in extra_vals],
            textposition="outside",
            cliponaxis=False,
        ))
        fig_extra.update_layout(
            yaxis_title="NPR per tola",
            yaxis={"range": [y_min, y_max]},
            margin={"t": 35, "b": 30},
            showlegend=False,
            height=380,
        )
        st.plotly_chart(fig_extra, width="stretch", key=f"{chart_key}_extras")


st.sidebar.title("🪙 Nepal Gold Price")
st.sidebar.markdown(
    "Measures how far FENEGOSIDA's daily fine-gold rate sits above the world "
    "price + NRB exchange rate + customs duty, and why the gap moves."
)

# Auto-build gold.db on cloud deploy if CSVs are present in the repo
if not os.path.exists(DB_PATH) and os.path.exists(os.path.join(ROOT, "data", "fenegosida_raw.csv")):
    import analyse
    import build_db
    build_db.run()
    analyse.run()

db_mtime = os.path.getmtime(DB_PATH) if os.path.exists(DB_PATH) else 0.0
df = load_table("analysis", date_cols=["date"], db_mtime=db_mtime)
policy = load_table("policy_changes", date_cols=["effective_date"], db_mtime=db_mtime)
decomp = load_table("decomposition", db_mtime=db_mtime)

if df.empty:
    st.warning(
        "No analysis data found in `data/db/gold.db`. Run the fetchers, "
        "`python build_policy.py`, `python build_db.py`, and `python analyse.py` first."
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
        render_day_breakdown(latest, policy, chart_key="today")
        st.info(
            "A premium is **not** proof of overcharging — it reflects fixed assumptions "
            "(0.8% freight, 1.0% bank/dealer margin), import quotas, and cross-border "
            "demand. Store-counter making charges (jyala/jarti) and 13% VAT on making "
            "charges are outside this daily rate."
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
            f"No FENEGOSIDA rate published on {picked} (holiday or lockdown). "
            f"Showing closest earlier trading day: **{chosen_row['date'].strftime('%Y-%m-%d')}**."
        )
    else:
        chosen_row = exact.iloc[0]

    render_day_breakdown(chosen_row, policy, chart_key="past")

    st.divider()
    st.subheader("All past daily prices (day by day)")

    years = sorted(valid["date"].dt.year.unique(), reverse=True)
    col_f1, col_f2 = st.columns([1, 2])
    selected_year = col_f1.selectbox("Filter by year", ["All years"] + [str(y) for y in years])

    table_df = valid if selected_year == "All years" else valid[valid["date"].dt.year == int(selected_year)]
    table_df = table_df.sort_values("date", ascending=False).copy()

    display_df = pd.DataFrame({
        "Date": table_df["date"].dt.strftime("%Y-%m-%d"),
        "FENEGOSIDA (Rs)": table_df["actual_npr"].round(0).astype(int),
        "World Base (Rs)": table_df["world_tola_npr"].round(0).astype(int),
        "Freight (Rs)": table_df["freight_npr"].round(0).astype(int),
        "Duty (Rs)": table_df["duty_npr"].round(0).astype(int),
        "Margin (Rs)": table_df["margin_npr"].round(0).astype(int),
        "Fair Price (Rs)": table_df["fair_npr"].round(0).astype(int),
        "Extra vs World (Rs)": table_df["extra_vs_world_npr"].round(0).astype(int),
        "Gap vs Fair (Rs)": table_df["gap_vs_fair_npr"].round(0).astype(int),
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
            "FENEGOSIDA (Rs)": st.column_config.NumberColumn(format="localized"),
            "World Base (Rs)": st.column_config.NumberColumn(format="localized"),
            "Freight (Rs)": st.column_config.NumberColumn(format="localized"),
            "Duty (Rs)": st.column_config.NumberColumn(format="localized"),
            "Margin (Rs)": st.column_config.NumberColumn(format="localized"),
            "Fair Price (Rs)": st.column_config.NumberColumn(format="localized"),
            "Extra vs World (Rs)": st.column_config.NumberColumn(format="localized"),
            "Gap vs Fair (Rs)": st.column_config.NumberColumn(format="localized"),
            "Premium (%)": st.column_config.NumberColumn(format="%.2f%%"),
            "World ($/oz)": st.column_config.NumberColumn(format="dollar"),
            "NRB Sell": st.column_config.NumberColumn(format="%.2f"),
        },
    )
    col_f2.download_button(
        "Download filtered table (CSV)",
        data=display_df.to_csv(index=False).encode("utf-8"),
        file_name=f"nepal_gold_daily_{selected_year.replace(' ', '_').lower()}.csv",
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

    st.subheader("Actual vs model fair price (NPR per tola)")
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["actual_npr"],
                              name="FENEGOSIDA actual", line={"color": "#FFB300"}))
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["fair_npr"],
                              name="Model fair price", line={"color": "#1E88E5", "dash": "dash"}))
    fig2.update_layout(legend={"orientation": "h"}, yaxis_title="NPR per tola")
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
        fig3.add_trace(go.Bar(x=decomp["year"], y=decomp["avg_actual"],
                              name="Actual average price", marker_color="#FFB300"))
        fig3.add_trace(go.Scatter(x=decomp["year"], y=decomp["cf_world_only"],
                                  name="If only world gold changed", line={"color": "#43A047"}))
        fig3.add_trace(go.Scatter(x=decomp["year"], y=decomp["cf_fx_only"],
                                  name="If only FX rate changed", line={"color": "#1E88E5", "dash": "dash"}))
        fig3.update_xaxes(dtick=1)
        fig3.update_layout(yaxis_title="NPR per tola (annual average)", legend={"orientation": "h"})
        st.plotly_chart(fig3, width="stretch")

# ── Tab 5: AI Agent ───────────────────────────────────────────────────────────
with tab5:
    st.header("🤖 Ask the agent")
    st.markdown("Answers come from fixed SQL tools over `gold.db` — never guessed numbers.")

    try:
        import agent as ag

        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not api_key:
            try:
                api_key = st.secrets["OPENROUTER_API_KEY"]
            except (FileNotFoundError, KeyError):
                api_key = ""

        if not api_key:
            st.warning(
                "No `OPENROUTER_API_KEY` set. Add it to `.streamlit/secrets.toml` or "
                "your environment to enable the agent. Charts above work without any key."
            )
        else:
            question = st.text_input(
                "Ask a question:",
                placeholder="e.g. What was the premium on 2024-11-25?",
            )
            if st.button("Ask") and question:
                with st.spinner("Querying database…"):
                    st.markdown(f"**Answer:** {ag.ask(question, api_key)}")
    except ImportError:
        st.info("agent.py not found — agent tab disabled.")
