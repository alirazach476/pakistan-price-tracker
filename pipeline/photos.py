"""Product pictures: python -m pipeline.photos

Shop pictures are only linked, never downloaded: the browser loads them from the shop's own site.
  1. Saved shop data: links already in the raw files (WooCommerce shops and Metro). No requests.
  2. Other shops: the product's page is read once when somebody opens that product, or in a
     batch: python -m pipeline.photos --pages 300   (safe to run again; it carries on)
Shops whose pages were saved by hand ban automated access, so they are never requested.
Official items (fuels, materials, foods) use the lead photo of a Wikipedia article.
"""
import argparse
import csv
import html
import json
import re
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from .http import PoliteSession

ROOT = Path(__file__).resolve().parents[1]
SAVED_FILE = ROOT / "data/processed/product_images.csv"
PAGE_FILE = ROOT / "data/processed/page_images.json"
OWN_FILE = ROOT / "data/processed/my_images.json"  # picture links pasted in the app
BRAND_FILE = ROOT / "mapping/brand_photos.csv"  # bag pictures on the makers' own sites, chosen by hand
TOPIC_FILE = ROOT / "mapping/photos.csv"
# a site's banner or logo is not the product
NOT_A_PRODUCT = re.compile(r"logo|favicon|placeholder|illustration|default|dawaaiog|no[-_]?image", re.I)

# item -> Wikipedia article whose lead photo shows it
TOPICS = {
    "wheat_flour": "Atta_flour", "rice_basmati": "Basmati", "rice_irri": "Rice", "sugar": "Sugar", "salt": "Salt",
    "bread": "Bread", "cooking_oil": "Cooking_oil", "ghee": "Ghee", "milk": "Milk", "eggs": "Egg_as_food",
    "chicken": "Broiler", "beef": "Beef", "tomatoes": "Tomato", "onions": "Onion", "potatoes": "Potato",
    "garlic": "Solo_garlic", "daal_masoor": "Lentil", "daal_chana": "Chickpea", "daal_moong": "Mung_bean",
    "daal_mash": "Vigna_mungo", "tea": "Tea", "petrol": "Gasoline", "diesel": "Diesel_fuel",
    "lpg": "Liquefied_petroleum_gas",
    "Firewood Whole": "Firewood", "Gas Charges for Q1": "Natural_gas", "Electricity Charges for Q1*": "Electricity_meter",
    "Cement": "Cement", "Bricks, first class": "Brick", "Iron bars, 1/2 in grade 40": "Rebar", "Sand": "Sand",
    "Bajri (gravel)": "Gravel", "Cement blocks 6x8x12 in": "Concrete_masonry_unit", "Enamel paint": "Enamel_paint",
    "Mason": "Masonry", "Painter": "House_painter_and_decorator", "Unskilled labourer": "Construction_worker",
    "Plumber": "Plumber", "Electrician": "Electrician", "Carpenter": "Carpentry",
    "Crude oil, average": "Petroleum", "Crude oil, Brent": "Brent_Crude", "Crude oil, Dubai": "Oil_tanker",
    "Crude oil, WTI": "Pumpjack", "Coal, Australian": "Coal", "Coal, South African": "Coal_mining",
    "Natural gas, US": "Natural_gas", "Natural gas, Europe": "Pipeline_transport", "LNG, Japan": "LNG_carrier",
    "Aluminium": "Aluminium", "Iron ore": "Iron_ore", "Copper": "Copper", "Lead": "Lead", "Tin": "Tin",
    "Nickel": "Nickel", "Zinc": "Zinc", "Timber logs": "Logging", "Sawn timber": "Lumber", "Plywood": "Plywood",
}


def _first(value):
    return value[0] if isinstance(value, list) and value else value


def saved(raw: Path = ROOT / "data/raw") -> pd.DataFrame:
    """(platform, name, url, image) for every picture link in the saved shop files."""
    out = {}
    for path in sorted(raw.glob("*/**/*.json")):  # by date, so later files win
        platform = path.relative_to(raw).parts[0]
        try:
            found = json.loads(path.read_bytes())
        except ValueError:
            continue
        if isinstance(found, dict):
            found = next((v for v in found.values() if isinstance(v, list)), [])
        if not isinstance(found, list):
            continue
        for item in found:
            if not isinstance(item, dict):
                continue
            picture = _first(item.get("images"))
            image = (picture.get("src") or picture.get("thumbnail")) if isinstance(picture, dict) else None
            image = image or item.get("variant_primary_image_url")
            name = item.get("name") or item.get("product_name")
            if image and name and str(image).startswith("http"):
                name = html.unescape(str(name)).strip().lower()
                out[(platform, name)] = (platform, name, item.get("permalink") or "", image)
    return pd.DataFrame(out.values(), columns=["platform", "name", "url", "image"])


