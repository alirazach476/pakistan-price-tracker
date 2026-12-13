"""AI agents that plan their own steps: query the official data, check it, then answer.

    python -m pipeline.agents "What would 10,000 bricks and 200 bags of cement cost in Lahore?"

A router picks one of three agents. The agent calls tools as often as it needs (at most
MAX_STEPS), and every call is returned so it can be checked. The model (on Groq) sees the
question and the query results. It reads an in-memory copy of official data only, with the
same limits as pipeline.assistant: one SELECT per query, no files, no network. No shop data.
"""
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import assistant, construction, recent

MAX_STEPS = 6
ROWS = 30          # rows of a result shown to the model
CHARS = 3000       # and at most this much text, to stay inside Groq's free limits
# price unit -> (what a quantity is counted in, how many of those one price buys)
LOTS = {"1,000 bricks": ("bricks", 1000), "100 blocks": ("blocks", 100), "truck of 100 cft": ("cubic feet", 100),
        "50 kg bag": ("bags", 1), "tonne": ("tonnes", 1), "3.64 litre tin": ("tins", 1), "day": ("days", 1),
        "point": ("points", 1)}

TABLES = {
    "prices": "prices(date, item_key, item, city, source, price_type, price_rs, unit): official food and fuel prices. "
              "source 'PBS weekly' (2026, use price_type='avg') or 'WFP monthly' (from 2004); never mix them. "
              "Always AVG(price_rs) over products or cities.",
    "exchange_rates": "exchange_rates(date, currency, rate_rs): monthly average rupees for USD, GBP, EUR, CNY, SAR, AED.",
    "inflation": "inflation(date, change_pct): official inflation, all items, percent over 12 months, monthly.",
    "construction": "construction(date, area, city, item, unit, kind, price_rs): building materials and daily wages by "
                    "city, latest month only. area 'Urban' or 'Rural'; kind 'Material' or 'Labour'.",
    "world_fuels": "world_fuels(date, commodity, unit, kind, price_usd): international coal, crude oil and natural gas, "
                   "monthly, US dollars. Not Pakistani pump or depot prices.",
}
# columns whose values each agent is told, so that it can write exact filters
NAMES = {"prices": ["item_key", "city"], "construction": ["item", "city"], "world_fuels": ["commodity"]}


@dataclass(frozen=True)
class Agent:
    key: str
    name: str
    about: str
    tables: tuple
    extra: str = ""


AGENTS = {a.key: a for a in (
    Agent("prices", "Price analyst", "Food and fuel prices: changes, cities, cheapest and dearest.", ("prices",)),
    Agent("building", "Building cost agent", "Construction materials, daily wages and cost estimates.", ("construction",),
          "To cost a list of materials or work, always use cost_of with the actual quantities the user gave; never "
          "multiply prices yourself. Mention anything in not_costed. Never make up "
          "quantities, such as how much a house needs: if they were not given, ask for them."),
    Agent("economy", "Economy agent", "Dollar rate, inflation, world coal, oil and gas, and Pakistani fuel.",
          ("exchange_rates", "inflation", "world_fuels", "prices")),
)}

SYSTEM = """You are the {name} of the Pakistan Price Tracker. Work out the answer with your tools.
Tables you can query with DuckDB SQL:
{tables}
Rules:
- Every number in your answer must come from a tool result in this conversation. Never guess or recall one.
- If a query returns nothing or fails, look at the error or the values and try another. If the data cannot
  answer, say so.
- Say which dates, places and units (per kg, per bag) the figures are for. Write rupees as "Rs". Do not claim one price caused another.
- Answer in at most six short sentences or bullet points. {extra}"""

