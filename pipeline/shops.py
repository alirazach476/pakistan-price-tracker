"""Catalogue snapshots from other online shops: python -m pipeline.shops [--shop NAME]...

Only shops whose robots.txt allows these pages and whose terms showed no scraping ban when
checked on 2026-12-08 (see research/platforms.md). Large catalogues are read at most
PAGE_BUDGET pages per run; the next run carries on from data/state/. When a pass is complete
the state is cleared, so the following run takes a fresh snapshot.
Rainbow staples in mapping/rainbow_watchlist.txt are read on every run, inside the budget.
Reviews and visitor details in the pages are never saved.
"""
import argparse
import html
import json
import logging
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from .http import PoliteSession
from .storage import get_storage

log = logging.getLogger("shops")
PKT = timezone(timedelta(hours=5))
PAGE_BUDGET = 300
STATE = Path("data/state")
WATCHLIST = Path("mapping/rainbow_watchlist.txt")
LD_JSON = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
ESSENTIALS = re.compile(
    r"sugar|atta|flour|rice|daal|\bdal\b|oil|ghee|banaspati|milk|egg|salt|\btea\b|chicken|beef|"
    r"mutton|onion|potato|tomato|garlic|bread|masoor|moong|chana|mash")

WOO = {
    "cosmeticstore": "https://cosmeticstore.com.pk",
    "tayyabstore": "https://tayyabstorepk.com",
    "malmo": "https://malmogroup.com",
    "ecolux": "https://ecolux.com.pk",
    "houseoftools": "https://houseoftools.com.pk",
    "thetoolsstore": "https://thetoolsstore.com.pk",
    "ingcotool": "https://ingcotool.pk",
    "porta": "https://porta.pk",
    "iqbalsanitary": "https://iqbalsanitary.com",
    "subrang": "https://subrangpaintpalace.com",
    "pakcommunications": "https://www.pakcommunications.com",
    "esupplier": "https://esupplier.pk",
    "toolstation": "https://toolstation.com.pk",
    "asiantoolscenter": "https://asiantoolscenter.com",
    "myperfume": "https://myperfume.pk",
    "cementbaba": "https://cementbaba.com",  # robots and terms checked 2026-12-13
}
VEGAS = "https://www.vegas.pk"
VEGAS_DEPARTMENTS = ["makeup", "Skin-Care", "hair-care", "Fragrance", "persoanal-care",
                     "watches", "Undergarments", "bags"]
CALLISTA = "https://www.callistabeauty.pk"
VEGAS_NOT_COSMETIC_DEPARTMENTS = ("Undergarments", "bags", "watches")
NOT_COSMETIC_BRAND = re.compile(
    r"apparel|lingerie|underwear|watches|bags|bra-in|slazenger|polo|lee-cooper|vegas-products|"
    r"camelbak|sevim|nurteks|gece-golge|collection|miss-fit|yeni-inci|michael-kors|police-|"
    r"panasonic|yankee-candle|nutrifactor|durex|zettrobe")
NOT_COSMETIC_NAME = re.compile(
    r"(?<![a-z])(suit|unstitched|stitched|lawn|shirt|kurta|dress|skirt|trousers?|pants?|panty|"
    r"panties|bra|bralette|lingerie|nightwear|nighty|pyjamas?|socks|shawl|dupatta|scarf|watch|"
    r"handbag|backpack|bag|wallet|shoes|candle|sunglasses|earrings?|necklace)(?![a-z])")


def is_cosmetic(url: str) -> bool:
    """Judged from a Vegas product address: /pd/<brand>/<product>."""
    brand, _, product = url.lower().partition("/pd/")[2].partition("/")
    return not (NOT_COSMETIC_BRAND.search(brand) or NOT_COSMETIC_NAME.search(product))
RAINBOW = "https://rainbowcc.com.pk"


def get(session, url):
    """session.get, but a refusal ends the whole shop instead of moving on to the next page."""
    try:
        return session.get(url)
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 403:
            raise PermissionError(f"HTTP 403 for {url}") from exc
        raise


def done_list(name):
    path = STATE / f"{name}_done.txt"
    return set(path.read_text(encoding="utf-8").split()) if path.exists() else set()


def mark_done(name, key):
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / f"{name}_done.txt", "a", encoding="utf-8") as f:
        f.write(key + "\n")


def clear_done(name):
    (STATE / f"{name}_done.txt").unlink(missing_ok=True)


def sitemap_locs(session, url):
    return [html.unescape(u).strip() for u in re.findall(r"<loc>\s*([^<]+)", get(session, url).text)]


