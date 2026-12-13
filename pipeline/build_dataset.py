"""Turn the local raw and parsed files into Parquet: python -m pipeline.build_dataset

data/processed/store_products.parquet   one row per platform, product and day
data/processed/official_prices.parquet  PBS weekly, WFP monthly and World Bank exchange rate series
data/processed/other_products.parquet   cosmetics, electronics and general shops
data/processed/bakery_products.parquet  bakery and sweet shop menus
data/processed/item_prices.csv          every shop: shop, item name and latest price only

Reads ./data only; files kept in R2 need downloading first.
"""
import csv
import html
import json
import re
from pathlib import Path

import pandas as pd

from . import exchange
from .scrapers.metro import COLLECTIONS, category_url
from .scrapers.occ import price_of
from .shops import VEGAS_NOT_COSMETIC_DEPARTMENTS, is_cosmetic
from .units import parse_pack

COLUMNS = [
    "collection_date", "platform", "city", "product_id", "product_name", "brand", "category",
    "subcategory", "pack_size", "unit", "original_price", "selling_price",
    "discount_percentage", "price_per_kg", "price_per_litre", "availability", "product_url",
    "item_key",
]


def read_map():
    with open("mapping/map_product.csv", encoding="utf-8") as f:
        return {(r["source"], r["source_product_name"]): r["item_key"] for r in csv.DictReader(f)}


def record(date, platform, city, product_id, name, brand, category, subcategory,
           original, selling, available, url, mapping, size_text=None):
    pack = parse_pack(name) or (parse_pack(size_text) if size_text else None)
    size, unit = pack if pack else (None, None)
    original = max(original or selling, selling)
    return {
        "collection_date": date, "platform": platform, "city": city,
        "product_id": str(product_id), "product_name": name, "brand": brand or None,
        "category": category or None, "subcategory": subcategory or None,
        "pack_size": size, "unit": unit,
        "original_price": original, "selling_price": selling,
        "discount_percentage": round(100 * (original - selling) / original, 2),
        "price_per_kg": round(selling / size, 2) if unit == "kg" else None,
        "price_per_litre": round(selling / size, 2) if unit == "l" else None,
        "availability": bool(available), "product_url": url,
        "item_key": mapping.get((platform, name)),
    }


def metro_records(path: Path, date: str, mapping):
    # File name: <time>_<Category>_<...>_p<n>.json
    parts = path.stem.split("_")[1:-1]
    url = category_url("/".join(parts))
    if parts[0] == "nonfood":
        parts = parts[1:]
    for item in json.loads(path.read_bytes()).get("data") or []:
        selling = item.get("effective_price") or item.get("price")
        if selling:
            yield record(date, "metro", item["store_city_name"], item["variant_id"],
                         item["variant_name"].strip(), item.get("product_brand_name"), parts[0],
                         item.get("product_category_name"), item.get("price"), selling,
                         item.get("is_in_stock", True), url, mapping)


def occ_records(path: Path, date: str, mapping):
    for item in json.loads(path.read_bytes()):
        selling = price_of(item["prices"], "price")
        if selling:
            names = [html.unescape(c["name"]) for c in item.get("categories") or []]
            brands = item.get("brands") or []
            yield record(date, "occ", "Islamabad", item["id"],
                         html.unescape(item["name"]).strip(),
                         html.unescape(brands[0]["name"]) if brands else None,
                         names[0] if names else None, names[1] if len(names) > 1 else None,
                         price_of(item["prices"], "regular_price"), selling,
                         item.get("is_in_stock", True), item.get("permalink"), mapping)


def rainbow_records(path: Path, date: str, mapping):
    for item in json.loads(path.read_bytes()):
        name = html.unescape(item["name"]).strip()
        size = html.unescape(item.get("description") or "").strip()
        # The shop keeps the pack size in the description, so show it in the name.
        full = f"{name} {size}" if size and len(size) <= 20 else name
        yield record(date, "rainbow", item.get("city", "Not verified"), item["id"], full, item.get("brand"),
                     (item.get("category") or "").replace("\\u0026", "&"), None, None,
                     item["price"], item["available"], item["url"], mapping)


def vegas_records(path: Path, date: str, mapping):
    for item in json.loads(path.read_bytes()):
        yield record(date, "vegas", "Online", item["url"].rsplit("/", 1)[-1], item["name"],
                     item["brand"], item["category"], None, item["original"], item["price"],
                     item["available"], item["url"], mapping)


def vegas_page_records(path: Path, date: str, mapping):
    """One row per product, like the listings: the cheapest variant that can be bought."""
    variants = {}
    for item in json.loads(path.read_bytes()):
        variants.setdefault(item["url"], []).append(item)
    for url, items in variants.items():
        best = min(items, key=lambda i: (not i["available"], i["price"]))
        name = best["name"].split(" - ")[0] if len(items) > 1 else best["name"]
        yield record(date, "vegas", "Online", url.rsplit("/", 1)[-1], name, best["brand"],
                     None, None, None, best["price"], best["available"], url, mapping)


