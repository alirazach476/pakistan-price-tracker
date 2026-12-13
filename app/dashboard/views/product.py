"""One product's own page: its picture, price details and comparisons."""
import pandas as pd
import streamlit as st

from pipeline import metrics, photos, synthetic

from .. import charts, data, items, ui


def official_page(item: dict):
    photo = items.topic_photo(item["key"])
    own = data.own_images().get(item["id"])
    left, right = st.columns([1, 1.5])
    with left, ui.card("photo", ""):
        items.image(own or (photo["image"] if photo else synthetic.picture(item["name"], item["group"])), item["name"], large=True)
        if own:
            st.caption("The picture you added. Private use only.")
        elif photo:
            source = "Wikipedia" if "wikipedia.org" in photo["page"] else "the maker's site"
            st.caption(f"Illustrative photo from [{source}]({photo['page']}), not a particular seller's product.")
        if not data.PUBLIC:
            own_picture(item["id"], bool(own))
    with right:
        ui.head(item["name"], f"{item['group']} · {item['source']}")
        line = item["history"]
        a, b, c = st.columns(3)
        a.metric("Latest price", items.money(item), help=f"Per {item['unit']}")
        b.metric("Per", item["unit"])
        c.metric("As of", f"{pd.Timestamp(item['on']):%d %b %Y}" if item["source"].endswith("weekly")
                 else f"{pd.Timestamp(item['on']):%b %Y}")
        cities = item["cities"]
        if cities is not None and len(cities) > 1:
            a, b, c = st.columns(3)
            a.metric("Cheapest city", f"Rs {cities.min():,.0f}", cities.idxmin(), delta_color="off", delta_arrow="off")
            b.metric("Dearest city", f"Rs {cities.max():,.0f}", cities.idxmax(), delta_color="off", delta_arrow="off")
            c.metric("Cities reporting", f"{len(cities)}")
        if line is not None and len(line) > 1:
            back = 4 if item["source"].endswith("weekly") else 12
            if len(line) > back:
                change = (line.iloc[-1] / line.iloc[-1 - back] - 1) * 100
                st.html(ui.delta(change, "over 4 weeks" if back == 4 else "over 12 months"))
    items.brand_gallery(item["name"])
    unit = f"{item['money'].strip()} per {item['unit']}"
    if line is not None and len(line) > 1:
        ui.chart("p_history", "Price history", charts.lines(line.to_frame(item["name"]), unit=unit, number=",.2f"),
                 item["source"] + ".", line.rename("price"))
    if item["long"] is not None and len(item["long"]) > 1:
        ui.chart("p_long", "Longer history", charts.lines(item["long"].to_frame(item["name"]), unit=unit),
                 "World Food Programme, monthly five-city average: a separate series.", item["long"].rename("price"))
    if cities is not None and len(cities) > 1:
        ordered = cities.sort_values(ascending=False)
        ui.chart("p_cities", "Price by city", charts.bars(ordered, prefix="Rs ", height=max(300, 24 * len(ordered))),
                 f"Per {item['unit']}.", ordered.rename("price_rs"))


def own_picture(key: str, has: bool):
    """Let the user add or change this product's picture by pasting its address."""
    with st.popover("Change picture" if has else "Add a picture", icon=":material/add_photo_alternate:"):
        st.caption("Find the picture in your browser, right-click it, choose Copy image address and paste it here.")
        with st.form(f"own_{key}", border=False):
            link = st.text_input("Picture address", placeholder="https://…")
            if st.form_submit_button("Save", type="primary") and link.strip():
                try:
                    photos.remember_own(key, link.strip())
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        if has and st.button("Remove my picture", key="own_remove", type="tertiary"):
            photos.remember_own(key, "")
            st.rerun()


