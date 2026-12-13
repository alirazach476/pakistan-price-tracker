import pandas as pd
import streamlit as st

from .. import data, items, ui

PAGE = 50
PICTURES = 24
SORTS = {"With photos first": ("product_name", True), "Name": ("product_name", True), "Price, low to high": ("price", True), "Price, high to low": ("price", False),
         "Price per kg or litre": ("unit_price", True), "Largest discount": ("discount_percentage", False)}
COLUMNS = {"picture": st.column_config.ImageColumn("Picture", width="small", help="The shop's photo where one is available, otherwise a drawing."),
           "product_name": st.column_config.TextColumn("Product", width="large"), "brand": "Brand",
           "shop": "Shop", "city": "City", "pack": "Pack", "price": st.column_config.NumberColumn("Price", format="Rs %,.0f"),
           "unit": st.column_config.TextColumn("Per kg or litre"),
           "discount_percentage": st.column_config.NumberColumn("Discount", format="%.0f%%"),
           "stock": "In stock", "category_group": "Category", "collected": "Read on",
           "product_url": st.column_config.LinkColumn("Page", display_text="Open")}


def tidy(table: pd.DataFrame) -> pd.DataFrame:
    """Columns worded for people."""
    pack = table.pack_size.map(lambda v: "" if pd.isna(v) else f"{v:g} ") + table.unit.fillna("")
    per = [f"Rs {p:,.0f} / {u}" if pd.notna(p) else "" for p, u in zip(table.unit_price, table.unit_label)]
    stock = table.availability.map({True: "Yes", False: "No"}).fillna("Not stated")
    picture = [items.shop_photo(r) or items.drawing(r) for r in table.itertuples()]
    return table.assign(brand=table.brand.fillna(""), pack=pack, unit=per, stock=stock, picture=picture)[list(COLUMNS)]


def officials(f):
    """Fuels, construction, world commodities and essentials as picture cards."""
    every = items.official()
    group = st.pills("Group", items.GROUPS, key="official_group", label_visibility="collapsed")
    words = f.q.lower().split()
    chosen = [i for i in every if (not group or i["group"] == group) and all(w in i["name"].lower() for w in words)]
    if not chosen:
        ui.nothing("No fuel, material or essential matches. Clear the search box or pick another group.")
        return
    st.caption(f"{len(chosen)} items with official prices. Photos are illustrative, from Wikipedia. Press View details for "
               "the history and city prices.")
    items.cards(items.official_entries(chosen), "official")


def render(f):
    ui.head("Product explorer", "Every product with its picture. Press View details to open its page.")
    shop, other = st.tabs(["Shop products", "Fuels, materials and essentials"])
    with other:
        officials(f)
    with shop:
        shop_products(f)


def shop_products(f):
    if not ui.shops_only():
        return
    everything = data.products()
    found = f.products(everything)
    if found.empty:
        ui.nothing("No products match. Try fewer words, or reset the filters.")
        return
    with st.container(horizontal=True, vertical_alignment="bottom"):
        view = st.segmented_control("Show as", ["Pictures", "Table"], default="Pictures", required=True, key="explore_view")
        sort = st.selectbox("Sort by", list(SORTS), key="explore_sort", width=220)
        with_match = st.toggle("Sold by more than one shop", key="explore_match")
        st.space("stretch")
    if with_match:
        found = found[found.match_id.isin(data.matches().match_id)]
        if found.empty:
            ui.nothing("None of these products were found in a second shop.")
            return
    column, up = SORTS[sort]
    # Names that start with a symbol or a number come after the ordinary ones.
    order = (lambda s: s.str.lower().where(s.str.match(r"[A-Za-z]"), "~" + s)) if column == "product_name" else None
    found = found.sort_values(column, ascending=up, na_position="last", kind="stable", key=order)
    if sort == "With photos first":
        found = found.iloc[(~items.has_photo(found)).to_numpy().argsort(kind="stable")]
    size = PICTURES if view == "Pictures" else PAGE
    pages = -(-len(found) // size)
    # A new search or filter starts again at page 1 with nothing selected.
    mark = f"{abs(hash((tuple(f.active()), sort, with_match, view)))}"
    with ui.card("products", f"{len(found):,} products",
                 "Press View details, or select a row in the table. Photos are the shops' own, where one is available.",
                 found.drop(columns=["match_id", "platform", "access"])):
        slot = st.container()
        page = st.pagination(pages, key=f"page_{mark}") if pages > 1 else 1
        part = found.iloc[(page - 1) * size: page * size]
        if view == "Table":
            with slot:
                chosen = st.dataframe(tidy(part), hide_index=True, height=min(420, 36 * len(part) + 40), column_config=COLUMNS,
                                      on_select="rerun", selection_mode="single-row", key=f"table_{mark}_{page}")
    if view == "Table":
        rows = chosen.selection.rows
        if rows and rows[0] < len(part):
            row = next(part.iloc[[rows[0]]].itertuples())
            if st.button(f"Open {row.product_name}", type="primary", icon=":material/open_in_new:", key="open_row"):
                ui.open_product(items.shop_id(row))
        return
    items.cards([(items.shop_id(r), items.shop_photo(r) or items.drawing(r), r.product_name, f"Rs {r.price:,.0f}",
                  f"{r.shop}" + (f" · Rs {r.unit_price:,.0f} / {r.unit_label}" if pd.notna(r.unit_price) else ""))
                 for r in part.itertuples()], "shop")
