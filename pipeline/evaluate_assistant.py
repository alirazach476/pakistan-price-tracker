"""Share of the test questions the assistant answers correctly (eval/questions.json).

    python -m pipeline.evaluate_assistant

Correct means the model's query result contains every value in the first row of the reference
result (numbers within 0.5%). Writes eval/results.json.
"""
import json
import sys
import time

from . import assistant

QUESTIONS = assistant.ROOT / "eval" / "questions.json"


def same(expected, found) -> bool:
    if isinstance(expected, (int, float)):
        return isinstance(found, (int, float)) and abs(found - expected) <= max(0.05, abs(expected) * 0.005)
    return str(expected).strip().lower() == str(found).strip().lower().removesuffix(" 00:00:00")


def correct(expected_row, rows) -> bool:
    cells = [value for row in rows[:5] for value in row]
    return all(any(same(e, f) for f in cells) for e in expected_row)


def score(questions: list, llm, con, pause: float = 0) -> list:
    results = []
    for case in questions:
        expected = assistant.run_sql(con, case["sql"])[1][0]
        try:
            sql, _, rows = assistant.query(case["question"], llm, con)
            ok, error = correct(expected, rows), None
        except assistant.Unanswerable as reason:
            sql, ok, error = None, False, str(reason)
        results.append({"question": case["question"], "correct": ok, "sql": sql, "error": error,
                        "expected": [str(v) for v in expected]})
        time.sleep(pause)
    return results


def main() -> int:
    key = assistant.api_key()
    if not key:
        print("No GROQ_API_KEY in .env or the shell.")
        return 2
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    results = score(questions, assistant.groq_llm(key), assistant.database(), pause=3)
    right = sum(r["correct"] for r in results)
    (QUESTIONS.parent / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(f"{right} of {len(results)} correct ({right / len(results):.0%}) -> eval/results.json")
    for r in results:
        if not r["correct"]:
            print("  wrong:", r["question"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
