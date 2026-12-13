import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pipeline import analysis, metrics

from .. import charts, data, ui


def long_run(table, where, names):
    keys = sorted(table.columns, key=names.get)
    usual = [k for k in ("wheat_flour", "sugar", "cooking_oil") if k in keys] or keys[:3]
    chosen = st.multiselect("Items (up to 6)", keys, default=usual, format_func=names.get, max_selections=6, key="hist_items")
    shown = table[chosen].dropna(how="all").rename(columns=names)
    shared = shown.dropna()
    left, right = st.columns(2)
    with left:
        ui.chart("hist_rs", "Price", charts.lines(shown, height=360) if chosen else None, where[:1].upper() + where[1:] + ".", shown, "Pick an item.")
    with right:
        good = bool(chosen) and len(shared) > 1
        ui.chart("hist_index", "Growth from the same start",
                 charts.lines(shared / shared.iloc[0] * 100, unit=f"{shared.index[0]:%b %Y} = 100", height=360, base=100) if good else None,
                 "Starts at the first month all the chosen items have.", shared, "These items share no months.")
    grown = {}
    for key in table:
        line = table[key].dropna()
        years = (line.index[-1] - line.index[0]).days / 365.25 if len(line) else 0
        if years >= 1:
            grown[f"{names[key]} (from {line.index[0]:%Y})"] = ((line.iloc[-1] / line.iloc[0]) ** (1 / years) - 1) * 100
    grown = pd.Series(grown, dtype=float).sort_values(ascending=False)
    ui.chart("yearly_growth", "Average growth per year", charts.bars(grown, "+.1f", suffix="%", signed=True) if len(grown) else None,
             "From each item's first to last month in the period. Starting years differ.", grown.rename("pct_per_year"),
             "Choose at least a year.")


def seasonal(table, where, names):
    item = st.selectbox("Item", sorted(table.columns, key=names.get), format_func=names.get, key="hist_season")
    parts = metrics.decompose(table[item])
    if parts is None:
        ui.nothing("Splitting out a season needs at least three years of monthly prices.", "Period too short")
        return
    t = charts.tokens()
    filled = int(table[item].loc[parts.index[0]:parts.index[-1]].isna().sum())
    left, right = st.columns(2)
    with left:
        ui.chart("stl_trend", f"{names[item]}: price and underlying trend",
                 charts.lines(parts[["price", "trend"]].rename(columns=str.title), height=300),
                 f"{where}." + (f" {filled} missing months were filled in between neighbours." if filled else ""), parts)
    with right:
        last = parts.seasonal.tail(12).sort_index(key=lambda d: d.month)
        last = last.set_axis(last.index.strftime("%b"))
        fig = go.Figure(go.Bar(x=last.index, y=last, hovertemplate="%{x}: %{y:+.1f}%<extra></extra>",
                               marker=dict(color=[t["up"] if v > 0 else t["down"] for v in last], cornerradius=3)))
        ui.chart("stl_season", "Seasonal effect in the latest year", charts.style(fig, 300, unit="% from trend"),
                 "How far each month usually sits above or below the trend.", last.rename("pct_from_trend"))
    odd = parts.unexplained
    marks = odd[odd.abs() > 3 * odd.std()]
    fig = charts.lines(odd.to_frame("Left over"), unit="%", height=260, base=0)
    fig.add_scatter(x=marks.index, y=marks, mode="markers", name="Unusual month", hovertemplate="%{y:+.1f}%",
                    marker=dict(color=t["up"], size=9, line=dict(color=t["surface"], width=2)))
    fig.update_layout(showlegend=True)
    ui.chart("stl_rest", "What trend and season do not explain", fig,
             f"{len(marks)} months sit more than 3 standard deviations out.", odd.rename("pct"))


def render(f):
    ui.head("Historical trends", "Monthly prices back to 2004 from the World Food Programme, for five cities.")
    names = data.names()
    source, where = f.monthly()
    table = metrics.wide(source).asfreq("MS") if len(source) else pd.DataFrame()
    if len(table) < 2:
        ui.nothing(f"The monthly data ends in {data.monthly().date.max():%B %Y}. Choose a longer period or other items.")
        return
    paths, pattern, links = st.tabs(["Long run", "Seasonal pattern", "How items move together"])
    with paths:
        long_run(table, where, names)
    with pattern:
        seasonal(table, where, names)
    with links:
        change = analysis.log_change(table).rename(columns=names)
        rates = analysis.log_change(data.rates()[["USD"]].asfreq("MS")).rename(columns={"USD": "US dollar"})
        grid = change.join(rates).corr(min_periods=24).dropna(how="all").dropna(axis=1, how="all")
        ui.chart("corr", "Correlation of monthly changes",
                 charts.heatmap(grid, "+.2f", "", limit=0.8, label="r") if len(grid) > 1 else None,
                 "Orange pairs tend to rise and fall together; green pairs move in opposite directions.", grid,
                 "Needs at least 24 shared months.")
        ui.causation()
