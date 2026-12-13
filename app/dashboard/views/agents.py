import pandas as pd
import streamlit as st

from pipeline import agents, assistant

from .. import data, ui

EXAMPLES = ["Which city has the cheapest tomatoes in the latest week?",
            "What would 10,000 bricks and 200 bags of cement cost in Lahore and in Faisalabad?",
            "How have Brent oil and the dollar rate changed over 12 months?"]
AUTO = "Choose for me"


def shown_step(number: int, step: dict):
    result = step["result"]
    what = "Queried the data" if step["tool"] == "query_data" else f"Costed a list for {step['args'].get('city', '')}"
    st.markdown(f"**Step {number}.** {what}")
    if step["tool"] == "query_data":
        st.code(step["args"].get("sql", ""), language="sql")
    if "error" in result:
        st.caption(f"It failed, so the agent tried again: {result['error']}")
    elif result["rows"]:
        st.dataframe(pd.DataFrame(result["rows"], columns=result["columns"]), hide_index=True)
    else:
        st.caption("No rows.")
    if result.get("not_costed"):
        st.caption("Not costed: " + "; ".join(result["not_costed"]))


def render(f):
    ui.head("AI agents", "Ask a question. An agent plans its steps, queries the official data and shows its work.")
    for column, agent in zip(st.columns(len(agents.AGENTS)), agents.AGENTS.values()):
        with column, ui.card(f"agent_{agent.key}", agent.name, agent.about):
            pass
    key = assistant.api_key()
    if not key:
        ui.nothing("Create a free key at console.groq.com, save it in a file named .env in the project folder as "
                   "GROQ_API_KEY=your-key, then reload.", "The agents are off")
        return
    st.caption("Official data only, no shop products. Your question and the query results are sent to Groq. Each question "
               "is answered on its own, and the page's filters do not apply. Check the steps before relying on an answer.")
    who = st.segmented_control("Agent", [AUTO, *agents.AGENTS], default=AUTO, required=True, key="agent_pick",
                               format_func=lambda k: agents.AGENTS[k].name if k in agents.AGENTS else k)
    picked = st.pills("Examples", EXAMPLES, key="agent_example", label_visibility="collapsed")
    with st.form("agent", border=False):
        question = st.text_input("Question", value=picked or "", max_chars=400,
                                 key=f"agent_question_{EXAMPLES.index(picked) if picked else 'own'}",
                                 placeholder="What do 2 tonnes of iron bars and a mason for 30 days cost in Karachi?")
        sent = st.form_submit_button("Run agent", type="primary", icon=":material/smart_toy:")
    history = st.session_state.setdefault("agent_history", [])
    if sent and question.strip():
        try:
            with st.spinner("The agent is working. This can take up to a minute on the free plan…"):
                result = agents.run(question, agents.groq_llm(key), data.agent_database(), None if who == AUTO else who)
            history.insert(0, {"question": question, **result})
            del history[5:]
        except Exception as error:  # a wrong key, the daily limit or no connection
            st.error(f"Groq could not answer ({type(error).__name__}). Check the key, the daily limit or the connection.")
    for number, entry in enumerate(history):
        with st.chat_message("user"):
            st.write(entry["question"].replace("$", "\\$"))
        with st.chat_message("assistant"):
            st.caption(f"{agents.AGENTS[entry['agent']].name} · {len(entry['steps'])} step(s)")
            st.markdown(entry["answer"].replace("$", "\\$"))
            if entry["steps"]:
                with st.expander("How it got there", expanded=False):
                    for n, step in enumerate(entry["steps"], 1):
                        shown_step(n, step)
