from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "data/warehouse/prices.duckdb").exists(),
                                reason="needs the built warehouse")

pytest.importorskip("langchain_core")
from langchain_core.messages import AIMessage  # noqa: E402

from pipeline import agents  # noqa: E402


@pytest.fixture(scope="module")
def con():
    db = agents.database()
    db.execute("DELETE FROM construction")
    db.execute("INSERT INTO construction VALUES (DATE '2026-11-01', 'Urban', 'Lahore', 'Cement', '50 kg bag', 'Material', 1500)")
    return db


def call(name, args, number=1):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{number}"}])


def scripted(*replies):
    queue, seen = list(replies), []

    def llm(messages, tools):
        seen.append((list(messages), tools))
        return queue.pop(0)

    llm.seen = seen
    return llm


def test_an_agent_uses_tools_then_answers(con):
    llm = scripted(AIMessage(content="building"),
                   call("cost_of", {"city": "lahore", "quantities": [{"item": "Cement", "quantity": 200, "counted_in": "bags"},
                                                                     {"item": "Gold", "quantity": 1}]}),
                   AIMessage(content="Rs 300,000"))
    result = agents.run("200 bags of cement in Lahore?", llm, con)
    assert result["agent"] == "building" and result["answer"] == "Rs 300,000"
    assert result["steps"][0]["result"]["total_rs"] == 300000
    assert result["steps"][0]["result"]["not_costed"] == ["Gold: no price in lahore, or no quantity"]
    assert "300000" in llm.seen[-1][0][-1]["content"]  # the model saw the result


def test_a_bad_query_is_reported_back(con):
    llm = scripted(call("query_data", {"sql": "DROP TABLE prices"}), AIMessage(content="sorry"))
    result = agents.run("?", llm, con, agent="prices")
    assert "error" in result["steps"][0]["result"]
    assert agents.query_data(con, "SELECT count(*) FROM prices")["rows"][0][0] > 0


def test_the_steps_are_limited(con):
    endless = [call("query_data", {"sql": "SELECT 1"}, n) for n in range(agents.MAX_STEPS + 1)]
    llm = scripted(*endless)
    result = agents.run("?", llm, con, agent="prices")
    assert len(result["steps"]) == agents.MAX_STEPS
    assert llm.seen[-1][1] is None  # the last call is made without tools


def test_agents_see_no_shop_data(con):
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    assert tables == {"prices", "exchange_rates", "construction", "world_fuels", "inflation"}


def test_bricks_are_priced_per_thousand(con):
    con.execute("INSERT INTO construction VALUES (DATE '2026-11-01', 'Urban', 'Lahore', 'Bricks', '1,000 bricks', 'Material', 20000)")
    good = agents.cost_of(con, "Lahore", [{"item": "Bricks", "quantity": 10000, "counted_in": "bricks"}])
    assert good["total_rs"] == 200000
    wrong = agents.cost_of(con, "Lahore", [{"item": "Bricks", "quantity": 10, "counted_in": "bags"}])
    assert wrong["total_rs"] == 0 and wrong["not_costed"] == ["Bricks: give the quantity in bricks"]
