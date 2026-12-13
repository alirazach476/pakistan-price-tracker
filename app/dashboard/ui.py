"""Reusable interface pieces: page heads, cards, KPIs, badges and empty states."""
import html
from contextlib import contextmanager

import pandas as pd
import streamlit as st

from . import charts, data

PLOT = {"displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "zoomIn2d", "zoomOut2d"],
        "toImageButtonOptions": {"format": "png", "scale": 2}}

PAGES = {}  # address -> st.Page, filled by the shell so pages can link to each other
TONES = ("#0ea371", "#3b6fe0", "#8b5cf6", "#db4b82")  # card accents, in turn; decoration only, never a meaning
ICONS = {"wheat_flour": "🌾", "sugar": "🍬", "cooking_oil": "🛢️", "chicken": "🍗", "milk": "🥛", "eggs": "🥚", "tomatoes": "🍅",
         "onions": "🧅", "potatoes": "🥔", "garlic": "🧄", "rice_basmati": "🍚", "rice_irri": "🍚", "salt": "🧂", "bread": "🍞",
         "ghee": "🧈", "beef": "🥩", "tea": "🍵", "petrol": "⛽", "diesel": "🚚", "lpg": "🔥",
         "daal_masoor": "🫘", "daal_chana": "🫘", "daal_moong": "🫘", "daal_mash": "🫘"}


def open_product(pid: str):
    """Go to a product's own page."""
    st.session_state["product_id"] = pid
    if "product" in PAGES:
        st.switch_page(PAGES["product"])


def inject():
    """The style sheet, plus this theme's colours as CSS variables."""
    t = charts.tokens()
    border = "#22304a" if t is charts.DARK else "#e1e6ec"
    css = (data.ASSETS / "style.css").read_text(encoding="utf-8")
    st.html(f"<style>:root{{--ppt-surface:{t['surface']};--ppt-border:{border};--ppt-accent:{t['series'][0]};}}{css}</style>")


def text(value) -> str:
    return html.escape(str(value))


def head(title: str, about: str):
    st.session_state["_tone"] = 0
    st.html(f'<div class="ppt-hero"><div class="ppt-title">{text(title)}</div><div class="ppt-sub">{text(about)}</div></div>')


def _csv(table) -> bytes:
    if isinstance(table, pd.Series):
        table = table.rename(table.name or "value").to_frame()
    if not isinstance(table.index, pd.RangeIndex):
        table = table.reset_index()
    return table.to_csv(index=False).encode("utf-8-sig")


@contextmanager
def card(key: str, title: str, note: str = "", export=None):
    """A titled panel. `export` is the table behind it, offered as CSV."""
    with st.container(key=f"card_{key}", height="stretch"):
        heading = ((f'<div class="ppt-card-title">{text(title)}</div>' if title else "")
                   + (f'<div class="ppt-card-note">{text(note)}</div>' if note else ""))
        if export is not None and len(export):
            with st.container(horizontal=True, vertical_alignment="top", gap="small", wrap=False):
                st.html(heading)
                st.download_button("CSV", lambda: _csv(export), f"{key}.csv", "text/csv", key=f"csv_{key}",
                                   icon=":material/download:", type="tertiary", on_click="ignore",
                                   help="Download the data behind this panel")
        elif heading:
            st.html(heading)
        yield


def plot(key: str, fig):
    st.plotly_chart(fig, theme=None, config=PLOT, key=f"plot_{key}")


def link(address: str, label: str):
    if address in PAGES:
        st.page_link(PAGES[address], label=label, icon=":material/arrow_forward:")


def chart(key: str, title: str, fig, note: str = "", export=None, empty: str = "Nothing matches these filters."):
    with card(key, title, note, export if fig is not None else None):
        if fig is None:
            nothing(empty)
        else:
            st.plotly_chart(fig, theme=None, config=PLOT, key=f"plot_{key}", alt=title)


def nothing(why: str, title: str = "Nothing to show"):
    st.html(f'<div class="ppt-empty"><b>{text(title)}</b><span>{text(why)}</span></div>')