def woo_records(platform):
    def read(path: Path, date: str, mapping):
        for row in occ_records(path, date, mapping):
            yield {**row, "platform": platform, "city": "Online",
                   "item_key": mapping.get((platform, row["product_name"]))}
    return read


BY_ADDRESS = ("chashni", "baba", "shezan", "layers")


def listed_records(platform, city, brand=None):
    """Reader for shops saved as a list of {name, price, url, ...}."""
    def read(path: Path, date: str, mapping):
        for item in json.loads(path.read_bytes()):
            if platform == "bundukhan" and "size" not in item:
                continue
            if not item.get("price"):  # a zero price is not a price
                continue
            name = html.unescape(item["name"]).strip()
            size = html.unescape(item.get("description") or "").strip()
            row = record(date, platform, city,
                         # These pages carry no product code, so the address identifies them.
                         (None if platform in BY_ADDRESS else item.get("id"))
                         or item["url"].rstrip("/").rsplit("/", 1)[-1]
                         + (f"-{item['variant']}" if item.get("variant") else ""), name,
                         item.get("brand") or brand, item.get("category"), None,
                         item.get("original"), item["price"], item.get("available", True),
                         item["url"], mapping, size if len(size) <= 20 else None)
            if "available" not in item and platform in ("tehzeeb", "bundukhan"):
                row["availability"] = None  # the page does not say clearly
            yield row
    return read


BAKERY = (("chashni", listed_records("chashni", "Not verified")),
          ("baba", listed_records("baba", "Not verified")),
          ("shezan", listed_records("shezan", "Lahore")),
          ("layers", listed_records("layers", "Not verified")),
          ("tehzeeb", listed_records("tehzeeb", "Not verified")),
          ("bundukhan", listed_records("bundukhan", "Not verified")),
          ("malmo", None))
GROCERY = (("kandns", listed_records("kandns", "Lahore", "K&N's")), ("metro", metro_records), ("occ", occ_records), ("rainbow", rainbow_records))
OTHER = (("cosmeticstore", woo_records("cosmeticstore")),
         ("tayyabstore", woo_records("tayyabstore")),
         ("ecolux", woo_records("ecolux")),
         ("houseoftools", woo_records("houseoftools")),
         ("thetoolsstore", woo_records("thetoolsstore")),
         ("ingcotool", woo_records("ingcotool")),
         ("porta", woo_records("porta")),
         ("iqbalsanitary", woo_records("iqbalsanitary")),
         ("sanitarypk", listed_records("sanitarypk", "Online")),
         ("subrang", woo_records("subrang")),
         ("pakcommunications", woo_records("pakcommunications")),
         ("mbcommunication", listed_records("mbcommunication", "Online")),
         ("pakpaint", listed_records("pakpaint", "Online")),
         *((shop, woo_records(shop)) for shop in ("esupplier", "toolstation", "asiantoolscenter", "myperfume")),
         ("scentnblush", listed_records("scentnblush", "Online")),
         ("vegas", vegas_records), ("vegas_pages", vegas_page_records),
         ("vegas_lists", vegas_records),
         ("priceoye", listed_records("priceoye", "Online")),
         ("dvago", listed_records("dvago", "Not verified")),
         ("servaid", listed_records("servaid", "Not verified")),
         # Saved by the user from their browser (pipeline/shop_pages.py); private use only.
         *((shop, listed_records(shop, "Not verified"))
           for shop in ("alfatah", "clopal", "digilog", "electrobes", "zamzam")),
         ("dwatson", listed_records("dwatson", "Not verified")),
         ("dawaai", listed_records("dawaai", "Not verified")))


def malmo_records(path: Path, date: str, mapping):
    for row in woo_records("malmo")(path, date, mapping):
        yield {**row, "city": "Lahore"}


BAKERY = BAKERY[:-1] + (("malmo", malmo_records),)


def cementbaba_records(path: Path, date: str, mapping):
    """A Lahore seller with no categories of its own; the bag weight is in each description."""
    weights = {}
    for item in json.loads(path.read_bytes()):
        text = re.sub(r"<[^>]+>", " ", f"{item.get('short_description', '')} {item.get('description', '')}")
        if found := re.search(r"Weight\s*:\s*(\d+)\s*KG", text, re.I):
            weights[str(item["id"])] = float(found[1])
    for row in woo_records("cementbaba")(path, date, mapping):
        kind = "Tile bond" if "bond" in row["product_name"].lower() else "Cement"
        size = weights.get(row["product_id"])
        yield {**row, "city": "Lahore", "category": kind, "pack_size": size, "unit": "kg" if size else None,
               "price_per_kg": round(row["selling_price"] / size, 2) if size else None}


OTHER += (("cementbaba", cementbaba_records),)


def is_collection(path: Path) -> bool:
    return any(f"_{name}" in path.name for name in COLLECTIONS)


