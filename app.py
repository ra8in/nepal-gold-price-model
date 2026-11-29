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
def load_table(name, date_cols=None):
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH)
    try:
        return pd.read_sql(f"SELECT * FROM {name}", conn, parse_dates=date_cols or [])
    except Exception:
        return pd.DataFrame()
    finally:
        conn.close()


def format_duty(kind, value):
    if kind == "percent":
        return f"{value * 100:.0f}%"
    return f"Rs {int(value):,} / 10g"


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

df = load_table("analysis", date_cols=["date"])
policy = load_table("policy_changes", date_cols=["effective_date"])
decomp = load_table("decomposition")

if df.empty:
    st.warning(
        "No analysis data found in `gold.db`. Run the fetchers, "
        "`python build_policy.py`, `python build_db.py`, and `python analyse.py` first."
    )
    st.stop()

tab1, tab2, tab3, tab4 = st.tabs(
    ["📈 Today's Price", "📊 Premium History", "🔍 World vs Rupee", "🤖 Ask the Agent"]
)

# ── Tab 1: Latest day ─────────────────────────────────────────────────────────
with tab1:
    valid = df.dropna(subset=["premium"])
    if valid.empty:
        st.info("No valid fair-price rows computed yet.")
    else:
        latest = valid.iloc[-1]
        st.header(f"Gold price on {latest['date'].strftime('%Y-%m-%d')}")

        c1, c2, c3 = st.columns(3)
        c1.metric("FENEGOSIDA rate", f"Rs {latest['actual_npr']:,.0f} / tola")
        c2.metric("Model fair price", f"Rs {latest['fair_npr']:,.0f} / tola")
        c3.metric(
            "Premium",
            f"{latest['premium'] * 100:+.1f}%",
            help="(Actual - Fair) / Fair. Positive means local price exceeds model cost.",
        )

        st.caption(
            f"World gold: **\\${latest['world_usd_oz']:,.0f}/oz** · "
            f"NRB sell rate: **Rs {latest['usd_sell']:,.2f}/USD** · "
            f"Customs duty: **{format_duty(latest['duty_kind'], latest['duty_value'])}**"
        )

        st.info(
            "A premium is **not** proof of overcharging — it reflects fixed assumptions "
            "(0.8% freight, 1.0% bank/dealer margin), import quotas, and cross-border "
            "demand. This tool highlights its size and unusual spikes."
        )

# ── Tab 2: Premium over time + policy events ──────────────────────────────────
with tab2:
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
    fig.update_yaxes(tickformat=".0%")

    duty_changes = policy[policy["item"] == "customs_duty"] if not policy.empty else pd.DataFrame()
    for _, row in duty_changes.iterrows():
        d = row["effective_date"]
        if year_range[0] <= d.year <= year_range[1]:
            label = format_duty(row["kind"], row["value"])
            fig.add_vline(
                x=d.timestamp() * 1000,
                line_dash="dot",
                line_color="red",
                opacity=0.45,
                annotation_text=label,
                annotation_position="top right",
            )

    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Actual vs model fair price (NPR per tola)")
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["actual_npr"],
                              name="FENEGOSIDA actual", line=dict(color="#FFB300")))
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["fair_npr"],
                              name="Model fair price", line=dict(color="#1E88E5", dash="dash")))
    fig2.update_layout(legend=dict(orientation="h"), yaxis_title="NPR per tola")
    st.plotly_chart(fig2, use_container_width=True)

    if not policy.empty:
        with st.expander("View hand-built policy_changes table (with sources)"):
            st.dataframe(policy, use_container_width=True)

# ── Tab 3: World gold vs rupee decomposition ──────────────────────────────────
with tab3:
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
                                  name="If only world gold changed", line=dict(color="#43A047")))
        fig3.add_trace(go.Scatter(x=decomp["year"], y=decomp["cf_fx_only"],
                                  name="If only FX rate changed", line=dict(color="#1E88E5", dash="dash")))
        fig3.update_layout(yaxis_title="NPR per tola (annual average)", legend=dict(orientation="h"))
        st.plotly_chart(fig3, use_container_width=True)

# ── Tab 4: AI Agent ───────────────────────────────────────────────────────────
with tab4:
    st.header("🤖 Ask the agent")
    st.markdown("Answers come from fixed SQL tools over `gold.db` — never guessed numbers.")

    try:
        import agent as ag

        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not api_key:
            try:
                api_key = st.secrets["OPENROUTER_API_KEY"]
            except Exception:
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
