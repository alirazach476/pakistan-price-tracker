import pandas as pd
import streamlit as st

from pipeline import metrics

from .. import charts, data, ui

LATE = "The monthly data ends before this period. Choose a longer one."


def this_year(f, weekly, names, info):
    table, basket = metrics.wide(weekly), f.basket()
    months = metrics.month_means(table)
    rate = metrics.change(metrics.index(months)).dropna() if len(months) > 1 else pd.Series(dtype=float)
    first, last = weekly.date.min(), weekly.date.max()
    left, right = st.columns(2)
    with left:
        ui.chart("mom_now", "Monthly food inflation",
                 charts.bars(rate.set_axis(rate.index.strftime("%b %Y")), "+.1f", suffix="%", signed=True) if len(rate) else None,
                 f"{f.place}. Change in average price from the month before; part months are left out.",
                 rate.rename("change_pct"), "Needs two full months.")
    with right:
        parts = metrics.contributions(weekly[weekly.item_key.isin(basket.attrs.get("items", []))], info.category.to_dict(), first, last)
        ui.chart("parts", "What moved the basket", charts.waterfall(parts, "Basket", height=max(340, 27 * len(rate) + 30)) if len(parts) else None,
                 f"Percentage points each category added, {first:%d %b} to {last:%d %b %Y}. Dearer items weigh more here.",
                 parts.rename("points"), "Needs two different weeks.")
    if len(basket) > 1:
        cost = basket.mean(axis=1)
        shown = pd.DataFrame({"Basket": cost, "4-week average": cost.rolling(4).mean()})
        ui.chart("rolling", "Cost of the food basket", charts.lines(shown, number=",.0f"),
                 f"{f.place}: {len(basket.attrs['items'])} items, one unit of each.", shown)
    grid = metrics.change(table.asfreq("7D")).iloc[1:].rename(columns=names).T
    if grid.shape[1]:
        grid = grid.loc[grid.abs().max(axis=1).sort_values(ascending=False).index]
        ui.chart("calendar", "Weekly change calendar",
                 charts.heatmap(grid.set_axis(grid.columns.strftime("%d %b"), axis=1), "+.1f", limit=10, text=False, label="%"),
                 "Each square is one week. Blank weeks had no release, or follow one that had none.", grid.T)


def long_run(f, table, index, where, names):
    monthly, yearly = metrics.change(index), metrics.change(index, 12)
    left, right = st.columns(2)
    with left:
        shown = f.crop(index)
        good = len(shown) > 1
        shown = shown / shown.iloc[0] * 100 if good else shown
        ui.chart("long_index", "Food price index",
                 charts.lines(shown.to_frame("Food"), unit=f"{shown.index[0]:%b %Y} = 100", base=100) if good else None,
                 f"WFP monthly prices, {where}. Starts once two-thirds of the items have prices.", shown.rename("index"), LATE)
    with right:
        shown = f.crop(yearly.dropna())
        ui.chart("yoy", "Year-on-year food inflation",
                 charts.lines(shown.to_frame("Change over 12 months"), unit="%", base=0) if len(shown) > 1 else None,
                 f"Compared with the same month a year earlier, {where}.", shown.rename("change_pct"), LATE)
    shown = f.crop(pd.DataFrame({"Month on month": monthly, "12-month rolling average": monthly.rolling(12).mean()}).dropna(how="all"))
    ui.chart("mom_long", "Month-on-month changes", charts.lines(shown, unit="%", base=0, height=280) if len(shown) > 1 else None,
             "The rolling average shows the underlying pace.", shown, LATE)
    by_item = metrics.change(table, 12).dropna(how="all")
    if len(by_item):
        last = by_item.index[-1]
        grid = f.crop(by_item[by_item.index.month == last.month]).rename(columns=names).T
        ui.chart("yoy_grid", "Yearly inflation by item",
                 charts.heatmap(grid.set_axis(grid.columns.year, axis=1), limit=60, label="%") if grid.shape[1] else None,
                 f"Each {last:%B} against the {last:%B} before.", grid.T, LATE)


def seasons(f, table, names):
    steps = f.crop(metrics.change(table)).rename(columns=names)
    every = steps.stack().dropna().rename("change_pct")
    left, right = st.columns(2)
    with left:
        far = int((every.abs() >= 40).sum())
        ui.chart("change_hist", "How large monthly changes are",
                 charts.histogram(every[every.abs() < 40], "Monthly change, %", 60) if len(every) > 5 else None,
                 "Every item and month." + (f" {far} changes of 40% or more are not drawn." if far else ""), every, LATE)
    with right:
        season = steps.groupby(steps.index.month).mean()
        season.index = [pd.Timestamp(2000, m, 1).strftime("%b") for m in season.index]
        ui.chart("season", "Average change by calendar month",
                 charts.heatmap(season.T, "+.1f", limit=6, label="%") if len(every) > 5 else None,
                 "The same month averaged over the years in the period. Few years means weak evidence.", season.T, LATE)


def official(f, table):
    cpi = data.cpi()
    if cpi.empty:
        ui.nothing("Run python -m pipeline.recent to download the official inflation figures.")
        return
    cpi = cpi.change_pct.asfreq("MS")
    both = pd.DataFrame({"Official inflation (all items)": cpi})
    if len(table):
        both["Essential food (this dashboard)"] = metrics.change(metrics.index(metrics.settled(table)), 12).reindex(cpi.index)
    shown = f.crop(both)
    if len(shown) < 2:
        shown = both.tail(36)
    a, b = st.columns(2)
    a.metric("Official inflation", f"{cpi.dropna().iloc[-1]:.1f}%", help="All items, change over 12 months.", border=True)
    b.metric("Month", f"{cpi.dropna().index[-1]:%B %Y}", border=True)
    ui.chart("cpi", "Official inflation and essential food", charts.lines(shown, unit="%", base=0, height=380),
             "Official: World Bank Global Economic Monitor, consumer price index for all goods and services. "
             "Food: this dashboard's own equal-weight index, so the two measure different things.", shown)


def render(f):
    ui.head("Inflation analytics",
            "How fast essential food prices change. Every item counts equally, so this is not the official CPI.")
    names, info = data.names(), data.items()
    weekly = f.official(data.weekly(), food=True)
    source, where = f.monthly(food=True, period=False)
    recent, longer, spread, cpi = st.tabs(["This year", "Month and year", "Seasons and spread", "Official inflation"])
    with recent:
        if weekly.empty:
            ui.nothing("No weekly food prices match these filters.")
        else:
            this_year(f, weekly, names, info)
    table = metrics.wide(source).asfreq("MS") if len(source) else pd.DataFrame()
    for tab, draw in ((longer, lambda: long_run(f, table, metrics.index(metrics.settled(table)), where, names)),
                      (spread, lambda: seasons(f, table, names))):
        with tab:
            if table.empty:
                ui.nothing("There is no long history for the chosen items.")
            else:
                draw()
    with cpi:
        official(f, table)
