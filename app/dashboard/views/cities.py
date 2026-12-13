import pandas as pd
import streamlit as st

from pipeline import metrics

from .. import charts, data, ui

FIVE = ["Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad"]


def measure(f, weekly, names):
    """(values per city, title, number format, prefix, suffix) for the measure chosen."""
    info = data.items()
    with st.container(horizontal=True, vertical_alignment="bottom"):
        kind = st.segmented_control("Show", ["Basket cost", "Food price change", "One item"], default="Basket cost",
                                    required=True, key="city_measure")
        item = None
        if kind == "One item":
            item = st.selectbox("Item", sorted(weekly.item_key.unique(), key=names.get), format_func=names.get,
                                key="city_item", width=240)
    if kind == "One item":
        now = weekly[(weekly.item_key == item) & (weekly.date == weekly.date.max())].groupby("city").price.mean()
        return now, f"{names[item]}, Rs per {info.unit[item]}", ",.0f", "Rs ", ""
    if kind == "Food price change":
        change = {c: metrics.index(metrics.wide(part)).iloc[-1] - 100 for c, part in weekly.groupby("city")}
        return pd.Series(change), f"Food price change since {weekly.date.min():%d %b %Y}", "+.1f", "", "%"
    basket = f.basket(place=False)
    return basket.iloc[-1][sorted(weekly.city.unique())], f"Basket of {len(basket.attrs['items'])} items", ",.0f", "Rs ", ""


def on_map(f, weekly, provinces, names):
    values, title, number, prefix, suffix = measure(f, weekly, names)
    chosen = f.city if f.city in values else None
    ranked = values.sort_values(ascending=False)
    left, right = st.columns([1.35, 1])
    with left:
        regions = values.groupby(provinces).mean()
        ui.chart("map", title, charts.pakistan_map(data.shapes(), values, regions, number, prefix, suffix, chosen=chosen),
                 f"Week of {weekly.date.max():%d %b %Y}. Provinces show the average of their tracked cities. "
                 "Boundaries are indicative only (Natural Earth).", ranked.rename("value"))
    with right:
        ui.chart("city_rank", "Ranking", charts.bars(ranked, number, prefix, suffix, highlight=chosen, height=500),
                 title, ranked.rename("value"))
        a, b = st.columns(2)
        a.metric("Lowest", ranked.index[-1], f"{prefix}{ranked.iloc[-1]:{number}}{suffix}", delta_color="off", delta_arrow="off", border=True)
        b.metric("Highest", ranked.index[0], f"{prefix}{ranked.iloc[0]:{number}}{suffix}", delta_color="off", delta_arrow="off", border=True)


def relative(weekly, by: str) -> pd.DataFrame:
    """Latest price in each city against the average of all cities, in percent."""
    latest = weekly[weekly.date == weekly.date.max()]
    cube = latest.groupby(["item_key", "city"]).price.mean().unstack()
    gap = cube.div(cube.mean(axis=1), axis=0).sub(1).mul(100)
    return gap.groupby(data.items()[by]).mean() if by == "category" else gap.rename(index=data.names())


def compare(f, weekly, names):
    by = st.segmented_control("Rows", ["Items", "Categories"], default="Items", required=True, key="city_rows")
    grid = relative(weekly, "category" if by == "Categories" else "item")
    order = grid.mean().sort_values(ascending=False).index
    grid = grid[order]
    ui.chart("city_heat", "Where each item is dear or cheap", charts.heatmap(grid, "+.0f", limit=40, text=by == "Categories" or grid.shape[1] <= 17, label="%"),
             "Latest price against the average of all cities. Cities run from dearest to cheapest.", grid)
    items = relative(weekly, "item")
    spread = pd.DataFrame({"low": items.min(axis=1), "high": items.max(axis=1), "low_city": items.idxmin(axis=1),
                           "high_city": items.idxmax(axis=1)}).dropna()
    spread = spread.loc[(spread.high - spread.low).sort_values(ascending=False).index]
    ui.chart("city_range", "How far apart the cities are", charts.ranges(spread) if len(spread) else None,
             "Each item's cheapest and dearest city, latest week. Widest gap first.", spread)
    cities = st.multiselect("Cities to compare (up to 6)", sorted(weekly.city.unique()),
                            default=[c for c in FIVE if c in set(weekly.city)], max_selections=6, key="city_pick")
    if not cities:
        ui.nothing("Pick at least one city.")
        return
    shape = relative(weekly, "category").reindex(columns=cities[:3]).add(100).dropna()
    if len(shape) >= 3:
        ui.chart("city_radar", "Price shape by category", charts.radar(shape),
                 "100 is the average of all cities; further out is dearer. The first three chosen cities are drawn.", shape)
    left, right = st.columns([1.5, 1])
    basket = f.basket(place=False)
    with left:
        ui.chart("city_lines", "Food basket over time", charts.lines(basket[cities], number=",.0f", height=380),
                 f"The same {len(basket.attrs['items'])} items in every city, weekly.", basket[cities])
    with right:
        base = cities[0]
        latest = weekly[weekly.date == weekly.date.max()].groupby(["item_key", "city"]).price.mean().unstack()
        if len(cities) > 1:
            other = st.selectbox(f"Price gap with {base}", cities[1:], key="city_gap")
            gap = ((latest[other] / latest[base] - 1) * 100).dropna().rename(names).sort_values(ascending=False)
            shown = pd.concat([gap.head(6), gap.tail(6)]) if len(gap) > 12 else gap
            ui.chart("city_gaps", f"{other} compared with {base}", charts.bars(shown, "+.0f", suffix="%", signed=True, height=330),
                     f"Orange: dearer in {other}.", gap.rename("gap_pct"))
        else:
            ui.nothing("Pick a second city to see the price gaps.")


def render(f):
    ui.head("City comparison", "The same essentials in 17 cities, from the Pakistan Bureau of Statistics.")
    weekly = f.official(data.weekly(), place=False, food=True)
    if weekly.empty:
        ui.nothing("No official food prices match these filters.")
        return
    provinces = weekly.drop_duplicates("city").set_index("city").province
    if f.province in set(provinces):
        weekly = weekly[weekly.province == f.province]
        st.caption(f"Only cities in {f.province}, because that province is chosen.")
    names = data.names()
    first, second = st.tabs(["Map", "Compare cities"])
    with first:
        on_map(f, weekly, provinces, names)
    with second:
        compare(f, weekly, names)