def picture_in(page: str) -> str | None:
    """The product photo a page declares: its product data first, else its sharing picture."""
    soup = BeautifulSoup(page, "html.parser")
    for block in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(block.string or "")
        except ValueError:
            continue
        nodes = data.get("@graph", [data]) if isinstance(data, dict) else data
        for node in nodes if isinstance(nodes, list) else []:
            if isinstance(node, dict) and "Product" in str(node.get("@type")):
                image = _first(node.get("image"))
                image = image.get("url") if isinstance(image, dict) else image
                if image and str(image).startswith("http") and not NOT_A_PRODUCT.search(str(image)):
                    return str(image)
    meta = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "twitter:image"})
    image = meta.get("content") if meta else None
    if image and image.startswith("http") and not NOT_A_PRODUCT.search(image):
        return image
    return None


def from_page(url: str, cache: Path = PAGE_FILE, session=None) -> str | None:
    """The photo on one product page, remembered so that the page is read only once."""
    known = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    if url in known:
        return known[url]
    session = session or PoliteSession(delay=(0, 0), retries=1, timeout=20)  # one page for one click
    try:
        known[url] = picture_in(session.get(url).text)
    except Exception:  # refused, gone or offline: show the drawing, and try again another time
        return None
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(known), encoding="utf-8")
    return known[url]


def remember_own(key: str, image: str, path: Path = OWN_FILE):
    """Keep a picture link the user chose for one product; an empty link removes it."""
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if image and not image.startswith(("https://", "http://")):
        raise ValueError("paste a web address that starts with https://")
    known.pop(key, None)
    if image:
        known[key] = image
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(known), encoding="utf-8")


def waiting(table: pd.DataFrame, have: set, seen: dict) -> list[list[str]]:
    """Product pages still worth reading, one list per shop.

    Left out: shops saved by hand, products that already have a picture, and addresses shared by
    several products (a category page, whose picture would be the wrong one).
    """
    table = table[(table.access != "saved by hand") & table.product_url.str.startswith("http", na=False)]
    table = table[~table.product_url.duplicated(keep=False)]
    names = zip(table.platform, table.product_name.str.strip().str.lower(), table.product_url)
    keep = [(p, n) not in have and u not in seen for p, n, u in names]
    return [group.product_url.tolist() for _, group in table[keep].groupby("platform")]


def read_pages(queues: list, limit: int, session=None, cache: Path = PAGE_FILE) -> int:
    """Read up to `limit` pages, one shop after another; drop a shop whose pages show no picture."""
    session = session or PoliteSession(retries=1, timeout=30)
    read = found = 0
    misses = {}
    queues = [list(reversed(q)) for q in queues if q]
    while queues and read < limit:
        for queue in list(queues):
            if read >= limit:
                break
            url = queue.pop()
            image = from_page(url, cache, session)
            read, found = read + 1, found + bool(image)
            shop = url.split("/")[2]
            misses[shop] = 0 if image else misses.get(shop, 0) + 1
            if not queue or misses[shop] >= 5:
                queues.remove(queue)
            if read % 25 == 0:
                print(f"{read} pages read, {found} pictures", flush=True)
    print(f"done: {read} pages read, {found} pictures")
    return found


def topics(out: Path = TOPIC_FILE) -> int:
    """Look up the lead photo of each article not yet in mapping/photos.csv."""
    done = {r["key"]: r for r in csv.DictReader(out.open(encoding="utf-8"))} if out.exists() else {}
    session = PoliteSession(delay=(1.0, 2.0))
    for key, article in TOPICS.items():
        if key in done:
            continue
        page = f"https://en.wikipedia.org/wiki/{article}"
        try:
            meta = BeautifulSoup(session.get(page).text, "html.parser").find("meta", property="og:image")
        except Exception as error:
            print(f"{key}: {error}")
            continue
        if meta:
            done[key] = {"key": key, "image": meta["content"].split("?")[0], "page": page}
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["key", "image", "page"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(done.values())
    return len(done)


def main(argv=None) -> int:
    args = argparse.ArgumentParser()
    args.add_argument("--pages", type=int, default=0, help="also read this many product pages for pictures")
    pages = args.parse_args(argv).pages
    table = saved()
    SAVED_FILE.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(SAVED_FILE, index=False)
    print(f"{len(table)} shop picture links from {table.platform.nunique()} shops -> {SAVED_FILE}")
    print(f"{topics()} of {len(TOPICS)} item photos -> {TOPIC_FILE}")
    if pages:
        from . import catalogue

        seen = json.loads(PAGE_FILE.read_text(encoding="utf-8")) if PAGE_FILE.exists() else {}
        read_pages(waiting(catalogue.build(ROOT / "data", ROOT / "mapping"), set(zip(table.platform, table["name"])), seen), pages)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
