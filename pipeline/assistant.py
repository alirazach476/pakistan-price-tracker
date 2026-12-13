""""Ask your data": a question in English -> SQL from a language model -> answer (plan section 10).

    python -m pipeline.assistant "How much has sugar risen in Lahore since October?"

The model (on Groq) sees the table layout, the question and, to word the answer, the query
result. Put GROQ_API_KEY in .env or the shell. It can only read a copy of the official data
held in memory: one SELECT per question, no files, no network, at most 200 rows.
"""
import json
import os
import re
import sys
import threading
from pathlib import Path

import duckdb

from .analysis import WAREHOUSE

ROOT = Path(__file__).resolve().parents[1]
MODEL = "openai/gpt-oss-120b"  # override with GROQ_MODEL if Groq retires it
LIMIT = 200
SECONDS = 10

SCHEMA = """
Table prices: official Pakistani prices in rupees.
  date DATE
  item_key VARCHAR     one of: {items}
  item VARCHAR         readable name
  city VARCHAR         one of: {cities}
  source VARCHAR       'PBS weekly' ({pbs}) or 'WFP monthly' ({wfp})
  price_type VARCHAR   PBS has 'avg', 'min', 'max'; WFP has 'retail'
  price_rs DOUBLE      rupees per unit
  unit VARCHAR         kg, l, dozen or each
Table exchange_rates: monthly official averages ({fx}).
  date DATE (the 15th of the month), currency VARCHAR ('USD','GBP','EUR','CNY','SAR','AED'), rate_rs DOUBLE
"""

WRITE_SQL = """You write one DuckDB SELECT query that answers a question about Pakistani prices.
{schema}
Rules:
- Reply with only the SQL, no explanation. If these tables cannot answer the question, reply
  exactly: CANNOT: <short reason>
- Use source = 'PBS weekly' AND price_type = 'avg' unless the question needs years before 2026,
  then source = 'WFP monthly'. Never mix the two sources.
- Always AVG(price_rs): a city can list two products for one item, and a national price is the
  average over cities.
- "Latest" means the newest date in that source for that item. "Since <month>" means from the
  first date in that month to the latest date.
- For a change, return the start price, the end price and the percent change (0-100 scale).
- Name the columns clearly and round money to 2 decimals.
- A price "at" a date uses only that date's rows. Never average rows from different dates and
  present the result as one date's price. For any change, rise or fall, follow this pattern
  (add the item, city and source filters inside the first step):
    WITH s AS (SELECT date, AVG(price_rs) AS p FROM prices WHERE ... AND date >= DATE '2026-10-01'
               GROUP BY date)
    SELECT min(date) AS start_date, round(arg_min(p, date), 2) AS start_price,
           max(date) AS end_date, round(arg_max(p, date), 2) AS end_price,
           round((arg_max(p, date) / arg_min(p, date) - 1) * 100, 1) AS percent_change FROM s
  The question may say "risen" when the price fell; report what the data shows.
"""

EXPLAIN = """Answer the question in one or two plain sentences using only the query result. Give
rupee amounts as "Rs". Say which dates the figures are for if the result shows them. If the
result is empty, say the data has nothing for this. If the question assumes a rise and the price fell (or the reverse), say so. Do not claim that one price caused another."""


class Unanswerable(Exception):
    pass


def database(path=ROOT / WAREHOUSE, extra: dict | None = None) -> duckdb.DuckDBPyConnection:
    """An in-memory copy of the official data, with file and network access switched off."""
    con = duckdb.connect()
    con.execute(f"ATTACH '{Path(path).as_posix()}' AS w (READ_ONLY)")
    con.execute("""
        CREATE TABLE prices AS
        SELECT d.date, f.item_key, i.item_name AS item, c.city,
               CASE f.source_key WHEN 'pbs_spi' THEN 'PBS weekly' ELSE 'WFP monthly' END AS source,
               f.price_type, f.price AS price_rs, i.standard_unit AS unit
        FROM (SELECT date_key, item_key, city_key, source_key, price_type,
                     unit_price_per_kg_or_l AS price FROM w.gold.fact_price WHERE NOT is_suspicious
              UNION ALL
              SELECT date_key, fuel_key, city_key, source_key, price_type, price_per_unit
              FROM w.gold.fact_fuel_price WHERE NOT is_suspicious) f
        JOIN w.gold.dim_date d USING (date_key)
        JOIN w.gold.dim_city c USING (city_key)
        JOIN w.gold.dim_item i USING (item_key)
        WHERE f.source_key IN ('pbs_spi', 'wfp_hdx')""")
    con.execute("""
        CREATE TABLE exchange_rates AS
        SELECT d.date, f.currency, f.average_rate AS rate_rs
        FROM w.gold.fact_fx_rate f JOIN w.gold.dim_date d USING (date_key)
        WHERE f.source = 'worldbank_gem'""")
    con.execute("DETACH w")
    for name, table in (extra or {}).items():  # more tables, for the agents
        con.register("incoming", table)
        con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM incoming')
        con.unregister("incoming")
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


