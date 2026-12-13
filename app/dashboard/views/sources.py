import pandas as pd
import streamlit as st

from .. import charts, data, ui

OFFICIAL = {
    "pbs_spi": ("Weekly prices of 51 goods and services in 17 cities", "Weekly", 7, "Public statistics"),
    "wfp_hdx": ("Monthly food and fuel prices in five cities, from 2004", "Monthly", 31, "CC BY-IGO, via HDX"),
    "worldbank_gem": ("Monthly official exchange rates, from 2004", "Monthly", 31, "World Bank, credit required"),
    "forex": ("Open-market dollar, buy and sell", "Daily", 1, "Non-commercial use only"),
}


def official() -> pd.DataFrame:
    prices, records = data.prices(), data.records()
    last = {**prices.groupby("source").date.max().to_dict(), "worldbank_gem": data.rates().index.max()}
    if len(data.open_market()):
        last["forex"] = data.open_market().date.max()
    rows = []
    for key, (about, often, usual, licence) in OFFICIAL.items():
        if key not in last:
            continue
        days = (pd.Timestamp.now().normalize() - last[key]).days
        rows.append({"Source": data.SOURCES[key], "What": about, "Records": int(records[records.source == key].records.sum()),
                     "Released": often, "Latest price": last[key], "Days old": days, "State": ui.age(days, usual)[1], "Terms": licence})
    for name, what, often, usual, licence, table in (
            ("World Bank (inflation)", "Official inflation, all items, change over 12 months", "Monthly", 31, "World Bank, credit required", data.cpi()),
            ("Exchange API (daily)", "Daily market mid rates for six currencies, from August 2026", "Daily", 1, "CC0", data.daily_rates())):
        if len(table):
            newest = table.index.max()
            days = (pd.Timestamp.now().normalize() - newest).days
            rows.append({"Source": name, "What": what, "Records": len(table), "Released": often, "Latest price": newest,
                         "Days old": days, "State": ui.age(days, usual)[1], "Terms": licence})
    built, fossils = data.construction(), data.fossils().reset_index()
    for name, what, terms, table in (
            ("PBS (construction)", "Building materials and wages by city, latest month", "Public statistics, credit required", built),
            ("World Bank (Pink Sheet)", "World coal, crude oil and natural gas prices", "World Bank, credit required", fossils)):
        if len(table):
            newest = table.date.max()
            days = (pd.Timestamp.now().normalize() - newest).days
            rows.append({"Source": name, "What": what, "Records": len(table), "Released": "Monthly", "Latest price": newest,
                         "Days old": days, "State": ui.age(days, 31)[1], "Terms": terms})
    return pd.DataFrame(rows)


def render(f):
    ui.head("Data sources", "Where every number comes from, how recent it is, and what it may be used for.")
    table = official()
    with ui.card("official", "Official sources", "History, city comparison, inflation, fuel and currency pages use only these.", table):
        st.dataframe(table, hide_index=True, column_config={
            "What": st.column_config.TextColumn(width="large"), "Records": st.column_config.NumberColumn(format="%,d"),
            "Latest price": st.column_config.DateColumn()})
    if data.has_shops():
        products = data.products()
        shops = products.groupby(["shop", "shop_type", "access"]).agg(
            products=("product_id", "size"), median=("price", "median"), read=("collected", "max"),
            address=("product_url", lambda s: "https://" + s.dropna().iloc[0].split("/")[2] if s.notna().any() else None)).reset_index()
        shops["read"] = pd.to_datetime(shops.read)
        left, right = st.columns([1.5, 1])
        with left, ui.card("shops", f"{len(shops)} shops", "Each was read once. Shop prices are for private research and must not be published.", shops):
            st.dataframe(shops.sort_values("products", ascending=False), hide_index=True, height=470, column_config={
                "shop": "Shop", "shop_type": "Type", "products": st.column_config.NumberColumn("Products", format="%,d"),
                "median": st.column_config.NumberColumn("Median price", format="Rs %,.0f"), "read": st.column_config.DateColumn("Read on"),
                "access": st.column_config.TextColumn("How", help="“Saved by hand” pages were saved from a browser; those shops do not allow scraping."),
                "address": st.column_config.LinkColumn("Site", display_text="Open")})
        with right:
            kinds = products.shop_type.value_counts()
            ui.chart("kinds", "Products by type of shop", charts.bars(kinds, ",.0f", height=470), "", kinds.rename("products"))
        tree = products.groupby(["shop_type", "shop"]).size().rename("products").reset_index()
        ui.chart("shop_tree", "Every shop at a glance", charts.treemap(tree, "shop_type", "shop", "products", height=520),
                 "Tile size is the number of products. Click a group to zoom in.", tree)
    with ui.card("limits", "What this data cannot show"):
        st.markdown("""
- **No real retail price history or daily prices.** Shops were read once in December 2026. Charts marked **simulated** are made up, apart from the last price; they are not used in any total, insight or answer.
- **The food index is not official inflation.** Every item counts equally here. The official rate is on Inflation Analytics.
- **Matching is by name and pack size.** A pair marked “Check” may not be the same product.
- **Map averages are of tracked cities only.** They are not averages for a whole province.
- **Estimated prices are left out**, and so are the Rs 1 prices some shops show when they have none.
- **No product photos.** Pictures are drawn illustrations by category.
""")
