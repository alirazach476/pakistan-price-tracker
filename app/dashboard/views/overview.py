import pandas as pd
import streamlit as st

from pipeline import metrics

from .. import charts, data, insights, ui

EMPTY = pd.Series(dtype=float)


def growth(total: pd.Series, what: str) -> str:
    if len(total) < 2:
        return ui.delta(None, "one collection day so far")
    return ui.delta((total.iloc[-1] / total.iloc[-2] - 1) * 100,
                    f"{total.iloc[-1] - total.iloc[-2]:+,.0f} {what} on {total.index[-1]:%d %b}", price=False)


def chip(change: float | None, after: str) -> tuple[str, str]:
    """(css class, words) for a change on the dark board; rising prices warm, falling ones green."""
    if change is None or pd.isna(change):
        return "", "no earlier figure"
    return ("up" if change > 0 else "down" if change < 0 else ""), f"{'▲' if change > 0 else '▼' if change < 0 else '■'} {change:+.1f}% {after}"


def board(f, food, basket):
    """The headline: what a basket costs now, how it has moved, and three figures that drive it."""
    cost = basket.mean(axis=1) if len(basket) else EMPTY
    months = metrics.month_means(metrics.wide(food)) if len(food) else pd.DataFrame()
    inflation = metrics.change(metrics.index(months)).dropna() if len(months) > 1 else EMPTY
    fuel = metrics.wide(f.official(data.weekly()[lambda p: p.item_key == "petrol"], what=False))
    rates = data.rates()["USD"].dropna()
    dollar = f.crop(rates)
    dollar = dollar if len(dollar) > 1 else rates.tail(2)

    def stat(label, value, state, note):
        return f'<div class="ppt-stat"><span>{label}</span><b>{value}</b><em class="{state}">{ui.text(note)}</em></div>'

    stats = []
    if "petrol" in fuel:
        stats.append(stat("⛽ Petrol, per litre", f"Rs {fuel['petrol'].iloc[-1]:,.1f}",
                          *chip(metrics.last_valid_change(fuel, 4).get("petrol"), "in 4 wks")))
    stats.append(stat(f"💵 US dollar, {dollar.index[-1]:%b %Y}", f"Rs {dollar.iloc[-1]:,.1f}",
                      *chip((dollar.iloc[-1] / dollar.iloc[-2] - 1) * 100, "on month")))
    if len(inflation):
        value = inflation.iloc[-1]
        stats.append(stat("📈 Food inflation, monthly", f"{value:+.1f}%", "", f"{inflation.index[-1]:%b %Y}, not the official CPI"))
    with st.container(key="board"):
        left, right = st.columns([1, 1.35], vertical_alignment="center")
        with left:
            if len(cost):
                state, words = chip(metrics.last_valid_change(cost.to_frame("c"), 4).get("c"), "vs 4 weeks earlier")
                headline = (f'<div class="ppt-lead">Average food basket, {ui.text(f.place)}</div>'
                            f'<div class="ppt-big">Rs {cost.iloc[-1]:,.0f}</div><span class="ppt-chip {state}">{ui.text(words)}</span>'
                            f'<div class="ppt-lead">One unit each of {len(basket.attrs["items"])} everyday foods. Not a household budget.</div>')
                when = f"Week of {cost.index[-1]:%d %b %Y}"
            else:
                headline, when = '<div class="ppt-lead">No basket for these filters.</div>', "Overview"
            st.html(f'<span class="ppt-eyebrow"><i></i>{when}</span>{headline}<div class="ppt-stats">{"".join(stats)}</div>')
        with right:
            if len(cost) > 2:
                st.plotly_chart(charts.board(cost, 340), theme=None, config={"displayModeBar": False}, key="plot_board",
                                alt="Food basket cost by week")


def ticker(table: pd.DataFrame):
    names, change = data.names(), metrics.last_valid_change(table, 4)
    parts = []
    for key in table:
        line = table[key].dropna()
        if line.empty:
            continue
        step = change.get(key)
        move = "" if step is None or pd.isna(step) else ui.delta(step)
        parts.append(f'<span>{ui.ICONS.get(key, "")} {ui.text(names[key])}<b>Rs {line.iloc[-1]:,.0f}</b>{move}</span>')
    if parts:
        st.html(f'<div class="ppt-ticker"><div>{"".join(parts)}{"".join(parts)}</div></div>')


