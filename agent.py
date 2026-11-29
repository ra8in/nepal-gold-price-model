"""
agent.py
--------
A minimal AI agent that answers questions about the Nepal gold price database.

Design rules (so it is easy to explain in an interview):
  - Only free OpenRouter models are used (no paid API needed).
  - The agent never guesses numbers. It calls a small set of Python "tools"
    that query the database and returns the raw result to the LLM.
  - If the daily free limit is hit, a friendly message is shown.

Tools available to the agent:
  1. get_premium_on_date(date)      → premium % and actual/fair price for one day
  2. get_avg_premium_for_year(year) → average premium for a calendar year
  3. get_duty_on_date(date)         → customs duty in force on a date
  4. get_latest_price()             → today's most recent price row

Usage (from app.py):
    import agent
    answer = agent.ask("What was the premium on 2024-11-25?", api_key)
"""

import json
import sqlite3
import pandas as pd
from openai import OpenAI  # the openai package works with OpenRouter too

DB = "gold.db"

# ── database tools ────────────────────────────────────────────────────────────

def _conn():
    return sqlite3.connect(DB)


def get_premium_on_date(date: str) -> dict:
    """Return actual price, fair price and premium for a given date (YYYY-MM-DD)."""
    with _conn() as conn:
        row = pd.read_sql(
            "SELECT date, actual_npr, fair_npr, premium, duty_kind, duty_value "
            "FROM analysis WHERE date = ?",
            conn, params=[date],
        )
    if row.empty:
        return {"error": f"No data for {date}"}
    r = row.iloc[0].to_dict()
    r["premium_pct"] = round(r["premium"] * 100, 2) if r["premium"] else None
    return r


def get_avg_premium_for_year(year: int) -> dict:
    """Return the average premium for a full calendar year."""
    with _conn() as conn:
        row = pd.read_sql(
            "SELECT AVG(premium) as avg_premium, COUNT(*) as days "
            "FROM analysis WHERE strftime('%Y', date) = ?",
            conn, params=[str(year)],
        )
    if row.empty or row.iloc[0]["days"] == 0:
        return {"error": f"No data for {year}"}
    r = row.iloc[0].to_dict()
    r["avg_premium_pct"] = round(r["avg_premium"] * 100, 2)
    r["year"] = year
    return r


def get_duty_on_date(date: str) -> dict:
    """Return the customs duty in force on a given date."""
    with _conn() as conn:
        rows = pd.read_sql(
            "SELECT effective_date, kind, value, note FROM policy_changes "
            "WHERE item='customs_duty' AND effective_date <= ? "
            "ORDER BY effective_date DESC LIMIT 1",
            conn, params=[date],
        )
    if rows.empty:
        return {"error": f"No duty data for or before {date}"}
    return rows.iloc[0].to_dict()


def get_latest_price() -> dict:
    """Return the most recent row in the analysis table."""
    with _conn() as conn:
        row = pd.read_sql(
            "SELECT date, actual_npr, fair_npr, premium, world_usd_oz, usd_sell "
            "FROM analysis WHERE premium IS NOT NULL ORDER BY date DESC LIMIT 1",
            conn,
        )
    if row.empty:
        return {"error": "No analysis data found"}
    r = row.iloc[0].to_dict()
    r["premium_pct"] = round(r["premium"] * 100, 2)
    return r


# map tool name → function
TOOLS = {
    "get_premium_on_date":      get_premium_on_date,
    "get_avg_premium_for_year": get_avg_premium_for_year,
    "get_duty_on_date":         get_duty_on_date,
    "get_latest_price":         get_latest_price,
}

# OpenAI-style tool definitions sent to the LLM
TOOL_DEFS = [
    {
        "type": "function",
        "function": {
            "name": "get_premium_on_date",
            "description": "Get the actual price, fair price and premium for a specific date.",
            "parameters": {
                "type": "object",
                "properties": {"date": {"type": "string", "description": "Date in YYYY-MM-DD format"}},
                "required": ["date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_avg_premium_for_year",
            "description": "Get the average premium percentage for a calendar year.",
            "parameters": {
                "type": "object",
                "properties": {"year": {"type": "integer", "description": "Calendar year e.g. 2024"}},
                "required": ["year"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_duty_on_date",
            "description": "Get the customs duty rate that was in force on a specific date.",
            "parameters": {
                "type": "object",
                "properties": {"date": {"type": "string", "description": "Date in YYYY-MM-DD format"}},
                "required": ["date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_latest_price",
            "description": "Get the most recent gold price, fair price and premium.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

SYSTEM_PROMPT = """You are a data assistant for the Nepal Gold Price project.
Answer questions only using the provided tools that query the database.
Never invent or guess numbers. If a tool returns an error, tell the user clearly.
Keep answers short and plain — one or two sentences."""


def ask(question: str, api_key: str) -> str:
    """Send a question to the agent and return its answer as a string."""
    client = OpenAI(
        api_key=api_key,
        base_url="https://openrouter.ai/api/v1",
    )

    messages = [
        {"role": "system",  "content": SYSTEM_PROMPT},
        {"role": "user",    "content": question},
    ]

    try:
        # first call: LLM decides which tool to call
        resp = client.chat.completions.create(
            model="mistralai/mistral-7b-instruct:free",  # free on OpenRouter
            messages=messages,
            tools=TOOL_DEFS,
            tool_choice="auto",
        )
    except Exception as e:
        err = str(e)
        # daily free limit message
        if "rate limit" in err.lower() or "429" in err:
            return (
                "The free model has reached its daily limit. "
                "Try again tomorrow, or add an OpenRouter paid key."
            )
        return f"Agent error: {err}"

    msg = resp.choices[0].message

    # if no tool call, return direct answer
    if not msg.tool_calls:
        return msg.content or "No answer returned."

    # second call: run the tool, send result back to LLM
    tool_call = msg.tool_calls[0]
    fn_name   = tool_call.function.name
    fn_args   = json.loads(tool_call.function.arguments)

    if fn_name not in TOOLS:
        return f"Unknown tool: {fn_name}"

    tool_result = TOOLS[fn_name](**fn_args)

    messages.append({"role": "assistant", "tool_calls": msg.tool_calls})  # type: ignore
    messages.append({
        "role": "tool",
        "tool_call_id": tool_call.id,
        "content": json.dumps(tool_result),
    })

    try:
        final = client.chat.completions.create(
            model="mistralai/mistral-7b-instruct:free",
            messages=messages,
        )
        return final.choices[0].message.content or "No answer."
    except Exception as e:
        return f"Agent error on final call: {e}"
