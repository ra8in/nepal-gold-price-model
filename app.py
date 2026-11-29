"""
app.py
------
Streamlit app — Nepal Gold Price Fairness Dashboard.

Deploy free on Streamlit Community Cloud (no API key needed for the charts).
The AI agent tab needs an OPENROUTER_API_KEY in Streamlit secrets or .env.

Run locally:  streamlit run app.py
"""

import sqlite3
import os
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

DB = "gold.db"

# ── page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Nepal Gold Price — Is It Fair?",
    page_icon="🪙",
    layout="wide",
)

# ── load data ─────────────────────────────────────────────────────────────────
@st.cache_data
def load_analysis():
    conn = sqlite3.connect(DB)
    df = pd.read_sql("SELECT * FROM analysis", conn, parse_dates=["date"])
    conn.close()
    return df

@st.cache_data
def load_policy():
    conn = sqlite3.connect(DB)
    df = pd.read_sql("SELECT * FROM policy_changes", conn, parse_dates=["effective_date"])
    conn.close()
    return df

@st.cache_data
def load_decomp():
    conn = sqlite3.connect(DB)
    df = pd.read_sql("SELECT * FROM decomposition", conn)
    conn.close()
    return df


# ── sidebar ───────────────────────────────────────────────────────────────────
st.sidebar.title("🪙 Nepal Gold Price")
st.sidebar.markdown(
    "Does Nepal's daily gold price match what the world price, exchange rate "
    "and import duty say it should be?"
)

tab1, tab2, tab3, tab4 = st.tabs(
    ["📈 Today's Price", "📊 Premium History", "🔍 Decomposition", "🤖 Ask the Agent"]
)

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — TODAY'S PRICE
# ═══════════════════════════════════════════════════════════════════════════════
with tab1:
    df = load_analysis()
    latest = df.dropna(subset=["premium"]).iloc[-1]

    st.header(f"Gold price on {latest['date'].date()}")

    c1, c2, c3 = st.columns(3)
    c1.metric("FENEGOSIDA rate",  f"Rs {latest['actual_npr']:,.0f} / tola")
    c2.metric("Fair price (model)", f"Rs {latest['fair_npr']:,.0f} / tola")
    prem_pct = latest["premium"] * 100
    c3.metric(
        "Premium",
        f"{prem_pct:+.1f}%",
        help="(Actual − Fair) ÷ Fair. Includes duty, freight, bank & dealer margin.",
    )

    st.caption(
        f"World gold: **${latest['world_usd_oz']:,.0f}/oz** · "
        f"NRB sell rate: **Rs {latest['usd_sell']:,.2f}/USD** · "
        f"Duty: **{latest['duty_value'] if latest['duty_kind']=='percent' else str(int(latest['duty_value']))+' Rs/10g'}**"
    )

    st.markdown(
        "> A premium is **not** proof of overcharging — it includes import costs, taxes "
        "and margins. This model shows its size and when it is unusually large."
    )

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 2 — PREMIUM HISTORY
# ═══════════════════════════════════════════════════════════════════════════════
with tab2:
    df = load_analysis()
    policy = load_policy()
    duty_changes = policy[policy["item"] == "customs_duty"].copy()

    st.header("Premium over time")
    st.markdown(
        "The premium is `(actual − fair) / fair`. "
        "Vertical lines mark customs duty changes."
    )

    year_range = st.slider(
        "Year range", 2013, 2026, (2013, 2026), step=1, key="yr_prem"
    )
    plot_df = df[
        (df["date"].dt.year >= year_range[0]) &
        (df["date"].dt.year <= year_range[1])
    ].dropna(subset=["premium"])

    fig = px.line(
        plot_df, x="date", y="premium",
        labels={"premium": "Premium (fraction)", "date": ""},
        color_discrete_sequence=["#FFB300"],
    )
    fig.update_yaxes(tickformat=".0%")

    # add vertical lines for each duty change
    for _, row in duty_changes.iterrows():
        d = row["effective_date"]
        if year_range[0] <= d.year <= year_range[1]:
            fig.add_vline(
                x=d, line_dash="dot", line_color="red", opacity=0.5,
                annotation_text=f"duty: {row['note'][:30]}…",
                annotation_position="top right",
            )

    st.plotly_chart(fig, use_container_width=True)

    # actual vs fair
    st.subheader("Actual vs fair price (NPR per tola)")
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["actual_npr"],
                              name="FENEGOSIDA actual", line=dict(color="#FFB300")))
    fig2.add_trace(go.Scatter(x=plot_df["date"], y=plot_df["fair_npr"],
                              name="Model fair price", line=dict(color="#1E88E5", dash="dash")))
    fig2.update_layout(legend=dict(orientation="h"), yaxis_title="NPR per tola")
    st.plotly_chart(fig2, use_container_width=True)

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 3 — DECOMPOSITION
# ═══════════════════════════════════════════════════════════════════════════════
with tab3:
    decomp = load_decomp()
    st.header("What drove Nepal's gold price rise since 2013?")
    st.markdown(
        "If only **world gold** had changed (USD price), how far would the NPR price "
        "have risen? If only the **exchange rate** (USD/NPR) had weakened, how much "
        "would that add? The gap between the two lines is the rupee's contribution."
    )

    fig3 = go.Figure()
    fig3.add_trace(go.Bar(x=decomp["year"], y=decomp["avg_actual"],
                          name="Actual average price", marker_color="#FFB300"))
    fig3.add_trace(go.Scatter(x=decomp["year"], y=decomp["cf_world_only"],
                              name="If only world gold changed", line=dict(color="#43A047")))
    fig3.add_trace(go.Scatter(x=decomp["year"], y=decomp["cf_fx_only"],
                              name="If only FX rate changed", line=dict(color="#1E88E5", dash="dash")))
    fig3.update_layout(yaxis_title="NPR per tola (annual average)", barmode="overlay",
                       legend=dict(orientation="h"))
    st.plotly_chart(fig3, use_container_width=True)

    st.markdown(
        "> **How to read:** The gap between 'world gold only' and 'FX only' lines "
        "shows whether USD gold prices or rupee depreciation explained more of each year's rise. "
        "The gap above 'world gold only' and the actual bar is the duty + premium effect."
    )

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 4 — AI AGENT
# ═══════════════════════════════════════════════════════════════════════════════
with tab4:
    st.header("🤖 Ask the agent")
    st.markdown(
        "The agent answers questions about the data using fixed Python tools. "
        "It **never invents numbers** — every answer comes from the database."
    )

    # import the agent module (defined in agent.py)
    try:
        import agent as ag
        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not api_key:
            # also try Streamlit secrets
            try:
                api_key = st.secrets["OPENROUTER_API_KEY"]
            except Exception:
                api_key = ""

        if not api_key:
            st.warning(
                "No OPENROUTER_API_KEY found. "
                "Add it to `.streamlit/secrets.toml` as `OPENROUTER_API_KEY = 'your-key'` "
                "or set it as an environment variable."
            )
        else:
            question = st.text_input(
                "Ask a question:",
                placeholder="e.g. What was the premium on 2024-11-25?",
            )
            if st.button("Ask") and question:
                with st.spinner("Thinking…"):
                    answer = ag.ask(question, api_key)
                st.markdown(f"**Answer:** {answer}")
    except ImportError:
        st.info("agent.py not found — the AI agent tab is disabled.")