def woo(name, session, save):
    page = pages = 1
    while page <= pages:
        response = get(session, f"{WOO[name]}/wp-json/wc/store/v1/products?per_page=100&page={page}")
        pages = int(response.headers["X-WP-TotalPages"])
        if pages > PAGE_BUDGET:
            raise ValueError(f"catalogue has {pages} pages, over the budget")
        save(f"products_p{page}.json", response.content)
        log.info("%s page %d/%d: %d products", name, page, pages, len(response.json()))
        page += 1


def vegas_cards(html: str) -> list[dict]:
    """Product cards on one listing page."""
    cards = []
    for card in BeautifulSoup(html, "html.parser").select("article.product-card"):
        link, title, brand = card.find("a", href=True), card.find("h3"), card.find("p")
        text = card.get_text(" ", strip=True)
        sale = re.search(r"Sale price\s*Rs\.?\s*([\d,]+)", text) or re.search(r"Rs\.?\s*([\d,]+)", text)
        regular = re.search(r"Regular price\s*Rs\.?\s*([\d,]+)", text)
        if link and title and sale:
            cards.append({
                "url": VEGAS + link["href"], "name": title.get_text(" ", strip=True),
                "brand": brand.get_text(" ", strip=True) if brand else None,
                "price": float(sale[1].replace(",", "")),
                "original": float(regular[1].replace(",", "")) if regular else None,
                "available": "out of stock" not in text.lower() and "sold out" not in text.lower(),
            })
    return cards


def vegas(name, session, save):
    done, used = done_list(name), 0
    for department in VEGAS_DEPARTMENTS:
        number, pages = 1, 1
        while number <= pages:
            key = f"{department}?page={number}"
            if used >= PAGE_BUDGET:
                log.warning("vegas: page budget used; run again later to continue")
                return
            if key in done and number > 1:
                number += 1
                continue
            url = f"{VEGAS}/cl/{department}" + (f"?page={number}" if number > 1 else "")
            text = get(session, url).text
            used += 1
            total = re.search(r'"numberOfItems":\s*(\d+)', text)
            pages = math.ceil(int(total[1]) / 48) if total else 1
            cards = vegas_cards(text)
            if not cards:
                log.warning("vegas: no products on %s", url)
                break
            if key not in done:
                for card in cards:
                    card["category"] = department
                save(f"{department}_p{number}.json", json.dumps(cards).encode("utf-8"))
                mark_done(name, key)
            log.info("vegas %s page %d/%d: %d products", department, number, pages, len(cards))
            number += 1
    clear_done(name)


def ld_products(html: str) -> list[dict]:
    """Products described in a page's JSON-LD, one per variant, without reviews."""
    found, category = [], None
    blocks = []
    for raw in LD_JSON.findall(html):
        try:
            blocks.append(json.loads(raw))
        except ValueError:
            continue
    for block in blocks:
        if block.get("@type") == "BreadcrumbList":
            names = [i.get("name") for i in block.get("itemListElement", [])]
            category = names[1] if len(names) > 2 else None
    for block in blocks:
        if block.get("@type") not in ("Product", "ProductGroup"):
            continue
        brand = (block.get("brand") or {}).get("name")
        for variant in block.get("hasVariant") or [block]:
            offer = variant.get("offers") or {}
            if offer.get("price") in (None, ""):
                continue
            found.append({
                "id": str(variant.get("sku") or variant.get("productID") or variant.get("name")),
                "name": variant.get("name"), "brand": brand, "category": category,
                "description": block.get("description") if block.get("@type") == "Product" else None,
                "price": float(offer["price"]),
                "available": "OutOfStock" not in str(offer.get("availability")),
            })
    return found


def priced_options(html: str, product: dict) -> list[dict]:
    """Some menus state a price of 0 and put the real price on each size button."""
    found = []
    for button in BeautifulSoup(html, "html.parser").select("input.detail-page-options[type=radio]"):
        label, _, price = str(button.get("value", "")).rpartition(",")
        if label and re.fullmatch(r"\d+(\.\d+)?", price.strip()) and float(price) > 0:
            found.append({**product, "name": f"{product['name']} - {label.strip()}",
                          "variant": label.strip(), "price": float(price)})
    return found