def schema(con) -> str:
    one = lambda sql: ", ".join(str(r[0]) for r in con.execute(sql).fetchall())
    span = lambda table, where="": "{} to {}".format(
        *con.execute(f"SELECT min(date), max(date) FROM {table} {where}").fetchall()[0])
    return SCHEMA.format(
        items=one("SELECT DISTINCT item_key FROM prices ORDER BY 1"),
        cities=one("SELECT DISTINCT city FROM prices ORDER BY 1"),
        pbs=span("prices", "WHERE source = 'PBS weekly'"),
        wfp=span("prices", "WHERE source = 'WFP monthly'"),
        fx=span("exchange_rates"))


def run_sql(con, sql: str) -> tuple[list, list]:
    """(column names, rows) for a single SELECT; anything else is refused."""
    statements = duckdb.extract_statements(sql)
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise ValueError("only one SELECT statement is allowed")
    cursor = con.cursor()
    timer = threading.Timer(SECONDS, cursor.interrupt)
    timer.start()
    try:
        cursor.execute(statements[0])
        rows = cursor.fetchmany(LIMIT)
        return [d[0] for d in cursor.description], rows
    finally:
        timer.cancel()


def extract_sql(reply: str) -> str:
    text = reply.strip()
    if text.upper().startswith("CANNOT"):
        raise Unanswerable(text.partition(":")[2].strip() or "the data cannot answer this")
    fenced = re.search(r"```(?:sql)?\s*(.+?)```", text, re.S | re.I)
    return (fenced[1] if fenced else text).strip().rstrip(";")


def query(question: str, llm, con) -> tuple[str, list, list]:
    """(sql, columns, rows). One retry, showing the model its error."""
    system = WRITE_SQL.format(schema=schema(con))
    request = question
    for attempt in (1, 2):
        sql = extract_sql(llm(system, request))
        try:
            return (sql, *run_sql(con, sql))
        except (ValueError, duckdb.Error) as error:
            if attempt == 2:
                raise Unanswerable(f"the query did not run: {error}") from error
            request = f"{question}\n\nThis query failed:\n{sql}\nError: {error}\nWrite a corrected query."


def ask(question: str, llm, con) -> dict:
    try:
        sql, columns, rows = query(question, llm, con)
    except Unanswerable as reason:
        return {"answer": f"I can't answer that from this data: {reason}", "sql": None,
                "columns": [], "rows": []}
    shown = json.dumps([dict(zip(columns, r)) for r in rows[:30]], default=str)
    answer = llm(EXPLAIN, f"Question: {question}\nSQL: {sql}\nResult ({len(rows)} rows): {shown}")
    return {"answer": answer.strip(), "sql": sql, "columns": columns, "rows": rows}


def api_key() -> str | None:
    """From the shell, or else from the .env file (never printed)."""
    if os.environ.get("GROQ_API_KEY"):
        return os.environ["GROQ_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "GROQ_API_KEY" and value.strip():
                return value.strip().strip("\"'")
    return None


def groq_llm(key: str):
    from langchain_groq import ChatGroq

    model = ChatGroq(model=os.environ.get("GROQ_MODEL", MODEL), api_key=key,
                     temperature=0, max_retries=5, timeout=60)
    return lambda system, user: model.invoke([("system", system), ("human", user)]).content


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    key = api_key()
    if not args or not key:
        print(__doc__)
        return 2
    result = ask(" ".join(args), groq_llm(key), database())
    # The model uses characters that the Windows console cannot encode by default.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(result["answer"])
    if result["sql"]:
        print("\n" + result["sql"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
