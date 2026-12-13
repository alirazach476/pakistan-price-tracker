"""Scent n Blush perfumes: name and price from each product page listed in the sitemap.

    python -m pipeline.fragrance

Checked 2026-12-13 (see research/platforms.md): robots.txt allows product pages and the
terms page carries no scraping ban.
"""
import json
import re
import sys
from datetime import datetime

from .http import PoliteSession
from .shops import LD_JSON
from .storage import get_storage

SITE = "https://scentnblush.com"


def product(page: str) -> dict | None:
    """The product described in the page's JSON-LD, or None if it states no price."""
    for block in LD_JSON.findall(page):
        data = json.loads(block)
        for node in data.get("@graph", [data]):
            if node.get("@type") != "Product":
                continue
            offers = node.get("offers") or {}
            offer = offers[0] if isinstance(offers, list) else offers
            price = offer.get("price") or offer.get("lowPrice")
            if price and float(price) > 0:
                return {"id": node.get("sku") or node["url"].rsplit("/", 1)[-1], "name": node["name"],
                        "description": node.get("size", ""), "price": float(price), "url": node["url"]}
    return None


def main() -> int:
    session = PoliteSession()
    urls = re.findall(rf"<loc>({SITE}/product/[^<]+)</loc>", session.get(f"{SITE}/sitemap.xml").text)
    items = []
    for done, url in enumerate(urls, 1):
        found = product(session.get(url).text)
        if found:
            items.append(found)
        if done % 25 == 0:
            print(f"{done}/{len(urls)} pages, {len(items)} priced", flush=True)
    if items:
        now = datetime.now()
        get_storage().put(f"raw/scentnblush/{now:%Y-%m-%d}/{now:%H%M%S}_products.json",
                          json.dumps(items).encode("utf-8"))
    print("finished,", len(items), "priced products from", len(urls), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
