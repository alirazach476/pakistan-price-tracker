import html

import pandas as pd
import streamlit as st

from pipeline import analysis, assistant, metrics

from .. import charts, data, insights, ui

EXAMPLES = ["How much has sugar changed in Lahore since October 2026?", "Which city has the cheapest tomatoes in the latest week?",
            "What was the US dollar rate in January 2022?", "Which item's national price rose the most in 2026?"]


def report(f, notes) -> bytes:
    """A small stand-alone web page with the observations and the latest prices."""
    table = metrics.wide(f.official(data.weekly()))
    body = "".join(f"<h3>{html.escape(n['title'])}</h3><p>{html.escape(n['body'])}</p>" for n in notes)
    rows = ""
    if len(table):
        info, change = data.items(), metrics.last_valid_change(table, 4)
        for key, price in table.iloc[-1].dropna().items():
            move = "" if pd.isna(change.get(key)) else f"{change[key]:+.1f}%"
            rows += f"<tr><td>{html.escape(info['item'][key])}</td><td>{price:,.1f}</td><td>{info.unit[key]}</td><td>{move}</td></tr>"
    when = f", week of {table.index[-1]:%d %b %Y}" if len(table) else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Pakistan price report</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 16px;color:#0f1b2d}}
h1{{color:#0b8f68}}h3{{margin-bottom:0}}p{{margin-top:4px}}table{{border-collapse:collapse;width:100%}}
td,th{{text-align:left;padding:6px 8px;border-bottom:1px solid #e1e6ec}}</style>
<h1>Pakistan price report</h1><p>{html.escape(f.place)}{when}. Made {pd.Timestamp.now():%d %b %Y}.</p>{body}
<h2>Latest official prices</h2><table><tr><th>Item</th><th>Rs</th><th>Per</th><th>4-week change</th></tr>{rows}</table>
<p>Sources: Pakistan Bureau of Statistics, World Food Programme (HDX, CC BY-IGO), World Bank. Correlation does not prove cause.</p></html>""".encode("utf-8")


def ask():
    key = assistant.api_key()
    if not key:
        ui.nothing("Create a free key at console.groq.com, save it in a file named .env in the project folder as "
                   "GROQ_API_KEY=your-key, then reload.", "The assistant is off")
        return
    st.caption("Covers official prices and exchange rates, not shop products. Your question and the query result are sent "
               "to Groq. Check the query and table before relying on an answer.")
    picked = st.pills("Examples", EXAMPLES, key="ask_example", label_visibility="collapsed")
    with st.form("ask", border=False):
        question = st.text_input("Question", value=picked or "", max_chars=300, key=f"question_{EXAMPLES.index(picked) if picked else 'own'}",
                                 placeholder="How much has sugar risen in Lahore since October?")
        sent = st.form_submit_button("Ask", type="primary", icon=":material/send:")
    if sent and question.strip():
        try:
            with st.spinner("Writing and running a query…"):
                result = assistant.ask(question, assistant.groq_llm(key), data.assistant_database())
            st.session_state["answer"] = {"question": question, **result}
        except Exception as error:  # a wrong key, the daily limit or no connection
            st.session_state.pop("answer", None)
            st.error(f"Groq could not answer ({type(error).__name__}). Check the key, the daily limit or the connection.")
    if (result := st.session_state.get("answer")):
        with st.chat_message("user"):
            st.write(result["question"].replace("$", "\\$"))
        with st.chat_message("assistant"):
            st.write(result["answer"].replace("$", "\\$"))
            if result["sql"]:
                st.dataframe(pd.DataFrame(result["rows"], columns=result["columns"]), hide_index=True)
                with st.expander("Query used"):
                    st.code(result["sql"], language="sql")


def unusual(f):
    names = data.names()
    table = metrics.wide(f.official(data.weekly()))
    if len(table) < 8:
        ui.nothing("Needs at least 8 weeks of prices.")
        return
    with st.container(horizontal=True, vertical_alignment="bottom"):
        limit = st.slider("How unusual a weekly change must be (standard deviations)", 2.0, 6.0, 3.0, 0.5, key="odd_limit", width=360)
        found = analysis.alerts(table, limit=limit).sort_values("date", ascending=False)
        with_jump = list(dict.fromkeys(found["item"])) if len(found) else []
        item = st.selectbox("Item", with_jump + [k for k in table if k not in with_jump], format_func=names.get, key="odd_item", width=240)
    left, right = st.columns([1.5, 1])
    with left:
        t = charts.tokens()
        fig = charts.lines(table[[item]].rename(columns=names), height=360)
        marks = found[found["item"] == item] if len(found) else found
        if len(marks):
            when = pd.to_datetime(marks.date)
            fig.add_scatter(x=when, y=table[item].reindex(when), mode="markers", name="Unusual change", customdata=marks.change_pct,
                            marker=dict(color=t["up"], size=11, line=dict(color=t["surface"], width=2)),
                            hovertemplate="%{customdata:+.1f}% in a week")
        fig.update_layout(showlegend=len(marks) > 0)
        ui.chart("odd", f"{names[item]}: unusual weeks", fig, f.place, table[[item]])
    with right, ui.card("odd_table", f"{len(found)} unusual changes", "Compared with each item's previous 8 weeks.", found):
        if len(found):
            st.dataframe(found.assign(item=found["item"].map(names))[["date", "item", "change_pct"]], hide_index=True, height=340,
                         column_config={"date": st.column_config.DateColumn("Week"), "item": "Item",
                                        "change_pct": st.column_config.NumberColumn("Change", format="%+.1f%%")})
        else:
            ui.nothing("Nothing this unusual in the period.")


def render(f):
    ui.head("Market insights", "What stands out in the data, and a place to ask your own questions.")
    notes = insights.build(f)
    first, second, third, fourth = st.tabs(["What stands out", "Ask your data", "Unusual movements", "Written findings"])
    with first:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption(f"{f.place}. Worked out by fixed rules, not by a language model.")
            st.space("stretch")
            st.download_button("Download report", lambda: report(f, notes), "pakistan_price_report.html", "text/html",
                               icon=":material/description:", on_click="ignore", key="report")
        left, right = st.columns(2)
        for i, note in enumerate(notes):
            with (left, right)[i % 2], ui.card(f"note_{note['kind']}", ""):
                ui.insight(note["title"], note["body"], note["tone"])
    with second, ui.card("assistant", "Ask your data", "Type a question in plain English. The answer comes from a database query you can check."):
        ask()
    with third:
        unusual(f)
    with fourth, ui.card("findings", ""):
        path = data.ROOT / "analysis" / "findings.md"
        if path.exists():
            # The notebook link works in the file, not in the app.
            st.markdown(path.read_text(encoding="utf-8").replace("[price_analysis.ipynb](price_analysis.ipynb)", "`analysis/price_analysis.ipynb`"))
        else:
            ui.nothing("analysis/findings.md is missing.")