def product_pages(name, session, save, urls, watch=()):
    """Read single product pages, saving every 25 so a stopped run keeps its work."""
    done = done_list(name)
    watched = set(watch)
    rest = [u for u in urls if u not in done and u not in watched]
    new = rest[:max(0, PAGE_BUDGET - len(watch))]
    todo = list(watch) + new
    batch, keys, part, errors, in_a_row = [], [], 1, 0, 0
    for position, url in enumerate(todo, 1):
        try:
            text = get(session, url).text
            # Rainbow has no breadcrumb list; its category is in the page data.
            named = re.search(r'"category_name":"([^"]*)"', text)
            products = ld_products(text)
            if len(products) == 1 and not products[0]["price"]:
                products = priced_options(text, products[0]) or products
            for product in products:
                product["category"] = product["category"] or (named and named[1])
                batch.append({**product, "url": url})
            keys.append(url)
            in_a_row = 0
        except (requests.HTTPError, RuntimeError) as exc:
            errors += 1
            in_a_row += 1
            log.warning("%s: %s", url, exc)
            if "HTTP 429" in str(exc):
                raise
            if in_a_row > 15:
                raise RuntimeError("too many failing pages in a row")
        if len(keys) >= 25 or position == len(todo):
            if batch:
                save(f"products_{part:03d}.json", json.dumps(batch).encode("utf-8"))
            for key in keys:
                if key not in watched:
                    mark_done(name, key)
            log.info("%s: %d/%d pages read", name, position, len(todo))
            batch, keys, part = [], [], part + 1
    left = len(rest) - len(new)
    log.info("%s: %d of %d catalogue pages still to read", name, left, len(urls))
    if not left and not errors:
        clear_done(name)


def callista(name, session, save):
    urls = sitemap_locs(session, f"{CALLISTA}/sitemaps/sitemap/products-1.xml")
    product_pages(name, session, save, urls)


def rainbow(name, session, save):
    urls = []
    for child in sitemap_locs(session, f"{RAINBOW}/sitemap.xml"):
        if "sitemap-products" in child:
            urls += sitemap_locs(session, child)
    # Fresh produce and meat first, then other essentials.
    urls.sort(key=lambda u: (not u.rsplit("/", 1)[-1].startswith("fresh-"),
                             not ESSENTIALS.search(u.rsplit("/", 1)[-1])))
    watch = WATCHLIST.read_text(encoding="utf-8").split() if WATCHLIST.exists() else []
    product_pages(name, session, save, urls, watch)


def vegas_pages(name, session, save):
    """Products that the listing pages leave out, read one page at a time."""
    listed = set()
    for path in Path("data/raw/vegas").glob("*/*.json"):
        listed.update(card["url"].lower() for card in json.loads(path.read_bytes()))
    if not listed:
        raise RuntimeError("run --shop vegas first, so listed products are not read twice")
    urls = []
    for number in range(1, 6):
        urls += sitemap_locs(session, f"{VEGAS}/sitemaps/sitemap/products-{number}.xml")
    wanted = [u for u in urls if u.lower() not in listed and is_cosmetic(u)]
    product_pages(name, session, save, wanted)


SHOPS = {"tayyabstore": woo, "cosmeticstore": woo, "vegas": vegas, "vegas_pages": vegas_pages,
         "rainbow": rainbow, "callista": callista}
# Callista is opt-in: every product it sells was also on Vegas (checked 2026-12-08).
DEFAULT_SHOPS = [name for name in SHOPS if name != "callista"]
SHOPS["malmo"] = woo
SHOPS["ecolux"] = woo  # opt-in, like Malmo: not part of the default run
SHOPS.update(houseoftools=woo, thetoolsstore=woo, ingcotool=woo)  # tool shops, opt-in
SHOPS.update(porta=woo, iqbalsanitary=woo)  # sanitary shops, opt-in
SHOPS.update(subrang=woo, pakcommunications=woo)  # paint and networking, opt-in
SHOPS.update(esupplier=woo, toolstation=woo, asiantoolscenter=woo, myperfume=woo)  # tools and perfume, opt-in
SHOPS["cementbaba"] = woo  # a Lahore cement seller, opt-in


def register_more():
    # Imported here, not at the top, because more_shops imports this module.
    from . import more_shops
    SHOPS.update(more_shops.RUNNERS)


def main(argv=None) -> int:
    register_more()
    parser = argparse.ArgumentParser()
    parser.add_argument("--shop", choices=SHOPS, action="append")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    storage = get_storage()
    now = datetime.now(PKT)
    stamp = now.strftime("%H%M%S")
    failures = []
    for name in args.shop or DEFAULT_SHOPS:
        def save(filename, body, name=name):
            storage.put(f"raw/{name}/{now.date()}/{stamp}_{filename}", body)

        try:
            SHOPS[name](name, PoliteSession(), save)
        except Exception:
            log.exception("%s failed", name)
            failures.append(name)
    return 1 if failures else 0


if __name__ == "__main__":
    from pipeline import shops as module
    sys.exit(module.main())
