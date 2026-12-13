import pandas as pd
import streamlit as st

from pipeline import analysis, metrics

from .. import charts, data, insights, ui


def trends(f, table, names):
    keys = sorted(table.columns, key=names.get)
    usual = [k for k in ("wheat_flour", "sugar", "tomatoes") if k in keys] or keys[:3]
    with st.container(horizontal=True, vertical_alignment="bottom"):
        chosen = st.multiselect("Items (up to 6)", keys, default=usual, format_func=names.get, max_selections=6,
                                key="food_items")
        step = st.segmented_control(
            "Averaged by", ["Week", "Month", "Long history"], default="Week", required=True, key="food_step",
            help="Official prices come out weekly, so there is no daily view. Long history is monthly, for five cities.")
        compare = st.toggle("Start all at 100", key="food_indexed", help="Compare growth instead of rupees.")
    where, shown = f.place, table
    if step == "Long history":
        source, where = f.monthly(food=True)
        shown = metrics.wide(source).asfreq("MS") if len(source) else pd.DataFrame()
    elif step == "Month":
        shown = metrics.month_means(table, 1)
    shown = shown[[k for k in chosen if k in shown]].dropna(how="all")
    if shown.empty:
        ui.chart("food_trend", "Price over time", None, empty="Pick at least one item that has data in this period.")
        return
    if compare:
        shown = shown / shown.bfill().iloc[0] * 100
    shown = shown.rename(columns=names)
    ui.chart("food_trend", "Price over time", charts.lines(shown, unit="Index" if compare else "Rs", height=400),
             f"{where}. Source: " + ("World Food Programme." if step == "Long history" else "Pakistan Bureau of Statistics."),
             shown)


def moving(f, table, names):
    weeks = st.segmented_control("Compare with", [1, 4, 12, 26], default=4, required=True, key="food_weeks",
                                 format_func=lambda w: "a week ago" if w == 1 else f"{w} weeks ago")
    step = insights.movers(table, weeks).rename(names)
    up, down = step[step > 0].head(10), step[step < 0].iloc[::-1].head(10)
    left, right = st.columns(2)
    with left:
        ui.chart("risers", "Largest increases", charts.bars(up, "+.1f", suffix="%", signed=True) if len(up) else None,
                 f.place, up.rename("change_pct"), "Nothing rose over this span.")
    with right:
        ui.chart("fallers", "Largest decreases", charts.bars(down, "+.1f", suffix="%", signed=True) if len(down) else None,
                 f.place, down.rename("change_pct"), "Nothing fell over this span.")
    left, right = st.columns(2)
    with left:
        swing = metrics.change(table.asfreq("7D")).std().dropna().sort_values(ascending=False).rename(names)
        ui.chart("volatility", "Price volatility", charts.bars(swing.head(15), ".1f", suffix="%") if len(swing) else None,
                 "Standard deviation of weekly changes. Higher means less predictable.", swing.rename("weekly_std_pct"))
    with right:
        found = analysis.alerts(table)
        with ui.card("jumps", "Unusual weekly changes", "More than 3 standard deviations from the item's previous 8 weeks.",
                     found):
            if found.empty:
                ui.nothing("No unusual changes in this period.")
            else:
                found = found.assign(item=found["item"].map(names)).sort_values("date", ascending=False)
                st.dataframe(found, hide_index=True, height=420, column_config={
                    "date": st.column_config.DateColumn("Week"), "item": "Item",
                    "change_pct": st.column_config.NumberColumn("Change", format="%+.1f%%"),
                    "z": st.column_config.NumberColumn("Strength", format="%+.1f", help="Standard deviations from normal")})


def rankings(f, weekly, table, names):
    info, latest = data.items(), table.iloc[-1].dropna().sort_values(ascending=False)
    latest = latest.rename({k: f"{names[k]} ({info.unit[k]})" for k in latest.index})
    left, right = st.columns(2)
    with left:
        ui.chart("dearest", "10 most expensive essentials", charts.bars(latest.head(10), prefix="Rs "),
                 f"{f.place}, week of {table.index[-1]:%d %b %Y}.", latest.rename("price_rs"))
    with right:
        low = latest[::-1].head(10)
        ui.chart("cheapest", "10 cheapest essentials", charts.bars(low, prefix="Rs "),
                 "Units differ, so compare items sold in the same unit.", low.rename("price_rs"))
    left, right = st.columns(2)
    with left:
        groups = weekly[(weekly.unit == "kg") & (weekly.date == weekly.date.max())].groupby("category").price.mean()
        groups = groups.sort_values(ascending=False)
        ui.chart("by_category", "Average price per kg by category", charts.bars(groups, prefix="Rs ") if len(groups) else None,
                 "Only items sold by the kg, latest week.", groups.rename("rs_per_kg"))
    with right:
        by_group = {g: metrics.index(table[[k for k in table if info.category[k] == g]]) for g in weekly.category.unique()}
        grown = pd.Series({g: line.iloc[-1] - 100 for g, line in by_group.items()}).sort_values(ascending=False)
        ui.chart("category_growth", "Change by category over the period", charts.bars(grown, "+.1f", suffix="%", signed=True),
                 f"{table.index[0]:%d %b} to {table.index[-1]:%d %b %Y}. Every item counts equally.", grown.rename("change_pct"))


def spreads(weekly, table, names):
    info = data.items()
    item = st.selectbox("Item", sorted(table.columns, key=names.get), format_func=names.get, key="food_spread")
    mine, label = weekly[weekly.item_key == item], f"Rs per {info.unit[item]}"
    left, right = st.columns(2)
    with left:
        violin = mine.date.nunique() > 8
        ui.chart("violin", f"{names[item]}: spread by city", charts.spread(mine, "city", "price", label, violin=violin),
                 "Each shape is one city's weekly prices; the inner box holds the middle half." if violin else
                 "Each box is one city's weekly prices.", mine[["date", "city", "price"]])
    with right:
        ui.chart("hist", f"{names[item]}: how often each price was seen", charts.histogram(mine.price, label, 30),
                 "Every city and week in the period.", mine[["date", "city", "price"]])
        change = metrics.change(table.asfreq("7D")).stack().dropna().rename("change").reset_index()
        if len(change):
            change["category"] = change.item_key.map(info.category)
            ui.chart("box", "Weekly changes by category", charts.spread(change, "category", "change", "Weekly change, %"),
                     "Boxes hold the middle half; dots are unusual weeks.", change)


def render(f):
    ui.head("Food price intelligence", "Official prices of essential foods, per kg, litre, dozen or loaf.")
    weekly = f.official(data.weekly(), food=True)
    if weekly.empty:
        ui.nothing("No official food prices match these filters.")
        return
    names, table = data.names(), metrics.wide(weekly)
    tabs = st.tabs(["Price wall", "Trends", "Movers and volatility", "Rankings and categories", "Distributions"])
    with tabs[0]:
        ui.section("Every essential at a glance", f"{f.place}. Latest price and the change over 4 weeks.")
        ui.price_tiles(table, sorted(table.columns, key=names.get), names, data.items().unit, prefix="wall")
    with tabs[1]:
        trends(f, table, names)
    with tabs[2]:
        moving(f, table, names)
    with tabs[3]:
        rankings(f, weekly, table, names)
    with tabs[4]:
        spreads(weekly, table, names)
