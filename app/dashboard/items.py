"""Everything that has a product page: official items and shop products, with their pictures."""
import pandas as pd
import streamlit as st

from pipeline import metrics, photos, synthetic

from . import data, ui

GROUPS = ["Food essentials", "Fuel and energy", "Construction materials", "Building trades", "World fuels",
          "World building materials"]
ENERGY = {"Electricity Charges for Q1*": ("Electricity", "unit"), "Gas Charges for Q1": ("Gas", "MMBTU"),
          "Firewood Whole": ("Firewood", "40 kg")}


def _item(key, name, group, price, unit, source, money="Rs ", history=None, cities=None, long=None, on=None):
    return {"id": f"o:{key}", "key": key, "name": name, "group": group, "price": float(price), "unit": unit,
            "source": source, "money": money, "history": history, "cities": cities, "long": long, "on": on}


def official() -> list[dict]:
    """Fuels, construction, world commodities and the everyday foods, each with its latest price."""
    out = []
    weekly, names, units = data.weekly(), data.names(), data.items().unit
    wide, long = metrics.wide(weekly), metrics.wide(data.monthly())
    for key in wide:
        line = wide[key].dropna()
        last = weekly[(weekly.item_key == key) & (weekly.date == line.index[-1])]
        out.append(_item(key, names[key], "Fuel and energy" if key in data.FUEL else "Food essentials", line.iloc[-1],
                         units[key], "Pakistan Bureau of Statistics, weekly", history=line, on=line.index[-1],
                         cities=last.groupby("city").price.mean(), long=long[key].dropna() if key in long else None))
    energy = data.energy()
    for commodity, (name, unit) in ENERGY.items():
        rows = energy[energy.commodity == commodity]
        if len(rows):
            line = rows.groupby("date").price.mean()
            out.append(_item(commodity, name, "Fuel and energy", line.iloc[-1], unit, "Pakistan Bureau of Statistics, weekly",
                             history=line, on=line.index[-1], cities=rows[rows.date == line.index[-1]].groupby("city").price.mean()))
    built = data.construction()
    if len(built):
        built = built[(built.date == built.date.max()) & (built.area == "Urban")]
        for name, rows in built.groupby("item", sort=False):
            out.append(_item(name, name, "Construction materials" if rows.group.iloc[0] == "Material" else "Building trades",
                             rows.price.mean(), rows.unit.iloc[0], "Pakistan Bureau of Statistics, urban average",
                             cities=rows.set_index("city").price, on=rows.date.max()))
    for group, table in (("World fuels", data.fossils()), ("World building materials", data.world_materials())):
        if table.empty:
            continue
        for name, rows in table.groupby("commodity", sort=False):
            line = rows.price.dropna()
            unit = rows.unit.iloc[0]
            money = "US¢ " if unit.startswith("US cents") else "US$ "
            out.append(_item(name, name, group, line.iloc[-1], unit.split(" per ")[1], "World Bank, monthly world price",
                             money=money, history=line, on=line.index[-1]))
    return out


def brand_gallery(item: str, per_row: int = 5):
    """Bags or packs of the brands that make this item, pictured on the makers' own sites."""
    brands = data.brand_photos()
    brands = brands[brands["item"] == item]
    if brands.empty:
        return
    ui.section(f"{item} brands in Pakistan", "Pictures from each maker's site. The official price is an average, not any one brand's.")
    rows = list(brands.itertuples())
    for start in range(0, len(rows), per_row):
        for n, (column, row) in enumerate(zip(st.columns(per_row), rows[start:start + per_row])):
            with column, st.container(key=f"card_brand_{start + n}", height="stretch"):
                image(row.image, f"{row.brand} {item.lower()}")
                st.markdown(f"**{row.brand}**  \n[{row.maker}]({row.page})")


