"""
src/agent.py
------------
Minimal AI agent that answers questions over gold.db using fixed SQL tools.

Design rules (easy to explain in an interview):
  - Uses a free OpenRouter model (no paid API required).
  - Never invents numbers: every value comes directly from gold.db via Python tools.
  - Shows a friendly message if the free daily rate limit is reached.
"""

import json
import os
import sqlite3

from openai import OpenAI, OpenAIError

from src import load_env

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "db", "gold.db")

# OpenRouter auto-router for free models with tool-calling support (zero cost)
MODEL = "openrouter/free"

SYSTEM_PROMPT = (
    "You are a data assistant for the Nepal Gold Price project. "
    "Answer questions ONLY using the provided database tools. "
    "Never guess or invent numbers. Keep answers concise (1-2 sentences)."
)


def _query_one(sql, params=()):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_premium_on_date(date: str) -> dict:
    """Return actual price, fair price, and premium for YYYY-MM-DD."""
    row = _query_one(
        "SELECT date, actual_npr, fair_npr, premium, duty_kind, duty_value "
        "FROM analysis WHERE date = ?",
        (date,),
    )
    if not row:
        return {"error": f"No data found for {date}."}
    if row["premium"] is not None:
        row["premium_pct"] = round(row["premium"] * 100, 2)
    return row


def get_avg_premium_for_year(year: int) -> dict:
    """Return average premium percentage for a calendar year."""
    row = _query_one(
        "SELECT AVG(premium) AS avg_premium, COUNT(*) AS days "
        "FROM analysis WHERE substr(date, 1, 4) = ? AND premium IS NOT NULL",
        (str(year),),
    )
    if not row or row["days"] == 0:
        return {"error": f"No data found for {year}."}
    return {
        "year": int(year),
        "days": int(row["days"]),
        "avg_premium_pct": round(row["avg_premium"] * 100, 2),
    }


def get_duty_on_date(date: str) -> dict:
    """Return the customs duty rule in force on or before YYYY-MM-DD."""
    row = _query_one(
        "SELECT effective_date, kind, value, note FROM policy_changes "
        "WHERE item = 'customs_duty' AND effective_date <= ? "
        "ORDER BY effective_date DESC LIMIT 1",
        (date,),
    )
    return row or {"error": f"No duty rule found on or before {date}."}


def get_latest_price() -> dict:
    """Return the most recent analysed trading day."""
    row = _query_one(
        "SELECT date, actual_npr, fair_npr, premium, world_usd_oz, usd_sell "
        "FROM analysis WHERE premium IS NOT NULL ORDER BY date DESC LIMIT 1"
    )
    if not row:
        return {"error": "No analysis data found."}
    row["premium_pct"] = round(row["premium"] * 100, 2)
    return row


TOOLS = {
    "get_premium_on_date": get_premium_on_date,
    "get_avg_premium_for_year": get_avg_premium_for_year,
    "get_duty_on_date": get_duty_on_date,
    "get_latest_price": get_latest_price,
}

TOOL_DEFS = [
    {
        "type": "function",
        "function": {
            "name": "get_premium_on_date",
            "description": "Get actual NPR price, fair NPR price, and premium for a specific date.",
            "parameters": {
                "type": "object",
                "properties": {"date": {"type": "string", "description": "Date as YYYY-MM-DD"}},
                "required": ["date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_avg_premium_for_year",
            "description": "Get average gold price premium percentage for a calendar year.",
            "parameters": {
                "type": "object",
                "properties": {"year": {"type": "integer", "description": "Calendar year, e.g. 2024"}},
                "required": ["year"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_duty_on_date",
            "description": "Get the Nepal customs duty on gold in force on a given date.",
            "parameters": {
                "type": "object",
                "properties": {"date": {"type": "string", "description": "Date as YYYY-MM-DD"}},
                "required": ["date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_latest_price",
            "description": "Get the most recent gold price, fair price, and premium in the database.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def _call_llm(client, messages, tools=None):
    """Wrap OpenRouter calls so free-tier rate limits return a clean string."""
    kwargs = {"model": MODEL, "messages": messages}
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    try:
        return client.chat.completions.create(**kwargs), None
    except OpenAIError as e:
        err = str(e)
        if "429" in err or "rate limit" in err.lower():
            return None, (
                "The free OpenRouter model reached its rate limit. "
                "Please try again later."
            )
        return None, f"Agent error: {err}"


def ask(question: str, api_key: str = "") -> str:
    """Answer a user question by querying gold.db through fixed Python tools."""
    if not os.path.exists(DB_PATH):
        return "Database gold.db not found. Run src/build_db.py and src/analyse.py first."

    if not api_key:
        load_env(os.path.join(ROOT, ".env"))
        api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if not api_key:
        return "No OPENROUTER_API_KEY set. Add it to .env or your environment."

    client = OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    for _ in range(3):
        resp, err = _call_llm(client, messages, tools=TOOL_DEFS)
        if err:
            return err

        msg = resp.choices[0].message
        if not msg.tool_calls:
            return msg.content or "No answer returned."

        messages.append(msg)
        for tc in msg.tool_calls:
            fn = TOOLS.get(tc.function.name)
            try:
                args = json.loads(tc.function.arguments or "{}")
                result = fn(**args) if fn else {"error": f"Unknown tool: {tc.function.name}"}
            except (json.JSONDecodeError, TypeError) as e:
                result = {"error": f"Invalid tool arguments: {e}"}
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result),
            })

    final, err = _call_llm(client, messages)
    if err:
        return err
    return final.choices[0].message.content or "No answer returned."