SQL_TOOL = {"type": "function", "function": {
    "name": "query_data", "description": "Run one DuckDB SELECT on your tables and see the rows.",
    "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}}
COST_TOOL = {"type": "function", "function": {
    "name": "cost_of", "description": "Cost a list of materials or work at a city's official urban prices.",
    "parameters": {"type": "object", "required": ["city", "quantities"], "properties": {
        "city": {"type": "string"},
        "quantities": {"type": "array", "items": {"type": "object", "required": ["item", "quantity", "counted_in"], "properties": {
            "item": {"type": "string", "description": "exact item name from the construction table"},
            "quantity": {"type": "number", "description": "the actual count, e.g. 10000 for 10,000 bricks"},
            "counted_in": {"type": "string", "enum": [c for c, _ in LOTS.values()],
                           "description": "what the quantity counts; sand and gravel in cubic feet"}}}}}}}}


def extra_tables(data: Path = assistant.ROOT / "data") -> dict:
    """The tables the plain assistant does not have. A missing file gives an empty table."""
    def read(file, columns):
        path = data / file
        table = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame(columns=columns)
        return table.assign(date=pd.to_datetime(table.date).dt.date)

    built = read(construction.BUILD_FILE, ["date", "area", "city", "item", "unit", "group", "price"])
    fossils = read(construction.FOSSIL_FILE, ["date", "commodity", "unit", "kind", "price"])
    return {"construction": built.rename(columns={"group": "kind", "price": "price_rs"}),
            "world_fuels": fossils.rename(columns={"price": "price_usd"}),
            "inflation": read(recent.CPI_FILE, ["date", "change_pct"])}


def database(path=assistant.ROOT / assistant.WAREHOUSE, data: Path = assistant.ROOT / "data"):
    return assistant.database(path, extra_tables(data))


def describe(con, agent: Agent) -> str:
    lines = []
    for table in agent.tables:
        lines.append("- " + TABLES[table])
        for column in NAMES.get(table, []):
            values = [str(r[0]) for r in con.cursor().execute(f"SELECT DISTINCT {column} FROM {table} ORDER BY 1").fetchall()]
            lines.append(f"  {column} values: {'; '.join(values)}")
        span = con.cursor().execute(f"SELECT min(date), max(date) FROM {table}").fetchone()
        lines.append(f"  dates: {span[0]} to {span[1]}")
    return "\n".join(lines)


def query_data(con, sql: str) -> dict:
    try:
        columns, rows = assistant.run_sql(con, sql.strip().rstrip(";"))
    except (ValueError, assistant.duckdb.Error) as error:
        return {"error": str(error)[:400]}
    return {"columns": columns, "rows": [list(r) for r in rows]}


def cost_of(con, city: str, quantities: list) -> dict:
    """Cost of actual quantities at the city's urban prices. Lot sizes and arithmetic are handled here, not by the model."""
    rows, problems, total = [], [], 0.0
    for wanted in quantities:
        item, quantity = str(wanted.get("item", "")), wanted.get("quantity")
        found = con.cursor().execute(
            "SELECT price_rs, unit FROM construction WHERE area = 'Urban' AND lower(city) = lower(?) AND lower(item) = lower(?) "
            "ORDER BY date DESC LIMIT 1", [city, item]).fetchone()
        if not found or not isinstance(quantity, (int, float)) or quantity <= 0:
            problems.append(f"{item}: no price in {city}, or no quantity")
            continue
        counted_in, lot = LOTS[found[1]]
        if wanted.get("counted_in") != counted_in:
            problems.append(f"{item}: give the quantity in {counted_in}")
            continue
        cost = found[0] * quantity / lot
        rows.append([item, quantity, counted_in, found[0], found[1], round(cost, 2)])
        total += cost
    return {"columns": ["item", "quantity", "counted_in", "price_rs", "price_is_per", "cost_rs"], "rows": rows,
            "total_rs": round(total, 2), "not_costed": problems}


def shown(result: dict) -> str:
    """A tool result as the model reads it."""
    if "rows" in result and len(result["rows"]) > ROWS:
        result = {**result, "rows": result["rows"][:ROWS], "note": f"first {ROWS} of {len(result['rows'])} rows"}
    return json.dumps(result, default=str)[:CHARS]


def route(question: str, llm) -> str:
    choices = "\n".join(f"{a.key}: {a.about}" for a in AGENTS.values())
    reply = llm([("system", f"Choose the agent for the question. Reply with one word only.\n{choices}"), ("human", question)], None)
    word = str(reply.content).strip().lower()
    return next((key for key in AGENTS if key in word), "prices")


def run(question: str, llm, con, agent: str | None = None) -> dict:
    """{'agent', 'answer', 'steps'}. `llm(messages, tools)` returns a LangChain AIMessage."""
    chosen = AGENTS[agent or route(question, llm)]
    tools = [SQL_TOOL] + ([COST_TOOL] if "construction" in chosen.tables else [])
    messages = [("system", SYSTEM.format(name=chosen.name, tables=describe(con, chosen), extra=chosen.extra)),
                ("human", question)]
    steps = []
    while True:
        reply = llm(messages, tools if len(steps) < MAX_STEPS else None)
        calls = getattr(reply, "tool_calls", None)
        if not calls or len(steps) >= MAX_STEPS:
            answer = str(reply.content).strip() or "I could not finish this within the step limit. Try a narrower question."
            return {"agent": chosen.key, "answer": answer, "steps": steps}
        messages.append(reply)
        for call in calls:
            arguments = call.get("args") or {}
            if call["name"] == "query_data":
                result = query_data(con, str(arguments.get("sql", "")))
            elif call["name"] == "cost_of":
                result = cost_of(con, str(arguments.get("city", "")), arguments.get("quantities") or [])
            else:
                result = {"error": f"there is no tool called {call['name']}"}
            steps.append({"tool": call["name"], "args": arguments, "result": result})
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": shown(result)})


def groq_llm(key: str):
    import os

    from langchain_groq import ChatGroq

    model = ChatGroq(model=os.environ.get("GROQ_MODEL", assistant.MODEL), api_key=key,
                     temperature=0, max_retries=5, timeout=60)

    def call(messages, tools):
        bound = model.bind_tools(tools) if tools else model
        try:
            return bound.invoke(messages)
        except Exception as error:  # the model sometimes writes a malformed tool call; ask once more
            if "tool_use_failed" not in str(error):
                raise
            return bound.invoke(messages)

    return call


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    key = assistant.api_key()
    if not args or not key:
        print(__doc__)
        return 2
    result = run(" ".join(args), groq_llm(key), database())
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"[{AGENTS[result['agent']].name}]\n{result['answer']}")
    for n, step in enumerate(result["steps"], 1):
        print(f"\nstep {n}: {step['tool']} {step['args']}\n  -> {shown(step['result'])[:300]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