def store_products(root: Path, readers=GROCERY) -> pd.DataFrame:
    mapping, rows = read_map(), []
    for platform, reader in readers:
        # Sorted by date then time, so a later run on the same day wins below.
        # Within a day, brand and promotion listings go first so the real category wins.
        for path in sorted((root / "raw" / platform).glob("*/*.json"),
                           key=lambda p: (p.parent.name, not is_collection(p), p.name)):
            rows.extend(reader(path, path.parent.name, mapping))
    frame = pd.DataFrame(rows, columns=COLUMNS)
    return frame.drop_duplicates(["collection_date", "platform", "product_id"], keep="last")


def official_prices(root: Path) -> pd.DataFrame:
    mapping = read_map()
    frames = []
    pbs_files = sorted((root / "parsed" / "pbs_spi").glob("*/*.csv"))
    if pbs_files:
        pbs = pd.concat([pd.read_csv(p) for p in pbs_files], ignore_index=True)
        pbs = pbs.drop_duplicates(
            ["observed_date", "city", "product_name", "price_type"], keep="last")
        frames.append(pd.DataFrame({
            "date": pbs.observed_date, "source": "pbs_spi", "city": pbs.city,
            "commodity": pbs.product_name, "unit": pbs.unit, "price": pbs.price,
            "price_type": pbs.price_type,
            "item_key": [mapping.get(("pbs_spi", n)) for n in pbs.product_name],
        }))
    wfp_file = root / "external" / "wfp" / "wfp_food_prices_pak.csv"
    if wfp_file.exists():
        wfp = pd.read_csv(wfp_file)
        wfp = wfp[~wfp.date.astype(str).str.startswith("#")]
        frames.append(pd.DataFrame({
            "date": wfp.date, "source": "wfp_hdx", "city": wfp.market,
            "commodity": wfp.commodity, "unit": wfp.unit, "price": wfp.price.astype(float),
            "price_type": wfp.pricetype.str.lower(),
            "item_key": [mapping.get(("wfp_hdx", n)) for n in wfp.commodity],
        }))
    rate_file = root / exchange.FILE
    if rate_file.exists():
        rates = pd.DataFrame(exchange.parse(json.loads(rate_file.read_bytes())),
                             columns=["item_key", "date", "price"])
        names = [exchange.CURRENCIES[key][0] for key in rates.item_key]
        frames.append(rates.assign(
            source="worldbank_gem", city="", commodity=names,
            unit=["1 " + key.upper() for key in rates.item_key],
            price_type=["official_average" if key == "usd" else "calculated_from_usd"
                        for key in rates.item_key]))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def latest_products(frames) -> pd.DataFrame:
    """The newest row of every product from every shop."""
    everything = pd.concat([f for f in frames if len(f)], ignore_index=True)
    latest = (everything.sort_values("collection_date", kind="stable")
              .drop_duplicates(["platform", "product_id"], keep="last"))
    # Only Vegas cosmetics are wanted; the Parquet files keep everything collected.
    vegas = latest.platform == "vegas"
    if vegas.any():
        wanted = [category not in VEGAS_NOT_COSMETIC_DEPARTMENTS and is_cosmetic(url)
                  for category, url in zip(latest[vegas].category, latest[vegas].product_url)]
        latest = latest.drop(latest[vegas].index[[not w for w in wanted]])
    return latest


def item_prices(frames) -> pd.DataFrame:
    """The latest price of every product from every shop, nothing else."""
    return (latest_products(frames)[["platform", "product_name", "selling_price"]]
            .set_axis(["shop", "item_name", "price"], axis=1)
            .sort_values(["shop", "item_name"], ignore_index=True))


def with_estimates(simple: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Add guessed prices (pipeline/estimates.py), marked so they can be filtered out."""
    simple = simple.assign(estimated="")
    if not path.exists():
        return simple
    guesses = pd.read_csv(path, encoding="utf-8-sig")[["shop", "item_name", "price"]]
    return (pd.concat([simple, guesses.assign(estimated="yes")], ignore_index=True)
            .sort_values(["shop", "item_name"], ignore_index=True))


def main():
    root, out = Path("data"), Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    frames = {
        "store_products": store_products(root),
        "official_prices": official_prices(root),
        "other_products": store_products(root, OTHER),
        "bakery_products": store_products(root, BAKERY),
    }
    for name, frame in frames.items():
        frame.to_parquet(out / f"{name}.parquet", index=False)
        print(f"{name}: {len(frame)} rows -> {out / name}.parquet")
    simple = item_prices([f for n, f in frames.items() if n != "official_prices"])
    simple = with_estimates(simple, root / "external" / "estimated_prices.csv")
    # utf-8-sig so that Excel shows the symbols in product names correctly.
    simple.to_csv(out / "item_prices.csv", index=False, encoding="utf-8-sig")
    print(f"item_prices: {len(simple)} rows -> {out / 'item_prices.csv'}")


if __name__ == "__main__":
    main()