def cement_seller():
    """Brand by brand prices from one online cement seller, next to the official average."""
    table = data.products()
    if table.empty:  # no shop data, or the public copy
        return
    rows = table[table.platform == "cementbaba"].sort_values(["category", "price"])
    if rows.empty:
        return
    ui.section("Cement by brand at Cement Baba",
               f"One online seller's listed prices in Lahore, read {pd.Timestamp(rows.collected.max()):%d %b %Y}. "
               "Delivered price for bulk orders (200 bags or more); not an official average.")
    cards([(shop_id(row), shop_photo(row) or drawing(row), row.product_name, f"Rs {row.price:,.0f}",
            f"{row.pack_size:g} kg bag" if pd.notna(row.pack_size) else row.category)
           for row in rows.itertuples()], "cementbaba", per_row=5)


def topic_photo(key: str) -> dict | None:
    table = data.topic_photos()
    return table.loc[key].to_dict() if key in table.index else None


def shop_photo(row, fetch: bool = False) -> str | None:
    """The shop's own picture of a product. `fetch` allows reading its page once, for a single product."""
    saved, pages = data.saved_images(), data.page_images()
    found = data.own_images().get(shop_id(row)) or saved.get((row.platform, str(row.product_name).strip().lower())) or saved.get((row.platform, row.product_url))
    if found:
        return found
    url = row.product_url if isinstance(row.product_url, str) else ""
    if url in pages:
        return pages[url]
    # pages saved by hand come from shops that ban automated visits
    if fetch and url.startswith("http") and row.access != "saved by hand" and not data.PUBLIC:
        return photos.from_page(url)
    return None


def has_photo(table: pd.DataFrame) -> pd.Series:
    """Which rows already have a shop picture, without asking any shop."""
    saved, pages, own = data.saved_images(), data.page_images(), data.own_images()
    keys = zip(table.platform, table.product_name.fillna("").str.strip().str.lower(), table.product_url, table.product_id)
    return pd.Series([(p, n) in saved or (p, u) in saved or bool(pages.get(u)) or f"s:{p}|{i}" in own for p, n, u, i in keys],
                     index=table.index)


def drawing(row) -> str:
    return synthetic.picture(row.product_name, f"{row.category_group} {row.shop_type}",
                             row.brand if isinstance(row.brand, str) else "")


def image(url: str, alt: str, large: bool = False):
    st.html(f'<div class="ppt-photo{" big" if large else ""}"><img src="{ui.text(url)}" alt="{ui.text(alt)}" '
            'referrerpolicy="no-referrer" loading="lazy"></div>')


def shop_id(row) -> str:
    return f"s:{row.platform}|{row.product_id}"


def money(item: dict) -> str:
    return f"{item['money']}{item['price']:,.2f}" if item["price"] < 100 else f"{item['money']}{item['price']:,.0f}"


def cards(entries: list, key: str, per_row: int = 4):
    """A wall of picture cards; each entry is (id, picture, name, price line, small line)."""
    for start in range(0, len(entries), per_row):
        for n, (column, (pid, picture, name, price, note)) in enumerate(zip(st.columns(per_row), entries[start:start + per_row])):
            with column, st.container(key=f"card_{key}_{start + n}", height="stretch"):
                image(picture, name)
                st.html(f'<div class="ppt-product"><div class="name">{ui.text(name)}</div>'
                        f'<div class="price">{ui.text(price)}</div><div class="note">{ui.text(note)}</div></div>')
                if st.button("View details", key=f"view_{key}_{start + n}", width="stretch"):
                    ui.open_product(pid)


def official_entries(chosen: list[dict]) -> list:
    out = []
    for item in chosen:
        photo = topic_photo(item["key"])
        picture = photo["image"] if photo else synthetic.picture(item["name"], item["group"])
        out.append((item["id"], picture, item["name"], f"{money(item)} / {item['unit']}",
                    f"{item['group']} · {pd.Timestamp(item['on']):%b %Y}"))
    return out
