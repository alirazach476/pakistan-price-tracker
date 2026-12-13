import pandas as pd
import streamlit as st

from .. import charts, data, items, ui

TILES = (("Cement", ":material/inventory_2:"), ("Bricks, first class", ":material/grid_view:"),
         ("Iron bars, 1/2 in grade 40", ":material/straighten:"), ("Sand", ":material/landscape:"),
         ("Bajri (gravel)", ":material/terrain:"), ("Cement blocks 6x8x12 in", ":material/view_module:"),
         ("Enamel paint", ":material/format_paint:"), ("Mason", ":material/engineering:"))


def render(f):
    ui.head("Construction materials", "What it costs to build: cement, bricks, steel, sand, gravel, paint and wages by city.")
    table = data.construction()
    if table.empty:
        ui.nothing("Run `python -m pipeline.construction` to download the official prices.", "No construction prices yet")
        return
    month = table.date.max()
    table = table[table.date == month]
    urban = table[table.area == "Urban"]
    local = f.city in set(urban.city)
    st.caption(f"Pakistan Bureau of Statistics, {month:%B %Y}, urban centres. "
               + (f"Showing {f.city}." if local else "Averages across all cities that reported.")
               + " PBS publishes only the latest month, so there is no history yet.")

    for start in range(0, len(TILES), 4):
        for column, (item, icon) in zip(st.columns(4), TILES[start:start + 4]):
            rows = urban[urban["item"] == item]
            if rows.empty:
                continue
            here = rows[rows.city == f.city]
            value = here.price.mean() if len(here) else rows.price.mean()
            with column:
                ui.kpi(f"build_{start}_{item.split()[0].strip(',')}", item, f"Rs {value:,.0f}", f"per {rows.unit.iloc[0]}",
                       f'<span class="muted">Rs {rows.price.min():,.0f} to {rows.price.max():,.0f} in {rows.city.nunique()} cities'
                       + ("" if len(here) or not local else f"; no figure for {ui.text(f.city)}") + "</span>", icon=icon)
                if st.button("Photo and details", key=f"open_build_{start}_{rows['item'].iloc[0]}", type="tertiary",
                             icon=":material/open_in_new:"):
                    ui.open_product(f"o:{item}")

    items.brand_gallery("Cement")
    items.cement_seller()
    materials, wages, shops = st.tabs(["Materials by city", "Daily wages", "In online shops"])
    with materials:
        materials_list = list(urban[urban.group == "Material"]["item"].unique())
        item = st.selectbox("Material", materials_list, index=materials_list.index("Cement") if "Cement" in materials_list else 0,
                            key="build_item")
        rows = urban[urban["item"] == item]
        prices = rows.set_index("city").price.sort_values(ascending=False)
        unit = rows.unit.iloc[0]
        left, right = st.columns(2)
        with left:
            ui.chart("build_city", f"{item} by city",
                     charts.bars(prices, prefix="Rs ", highlight=f.city if f.city in prices else None,
                                 height=max(360, 24 * len(prices))), f"Per {unit}.", prices.rename("rs"))
        with right:
            shapes = data.shapes()
            provinces = data.weekly().drop_duplicates("city").set_index("city").province
            ui.chart("build_map", "On the map",
                     charts.pakistan_map(shapes, prices, prices.groupby(provinces).mean(), ",.0f", "Rs ", height=480,
                                         chosen=f.city if f.city in prices else None),
                     "Darker is dearer. Boundaries are indicative only.", prices.rename("rs"))
            both = table[table["item"] == item].groupby("area").price.agg(["mean", "min", "max", "count"]).round(0)
            with ui.card("build_area", "Urban and rural", f"Rs per {unit}; the two cover different centres.", both):
                st.dataframe(both.rename(columns={"mean": "Average", "min": "Lowest", "max": "Highest", "count": "Centres"}),
                             width="stretch")
    with wages:
        labour = urban[urban.group == "Labour"]
        daily = labour[labour.unit == "day"].groupby("item").price.mean().sort_values(ascending=False)
        left, right = st.columns(2)
        with left:
            ui.chart("build_wages", "Daily wage by trade",
                     charts.bars(daily, prefix="Rs ", height=360), "Urban average, Rs per day.", daily.rename("rs_per_day"))
        with right:
            trade = st.selectbox("Trade", list(labour["item"].unique()), key="build_trade")
            rows = labour[labour["item"] == trade]
            wage = rows.set_index("city").price.sort_values(ascending=False)
            ui.chart("build_wage_city", f"{trade} by city",
                     charts.bars(wage, prefix="Rs ", highlight=f.city if f.city in wage else None,
                                 height=max(360, 24 * len(wage))), f"Rs per {rows.unit.iloc[0]}.", wage.rename("rs"))
    with shops:
        if ui.shops_only():
            products = data.products()
            trades = products[products.shop_type.isin(["Construction", "Paint", "Sanitary", "Tools", "Electrical"])]
            count = trades.groupby("shop_type").size().sort_values(ascending=False)
            ui.chart("build_shops", "Building products listed by online shops",
                     charts.donut(count, center=f"{int(count.sum()):,}") if len(count) else None,
                     "Cement, paint, sanitary ware, tools and electrical fittings.", count.rename("products"))
            ui.link("products", "Search them in the Product Explorer")
