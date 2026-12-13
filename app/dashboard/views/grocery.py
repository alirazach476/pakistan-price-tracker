import pandas as pd
import streamlit as st

from pipeline import catalogue, metrics, synthetic

from .. import charts, data, ui

SNAPSHOT = ("Shops were read once (8–9 December 2026 for groceries), so this page compares shops and cannot show trends. "
            "Online Cash & Carry's prices may be out of date.")


def same_products(products):
    """Products at least two of the shown shops sell, matched by name and pack size."""
    found = catalogue.matches(products)
    prices = products[products.match_id.notna()].sort_values("price").drop_duplicates(["match_id", "shop"])
    counts = prices.match_id.value_counts()
    prices = prices[prices.match_id.isin(counts[counts > 1].index)]
    return prices[~prices.match_id.isin(found[found.suspect].match_id)]


def across_shops(products):
    prices = same_products(products)
    if prices.empty:
        ui.nothing("No product is sold by two of these shops. Choose more shops or remove a filter.")
        return
    table = prices.pivot(index="match_id", columns="shop", values="price")
    low = table.min(axis=1)
    above = table.div(low, axis=0).sub(1).mul(100)
    lone = above.eq(0).sum(axis=1) == 1  # leave ties out of the count of cheapest shops
    wins = above[lone].eq(0).sum().sort_values(ascending=False)
    left, middle, right = st.columns([1, 1.2, 1.2])
    with left:
        ui.chart("share_wins", "Share of cheapest prices", charts.donut(wins, f"{int(lone.sum()):,}", height=260),
                 "Who is cheapest, as a share.", wins.rename("times_cheapest"))
    with middle:
        ui.chart("wins", "Cheapest shop, product by product", charts.bars(wins, ",.0f"),
                 f"{int(lone.sum()):,} products with one cheapest shop. Shops that share more products can win more.", wins.rename("times_cheapest"))
    with right:
        extra = above.mean().sort_values(ascending=False)
        ui.chart("above", "How far above the lowest price", charts.bars(extra, "+.1f", suffix="%"),
                 f"Average over the products each shop shares with another ({len(table):,} products).", extra.rename("pct_above_lowest"))
    shops = list(table.columns)
    if 1 < len(shops) <= 12:
        grid = pd.DataFrame({b: {a: ((table[a] / table[b] - 1) * 100).median() if a != b and table[[a, b]].dropna().shape[0] >= 5 else None
                                 for a in shops} for b in shops}, dtype=float)
        ui.chart("pairs", "Shop against shop", charts.heatmap(grid.round(), "+.0f", limit=25, label="%"),
                 "Typical (median) price of the row's shop against the column's, where both share at least 5 products.", grid)
    names = prices.drop_duplicates("match_id").set_index("match_id")
    out = table.assign(Product=names.product_name, gap=(table.max(axis=1) / low - 1) * 100)
    out["match"] = out.gap.gt(25).map({True: "Check", False: "Likely"})
    out = out.sort_values("gap", ascending=False)[["Product", "match", "gap", *shops]].reset_index(drop=True)
    with ui.card("same", "The same product in different shops", "Matched by name and pack size, so some pairs may differ in detail.", out):
        st.dataframe(out, hide_index=True, height=420, column_config={
            "Product": st.column_config.TextColumn(width="large"),
            "match": st.column_config.TextColumn("Match", help="“Check”: prices are more than 25% apart, so it may not be the same product."), "gap": st.column_config.NumberColumn("Gap", format="%.0f%%"),
            **{s: st.column_config.NumberColumn(s, format="Rs %,.0f") for s in shops}})


def top(products, count=10):
    left, right = st.columns(2)
    for column, key, title, part in ((left, "top", "10 most expensive products", products.nlargest(count, "price")),
                                     (right, "low", "10 cheapest products", products.nsmallest(count, "price"))):
        with column:
            ui.chart(f"{key}_products", title, charts.bars(part.set_index("product_name").price, prefix="Rs ", hover=list(part.shop)),
                     "Shelf price of one pack.", part[["product_name", "shop", "price"]])


