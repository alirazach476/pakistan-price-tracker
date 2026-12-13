import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "data/warehouse/prices.duckdb").exists(),
                                reason="needs the built warehouse")

from pipeline import assistant, evaluate_assistant  # noqa: E402


@pytest.fixture(scope="module")
def con():
    return assistant.database()


@pytest.mark.parametrize("sql", [
    "DROP TABLE prices",
    "DELETE FROM prices",
    "SELECT 1; DROP TABLE prices",
    "COPY prices TO 'out.csv'",
    "SET enable_external_access = true",
    "ATTACH 'other.db'",
])
def test_anything_but_one_select_is_refused(con, sql):
    with pytest.raises((ValueError, assistant.duckdb.Error)):
        assistant.run_sql(con, sql)


@pytest.mark.parametrize("sql", ["SELECT * FROM read_csv('README.md')", "SELECT * FROM 'mapping/dim_item.csv'"])
def test_a_select_cannot_read_files(con, sql):
    with pytest.raises(assistant.duckdb.Error):
        assistant.run_sql(con, sql)


def test_row_limit_and_only_official_sources(con):
    assert len(assistant.run_sql(con, "SELECT * FROM prices")[1]) == assistant.LIMIT
    sources = assistant.run_sql(con, "SELECT DISTINCT source FROM prices ORDER BY 1")[1]
    assert sources == [("PBS weekly",), ("WFP monthly",)]


def test_a_failed_query_is_retried_with_its_error(con):
    replies = iter(["SELECT nope FROM prices", "```sql\nSELECT 42 AS answer;\n```", "It is 42."])
    asked = []

    def llm(system, user):
        asked.append(user)
        return next(replies)

    result = assistant.ask("anything?", llm, con)
    assert result["rows"] == [(42,)] and result["answer"] == "It is 42."
    assert "nope" in asked[1] and "Error" in asked[1]


def test_the_model_can_say_it_cannot_answer(con):
    result = assistant.ask("Who will win?", lambda s, u: "CANNOT: not a price question", con)
    assert result["sql"] is None and "not a price question" in result["answer"]


def test_every_reference_query_gives_an_answer_and_scores(con):
    questions = json.loads(evaluate_assistant.QUESTIONS.read_text(encoding="utf-8"))
    assert 30 <= len(questions) <= 50
    by_question = {q["question"]: q["sql"] for q in questions}
    for question, sql in by_question.items():
        rows = assistant.run_sql(con, sql)[1]
        assert rows and rows[0][0] is not None, question
    perfect = evaluate_assistant.score(questions, lambda s, u: by_question[u], con)
    assert all(r["correct"] for r in perfect)
    wrong = evaluate_assistant.score(questions[:3], lambda s, u: "SELECT -1", con)
    assert not any(r["correct"] for r in wrong)