def kpis(f, weekly, food):
    records = data.records()
    total = records.groupby("date").records.sum().cumsum()
    sources = records.groupby("source").date.min().value_counts().sort_index().cumsum()
    products = f.products(data.products())

    first = st.columns(4)
    with first[0]:
        if len(products):
            by_day = products.groupby("collected").size()
            by_day.index = pd.to_datetime(by_day.index)
            ui.kpi("products", "Products tracked", f"{len(products):,}", "", growth(by_day.cumsum(), "products"),
                   by_day.cumsum(), ":material/inventory_2:",
                   "Different shop products matching the filters. Estimated prices are not counted.")
        else:
            ui.kpi("products", "Essential items tracked", f"{weekly.item_key.nunique()}", "",
                   ui.delta(None, "official price list"), icon=":material/inventory_2:")
    with first[1]:
        if len(products):
            grocery = products[products.shop_type == "Grocery"]
            groups = grocery[grocery.category_group != "Uncategorised"].category_group.nunique()
            ui.kpi("groups", "Grocery categories", f"{groups}", "",
                   ui.delta(None, f"{len(grocery):,} products, {grocery.shop.nunique()} shops; no earlier count"),
                   icon=":material/category:",
                   about="Shops name categories differently, so they are grouped in mapping/grocery_groups.csv.")
        else:
            ui.kpi("groups", "Food categories", f"{food.category.nunique()}", "",
                   ui.delta(None, "official price list"), icon=":material/category:")
    with first[2]:
        ui.kpi("records", "Price records", f"{total.iloc[-1]:,.0f}", "", growth(total, "records"), total,
               ":material/database:", "All processed official and shop price records. Not changed by the filters.")
    with first[3]:
        ui.kpi("sources", "Data sources", f"{sources.iloc[-1]:,.0f}", "with data", growth(sources, "sources"), sources,
               ":material/hub:", "Official sources and shops with at least one record. Not changed by the filters.")


def trend(f, food):
    table = metrics.wide(food)
    if len(table) < 2:
        ui.chart("trend", "Food prices this period", None)
        return
    category = data.items().category
    lines = {g: metrics.index(table[[k for k in table if category[k] == g]]) for g in sorted(food.category.unique())}
    everything = pd.DataFrame({"All food": metrics.index(table), **lines})
    with ui.card("trend", "Food prices this period",
                 f"{f.place}, weekly. {table.index[0]:%d %b %Y} = 100; every item counts equally.", everything):
        picked = st.pills("Categories", list(lines), selection_mode="multi", key="overview_groups",
                          default=[g for g in ("Vegetables", "Staples") if g in lines], label_visibility="collapsed")
        ui.plot("trend", charts.lines(everything[["All food", *picked[:5]]], unit="Index", height=330, base=100))
        if len(picked) > 5:
            st.caption("Showing the first five categories.")


TILES = ["wheat_flour", "sugar", "cooking_oil", "chicken", "milk", "eggs", "tomatoes", "onions"]


def shares(f, food):
    """Three round charts: the basket, the shops and official inflation."""
    table, basket = metrics.wide(food), f.basket()
    first, second, third = st.columns(3)
    with first:
        parts = pd.Series(dtype=float)
        if len(table) and len(basket):
            items = [k for k in basket.attrs["items"] if k in table]
            parts = table[items].ffill().iloc[-1].groupby(data.items().category).sum()
        ui.chart("share_basket", "Where the basket money goes",
                 charts.donut(parts, f"Rs {parts.sum():,.0f}", prefix="Rs ") if len(parts) else None,
                 f"{f.place}, one unit of each item.", parts.rename("rupees"))
    products = f.products(data.products())
    with second:
        kinds = products.shop_type.value_counts() if len(products) else pd.Series(dtype=float)
        ui.chart("share_shops", "Products by type of shop",
                 charts.donut(kinds, f"{len(products):,}") if len(kinds) else None, "Shops read in December 2026.",
                 kinds.rename("products"), "No shop products to show.")
    with third:
        cpi = data.cpi()
        fig, note = None, "Run python -m pipeline.recent to download it."
        if len(cpi):
            line = cpi.change_pct.dropna()
            fig = charts.gauge(line.iloc[-1], max(30, line.tail(36).max() * 1.1), reference=line.iloc[-13] if len(line) > 13 else None,
                               height=300)
            note = f"All items, {line.index[-1]:%B %Y}, World Bank. The small figure compares with a year earlier."
        ui.chart("share_cpi", "Official inflation", fig, note, cpi.tail(36) if len(cpi) else None, "No official figure yet.")