def categories(products):
    counts = products.groupby(["category_group", "shop"]).size().rename("products").reset_index()
    left, right = st.columns([1.3, 1])
    with left:
        ui.chart("tree", "What the shops sell", charts.treemap(counts, "category_group", "shop", "products", height=460)
                 if counts.category_group.nunique() <= 40 else None,
                 "Tile size is the number of products.", counts, "Too many categories to draw. Choose a shop or shop type.")
    with right:
        middle = products.groupby("category_group").price.agg(["median", "size"])
        middle = middle[middle["size"] >= 5]["median"].sort_values(ascending=False).head(16)
        ui.chart("cat_price", "Typical price by category", charts.bars(middle, prefix="Rs ", height=460) if len(middle) else None,
                 "Median price of one pack, categories with at least 5 products.", middle.rename("median_rs"))
    top(products)
    common = products[(products.price > 0) & products.category_group.isin(products.category_group.value_counts().head(8).index)]
    capped = common[common.price <= common.price.quantile(0.95)]
    if len(capped) > 20:
        ui.chart("cat_box", "Price range by category", charts.spread(capped, "category_group", "price", "Rs per pack"),
                 "Eight largest categories. The dearest 5% of products are left out so the boxes stay readable.",
                 common[["category_group", "shop", "product_name", "price"]])


def packs(products):
    sized = products[products.unit_price.notna() & (products.unit_price > 0)]
    if sized.empty:
        ui.nothing("None of these products state a pack size in kg or litres.")
        return
    left, right = st.columns([1, 1.4])
    with left:
        group = st.selectbox("Category", sized.category_group.value_counts().index.tolist(), key="pack_group")
        unit = st.segmented_control("Per", ["kg", "litre"], default="kg", required=True, key="pack_unit")
    part = sized[(sized.category_group == group) & (sized.unit_label == unit)]
    with right:
        st.caption("Price per kg or litre lets you compare different packs fairly. It is worked out from the pack size in the product name.")
    if len(part) < 5:
        ui.nothing(f"Too few {group.lower()} products are sold by the {unit}.")
        return
    left, right = st.columns(2)
    with left:
        capped = part[part.unit_price <= part.unit_price.quantile(0.95)]
        ui.chart("pack_shop", f"{group}: price per {unit} by shop", charts.spread(capped, "shop", "unit_price", f"Rs per {unit}"),
                 "The dearest 5% are not drawn.", part[["product_name", "shop", "pack_size", "price", "unit_price"]])
    with right:
        edges, names = [0, .1, .25, .5, 1, 2, 5, 1e9], ["to 100 g/ml", "to 250 g/ml", "to 500 g/ml", f"to 1 {unit}", f"to 2 {unit}", f"to 5 {unit}", f"over 5 {unit}"]
        size = part.assign(size=pd.cut(part.pack_size, edges, labels=names)).groupby("size", observed=True).unit_price.agg(["median", "size"])
        size = size[size["size"] >= 3]["median"]
        ui.chart("pack_size", "Do bigger packs cost less?", charts.bars(size, prefix="Rs ") if len(size) else None,
                 f"Median price per {unit} by pack size. Products differ between sizes.", size.rename(f"median_rs_per_{unit}"))


def brands(products):
    known = products[products.brand.notna()]
    counts = known.brand.value_counts()
    if len(counts) < 2:
        ui.nothing("These shops do not name brands.")
        return
    left, right = st.columns(2)
    with left:
        lead = counts.head(12)
        ui.chart("brand_count", "Brands with the most products", charts.bars(lead, ",.0f"), "", lead.rename("products"))
    with right:
        group = st.selectbox("Compare brands within", known.category_group.value_counts().index.tolist(), key="brand_group")
        part = known[known.category_group == group]
        part = part[part.brand.isin(part.brand.value_counts().loc[lambda n: n >= 3].index)]
        by_unit = part[part.unit_price.notna()].unit_label.value_counts()
        if len(by_unit) and by_unit.iloc[0] >= 10:
            unit = by_unit.index[0]
            part, column, label = part[part.unit_label == unit], "unit_price", f"per {unit}"
        else:
            column, label = "price", "per pack"
        middle = part.groupby("brand")[column].median().sort_values(ascending=False)
        shown = pd.concat([middle.head(6), middle.tail(6)]) if len(middle) > 12 else middle
        ui.chart("brand_price", f"Typical price by brand, {label}", charts.bars(shown, prefix="Rs ") if len(shown) else None,
                 "Median. Dearest and cheapest six. Brands sell different things, so this is a rough guide.", middle.rename("median_rs"),
                 "No brand has three products here.")
    st.caption("Where a grocery shop does not name the brand, it is read from the start of the product name.")