def shop_page(row, everything: pd.DataFrame):
    with st.spinner("Loading the picture…"):
        # an address shared by several products is a category page, whose picture would be wrong
        photo = items.shop_photo(row, fetch=(everything.product_url == row.product_url).sum() == 1)
    left, right = st.columns([1, 1.5])
    with left, ui.card("photo", ""):
        items.image(photo or items.drawing(row), row.product_name, large=True)
        own = data.own_images().get(items.shop_id(row))
        if own:
            st.caption("The picture you added. Private use only.")
        elif photo:
            st.caption(f"Photo from {row.shop}'s own site. Private use only.")
        elif row.access == "saved by hand":
            st.caption(f"A drawing, not a photo: {row.shop} does not allow automated visits. Its page has the real picture.")
        else:
            st.caption("A drawing, not a photo: the shop's page offered no product picture.")
        if not data.PUBLIC:
            own_picture(items.shop_id(row), bool(own))
    with right:
        ui.head(row.product_name, f"{row.shop} · {row.shop_type}")
        if row.platform == "cementbaba":
            st.info("The seller lists this price with delivery in Lahore included, for bulk orders (200 bags or more).")
        a, b, c = st.columns(3)
        a.metric("Price", f"Rs {row.price:,.0f}")
        b.metric(f"Per {row.unit_label}" if pd.notna(row.unit_price) else "Per kg or litre",
                 f"Rs {row.unit_price:,.0f}" if pd.notna(row.unit_price) else "Not stated")
        c.metric("Discount", f"{row.discount_percentage:.0f}%" if row.discount_percentage else "None")
        pack = "" if pd.isna(row.pack_size) else f"{row.pack_size:g} {row.unit}"
        details = [("Brand", row.brand if isinstance(row.brand, str) else ""), ("Category", row.category_group),
                   ("Pack", pack), ("City", row.city), ("In stock", {True: "Yes", False: "No"}.get(row.availability, "Not stated")),
                   ("Usual price", f"Rs {row.original_price:,.0f}" if pd.notna(row.original_price) else ""),
                   ("Price read on", f"{pd.Timestamp(row.collected):%d %b %Y}")]
        st.dataframe(pd.DataFrame([(k, str(v)) for k, v in details if v], columns=["Detail", "Value"]), hide_index=True)
        if isinstance(row.product_url, str) and row.product_url.startswith("http"):
            st.link_button(f"Open on {row.shop}", row.product_url, icon=":material/open_in_new:")

    same = everything[(everything.match_id == row.match_id) & everything.match_id.notna()] if row.match_id else everything.iloc[:0]
    same = same.sort_values("price").drop_duplicates("shop")
    official = data.weekly()
    names = data.names()
    follow = None
    if pd.notna(row.item_key) and row.item_key in names:
        follow = metrics.wide(official[official.item_key == row.item_key])[row.item_key]
    left, right = st.columns(2)
    with left, ui.card("p_same", "The same product elsewhere", "Matched by name and pack size; check before relying on it."):
        if len(same) > 1:
            ui.plot("same", charts.bars(same.set_index("shop").price, prefix="Rs ", highlight=row.shop))
        else:
            ui.nothing("No other shop was found selling it with the same name and pack size.", "Only found here")
    with right:
        made = synthetic.history(row.price, f"{row.platform}|{row.product_id}", row.collected, follow=follow)
        ui.chart("p_made", "Price history (simulated)",
                 charts.simulated(charts.lines(made.to_frame("Simulated price"), height=260)),
                 "Made-up daily prices. Only the last one is real: the shop was read once.", made.rename("simulated_price"))
    if follow is not None:
        ui.chart("p_official", "Real official price of the same essential",
                 charts.lines(follow.to_frame(names[row.item_key]), height=240),
                 f"National average per {data.items().unit[row.item_key]}, not this product's own price.", follow.rename("rs"))


def render(f):
    pid = st.session_state.get("product_id") or st.query_params.get("id", "")
    if st.button("Back to all products", icon=":material/arrow_back:", type="tertiary", key="back") and "products" in ui.PAGES:
        st.switch_page(ui.PAGES["products"])
    if pid.startswith("o:"):
        found = next((i for i in items.official() if i["id"] == pid), None)
        if found:
            st.query_params["id"] = pid
            official_page(found)
            return
    elif pid.startswith("s:") and data.has_shops():
        everything = data.products()
        platform, _, product = pid[2:].partition("|")
        rows = everything[(everything.platform == platform) & (everything.product_id.astype(str) == product)]
        if len(rows):
            st.query_params["id"] = pid
            shop_page(next(rows.itertuples()), everything)
            return
    ui.head("Product", "Choose a product to see its picture and price details.")
    ui.nothing("Open the Product Explorer and press View details on any card.", "No product chosen")