def weeks_and_map(f, weekly):
    table = metrics.wide(weekly)
    left, right = st.columns([1.5, 1])
    with left:
        grid = pd.DataFrame()
        if len(table) > 2:
            grid = metrics.change(table.asfreq("7D")).iloc[1:].dropna(how="all").tail(12)
            grid = grid.set_axis(grid.index.strftime("%d %b"), axis=0).T.rename(index=data.names())
            grid = grid.loc[grid.abs().mean(axis=1).sort_values(ascending=False).index]
        ui.chart("weeks", "Last 12 weeks at a glance",
                 charts.heatmap(grid, "+.0f", limit=10, text=False, label="%", height=560) if grid.shape[1] else None,
                 f"{f.place}. Change on the week before: orange dearer, green cheaper.", grid)
    with right:
        basket = f.basket(place=False)
        fig, values = None, pd.Series(dtype=float)
        if len(basket):
            values = basket.iloc[-1]
            provinces = data.weekly().drop_duplicates("city").set_index("city").province
            fig = charts.pakistan_map(data.shapes(), values, values.groupby(provinces).mean(), ",.0f", "Rs ", height=520,
                                      chosen=f.city if f.city in values else None)
        ui.chart("map_home", "Food basket on the map", fig, "Darker is dearer. Boundaries are indicative only.",
                 values.rename("basket_rs"))


def render(f):
    st.session_state["_tone"] = 0
    weekly = f.official(data.weekly())
    food = weekly[~weekly.item_key.isin(data.FUEL)]
    board(f, food, f.basket())
    national = metrics.wide(weekly)
    if len(national):
        ticker(national)
    kpis(f, weekly, food)

    if len(national):
        ui.section("Everyday essentials", "Latest price and the change over 4 weeks.")
        ui.price_tiles(national, TILES, data.names(), data.items().unit)
    ui.section("Trends", "How prices have moved.")

    left, right = st.columns([1.9, 1])
    with left:
        trend(f, food)
    with right:
        step = insights.movers(metrics.wide(weekly))
        shown = pd.concat([step.head(5), step.tail(5)]) if len(step) > 10 else step
        ui.chart("movers", "Biggest movers in 4 weeks",
                 charts.bars(shown.rename(data.names()), "+.0f", suffix="%", signed=True, height=374) if len(step) else None,
                 f"{f.place}. Orange rose, green fell.", step.rename(data.names()).rename("change_pct"))

    ui.section("The big picture")
    shares(f, food)
    weeks_and_map(f, weekly)
    ui.section("Highlights")

    left, right = st.columns(2)
    with left, ui.card("highlights", "What stands out", "Worked out from the data by fixed rules."):
        for note in insights.build(f)[:6]:
            ui.insight(note["title"], note["body"], note["tone"])
        ui.link("insights", "All market insights")
    with right:
        everywhere = f.basket(place=False)
        now = everywhere.iloc[-1].sort_values(ascending=False) if len(everywhere) else EMPTY
        ui.chart("cities", "Food basket by city",
                 charts.bars(now, prefix="Rs ", highlight=f.city if f.city in now else None, height=440) if len(now) else None,
                 f"The same {len(everywhere.attrs['items'])} items, week of {everywhere.index[-1]:%d %b %Y}." if len(now) else "",
                 now.rename("basket_rs"))