def offers(products):
    cut = products[(products.discount_percentage > 0) & (products.discount_percentage < 100)]
    left, right = st.columns(2)
    with left:
        share = (products.discount_percentage.gt(0).groupby(products.shop).mean() * 100).sort_values(ascending=False)
        ui.chart("offer_share", "Products shown at a discount", charts.bars(share.head(15), ",.0f", suffix="%"),
                 "Share of each shop's products, by its own “original” price.", share.rename("pct_discounted"))
    with right:
        depth = cut.groupby("shop").discount_percentage.median().sort_values(ascending=False)
        ui.chart("offer_depth", "Typical discount", charts.bars(depth.head(15), ",.0f", suffix="%") if len(depth) else None,
                 "Median discount among discounted products. Original prices are the shops' claims and were not checked.", depth.rename("median_discount_pct"))
    stock = (products.availability.astype("boolean").groupby(products.shop).mean() * 100).dropna().astype(float).sort_values()
    ui.chart("stock", "Products in stock", charts.bars(stock.head(15), ",.0f", suffix="%") if len(stock) else None,
             "On the day each shop was read; lowest first. Some shops hide sold-out products, which shows here as 100%.", stock.rename("pct_in_stock"))


@st.cache_data(show_spinner=False, max_entries=8)
def simulated_trend(sample: pd.DataFrame, official: pd.DataFrame) -> pd.DataFrame:
    """Median simulated price of each shop's sampled products, first day = 100."""
    lines = {}
    for shop, part in sample.groupby("shop"):
        made = [synthetic.history(r.price, f"{r.platform}|{r.product_id}", r.collected,
                                  follow=official[r.item_key] if r.item_key in official else None) for r in part.itertuples()]
        table = pd.concat(made, axis=1).ffill().bfill()
        lines[shop] = (table / table.iloc[0]).median(axis=1) * 100
    return pd.DataFrame(lines).ffill().bfill()


def trends(products):
    st.warning("These lines are **made up** to show how daily collection would look. Each shop was read only once. "
               "Do not quote them or base a decision on them.", icon=":material/science:")
    priced = products[products.price > 0]
    largest = priced.shop.value_counts().head(6).index
    sample = priced[priced.shop.isin(largest)].sample(frac=1, random_state=1).groupby("shop").head(120)
    sample = sample[["shop", "platform", "product_id", "price", "collected", "item_key"]]
    lines = simulated_trend(sample, metrics.wide(data.weekly()))
    ui.chart("made_trend", "Simulated shop price index, last 180 days",
             charts.simulated(charts.lines(lines, unit="Index, first day = 100", base=100, height=400)),
             "Up to 120 products from each of the six largest shops shown.", lines.add_suffix(" (simulated)"))


def render(f):
    ui.head("Grocery price comparison", "What online shops charge, side by side.")
    if not ui.shops_only():
        return
    products = f.products(data.products())
    if not f.shop_type and not f.shop:
        products = products[products.shop_type == "Grocery"] if len(products) else products
        st.caption(SNAPSHOT + " Use More filters to compare pharmacies or other shop types.")
    else:
        st.caption("Each shop was read once in December 2026, so this page compares shops and cannot show trends.")
    if products.empty:
        ui.nothing("No products match these filters.")
        return
    tabs = st.tabs(["Same product, different shops", "Categories and rankings", "Pack sizes", "Brands", "Discounts and stock",
                    "Trends (simulated)"])
    for tab, draw in zip(tabs, (across_shops, categories, packs, brands, offers, trends)):
        with tab:
            draw(products)