def delta(value: float | None, after: str = "", price: bool = True, number: str = "+.1f", suffix: str = "%") -> str:
    """A change with an arrow. Rising prices are orange and falling ones green; counts stay neutral."""
    if value is None or pd.isna(value):
        return f'<span class="muted">{text(after or "no earlier figure")}</span>'
    t = charts.tokens()
    arrow = "▲" if value > 0 else "▼" if value < 0 else "■"
    color = (t["up"] if value > 0 else t["down"] if value < 0 else t["muted"]) if price else t["series"][1]
    return (f'<span style="color:{color};font-weight:620">{arrow} {value:{number}}{suffix}</span>'
            f' <span class="muted">{text(after)}</span>')


def kpi(key: str, label: str, value: str, unit: str = "", foot: str = "", spark: pd.Series | None = None,
        icon: str = "", about: str = ""):
    tone = st.session_state.get("_tone", 0) % len(TONES)
    st.session_state["_tone"] = tone + 1
    with st.container(key=f"kpi_{key}", height="stretch"):
        st.markdown(f":gray[{icon}] :small[{label}]" if icon else f":small[{label}]", help=about or None)
        st.html(f'<div class="ppt-kpi-value tone-{tone}">{text(value)}<span class="ppt-kpi-unit">{text(unit)}</span></div>'
                f'<div class="ppt-kpi-foot">{foot}</div>')
        if spark is not None and spark.dropna().size > 1:
            st.plotly_chart(charts.sparkline(spark, TONES[tone]), theme=None, config={"displayModeBar": False}, key=f"spark_{key}",
                            alt=f"{label} over time")


def section(title: str, note: str = ""):
    st.html(f'<div class="ppt-section"><span>{text(title)}</span><small>{text(note)}</small></div>')


def price_tiles(table: pd.DataFrame, keys: list, names: dict, units: pd.Series, per_row: int = 4, prefix: str = "tile"):
    """A wall of small cards: latest price, change over 4 weeks and the line behind it."""
    keys = [k for k in keys if k in table and table[k].notna().any()]
    for start in range(0, len(keys), per_row):
        for column, key in zip(st.columns(per_row), keys[start:start + per_row]):
            line = table[key].dropna()
            step = (line.iloc[-1] / line.iloc[-5] - 1) * 100 if len(line) > 4 else None
            with column:
                kpi(f"{prefix}_{key}", f"{ICONS.get(key, '')} {names[key]}".strip(), f"Rs {line.iloc[-1]:,.0f}", f"per {units[key]}",
                    delta(step, "in 4 weeks"), line)
                if st.button("Details", key=f"open_{prefix}_{key}", type="tertiary", icon=":material/open_in_new:"):
                    open_product(f"o:{key}")


def insight(title: str, body: str, tone: str = "info"):
    t = charts.tokens()
    color = {"up": t["up"], "down": t["down"], "info": t["series"][1], "watch": t["series"][2]}[tone]
    st.html(f'<div class="ppt-insight" style="--tone:{color}"><b>{text(title)}</b><div>{text(body)}</div></div>')


def dot(state: str) -> str:
    """Status mark; always shown beside a word, never alone."""
    color = {"good": "#0aac23", "warn": "#fbb315", "bad": "#dc3c3d", "idle": "#8a97a8"}[state]
    return f'<span class="ppt-dot" style="background:{color}"></span>'


def age(days: int, usual: int) -> tuple[str, str]:
    """(state, word) for data that normally arrives every `usual` days."""
    if days <= usual * 2:
        return "good", "Up to date"
    return ("warn", "Getting old") if days <= usual * 4 else ("bad", "Old")


def causation():
    st.caption("These are correlations. Two prices moving together does not show that one causes the other.")


def shops_only() -> bool:
    """True when shop data can be shown; otherwise explains why not."""
    if data.has_shops():
        return True
    nothing("Shop prices are for private use, so they are left out of the public version."
            if data.PUBLIC else "Run `python -m pipeline.build_dataset` to create the shop files.", "No shop data here")
    return False
