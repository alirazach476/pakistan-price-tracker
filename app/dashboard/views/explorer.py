import pandas as pd
import streamlit as st

from pipeline import metrics, synthetic

from .. import charts, data, ui

PAGE = 50
SORTS = {"Name": ("product_name", True), "Price, low to high": ("price", True), "Price, high to low": ("price", False),
         "Price per kg or litre": ("unit_price", True), "Largest discount": ("discount_percentage", False)}
COLUMNS = {"picture": st.column_config.ImageColumn("Picture", width="small", help="Drawn illustration, not a product photo."),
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
    picture = [synthetic.picture(r.product_name, f"{r.category_group} {r.shop_type}", r.brand if isinstance(r.brand, str) else "")
               for r in table.itertuples()]
    return table.assign(brand=table.brand.fillna(""), pack=pack, unit=per, stock=stock, picture=picture)[list(COLUMNS)]


def detail(row, everything):
    names = data.names()
    with ui.card("picked", row.product_name, f"{row.shop} · read on {pd.Timestamp(row.collected):%d %b %Y}"):
        st.image(synthetic.picture(row.product_name, f"{row.category_group} {row.shop_type}", row.brand if isinstance(row.brand, str) else ""), width=140)
        a, b, c, d = st.columns(4)
        a.metric("Price", f"Rs {row.price:,.0f}")
        b.metric(f"Per {row.unit_label}" if pd.notna(row.unit_price) else "Per kg or litre", f"Rs {row.unit_price:,.0f}" if pd.notna(row.unit_price) else "Not stated")
        c.metric("Discount", f"{row.discount_percentage:.0f}%" if row.discount_percentage else "None")
        d.metric("In stock", {True: "Yes", False: "No"}.get(row.availability, "Not stated"))
        left, right = st.columns(2)
        with left:
            st.markdown("**The same product elsewhere**")
            same = everything[(everything.match_id == row.match_id) & everything.match_id.notna()] if row.match_id else everything.iloc[:0]
            same = same.sort_values("price").drop_duplicates("shop")
            if len(same) > 1:
                st.plotly_chart(charts.bars(same.set_index("shop").price, prefix="Rs ", highlight=row.shop), theme=None,
                                config=ui.PLOT, key="plot_same")
                st.caption("Matched by name and pack size; check the details before relying on it.")
            else:
                ui.nothing("No other shop was found selling it with the same name and pack size.", "Only found here")
        with right:
            st.markdown("**Price history**")
            official = data.weekly()
            follow = None
            if pd.notna(row.item_key) and row.item_key in names:
                follow = metrics.wide(official[official.item_key == row.item_key])[row.item_key]
            made = synthetic.history(row.price, f"{row.platform}|{row.product_id}", row.collected, follow=follow)
            st.plotly_chart(charts.simulated(charts.lines(made.to_frame("Simulated price"), height=230)), theme=None,
                            config=ui.PLOT, key="plot_history")
            st.caption("Made-up daily prices. Only the last one is real: the shop was read once.")
            st.download_button("Simulated history (CSV)", made.rename("simulated_price").to_csv(index_label="date"),
                               "simulated_history.csv", "text/csv", on_click="ignore", key="csv_made", type="tertiary")
            if follow is not None:
                line = follow.to_frame(names[row.item_key])
                st.markdown("**Real official price of the same essential**")
                st.plotly_chart(charts.lines(line, height=200), theme=None, config=ui.PLOT, key="plot_official")
                st.caption(f"National average per {data.items().unit[row.item_key]}, not this product's own price.")


def render(f):
    ui.head("Product explorer", "Every shop product, with its price and where else it is sold.")
    if not ui.shops_only():
        return
    everything = data.products()
    found = f.products(everything)
    if found.empty:
        ui.nothing("No products match. Try fewer words, or reset the filters.")
        return
    with st.container(horizontal=True, vertical_alignment="bottom"):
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
    pages = -(-len(found) // PAGE)
    # A new search or filter starts again at page 1 with nothing selected.
    mark = f"{abs(hash((tuple(f.active()), sort, with_match)))}"
    with ui.card("products", f"{len(found):,} products", "Select a row to see where else it is sold. Prices are the ones the shops showed. Pictures are drawn illustrations, not product photos.",
                 found.drop(columns=["match_id", "platform", "access"])):
        slot = st.container()
        page = st.pagination(pages, key=f"page_{mark}") if pages > 1 else 1
        part = found.iloc[(page - 1) * PAGE: page * PAGE]
        with slot:
            chosen = st.dataframe(tidy(part), hide_index=True, height=min(420, 36 * len(part) + 40), column_config=COLUMNS, on_select="rerun",
                                  selection_mode="single-row", key=f"table_{mark}_{page}")
    rows = chosen.selection.rows
    if rows and rows[0] < len(part):
        detail(part.iloc[rows[0]], everything)
