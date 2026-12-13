"""Sanitary.pk: names and prices from its brand and sub-category listings, one pass.

    python -m pipeline.sanitarypk

Checked 2026-12-13: the site has no robots.txt and its terms page is empty. Listing pages only.
"""
import json
import math
import re
import sys
from datetime import datetime

from bs4 import BeautifulSoup

from .http import PoliteSession
from .storage import get_storage

SITE = "https://www.sanitary.pk"
PER_PAGE = 36
LISTING = re.compile(r"/shop/productsBySubCategory/(\d+)/(\d+)", re.I)
BRAND = re.compile(r"/shop/subCategoriesOfBrand/(\d+)", re.I)
PRICE = re.compile(r"Rs:\s*([\d,]+)")


def parse(page: str) -> tuple[list[dict], int | None]:
    """Product boxes on one listing page, and the number of products the page states."""
    soup = BeautifulSoup(page, "html.parser")
    items = []
    for card in soup.select("div.product-list"):
        link = card.find("a", href=re.compile(r"productDetail/\d+"))
        texts = list(card.stripped_strings)
        at = next((i for i, t in enumerate(texts) if PRICE.fullmatch(t)), None)
        if not link or not at:
            continue
        price = float(PRICE.fullmatch(texts[at])[1].replace(",", ""))
        if price > 0:
            items.append({"id": re.search(r"productDetail/(\d+)", link["href"])[1],
                          "name": " ".join(texts[at - 1].split()), "price": price,
                          "url": link["href"]})
    stated = re.search(r"([\d,]+)\s*PRODUCTS", soup.get_text(" "))
    return items, int(stated[1].replace(",", "")) if stated else None


def main() -> int:
    session, storage = PoliteSession(), get_storage()
    home = session.get(SITE + "/").text
    listings = {m.groups() for m in LISTING.finditer(home)}
    for brand in sorted({m[1] for m in BRAND.finditer(home)}, key=int):
        page = session.get(f"{SITE}/Shop/subCategoriesOfBrand/{brand}").text
        listings |= {m.groups() for m in LISTING.finditer(page)}
    print(f"{len(listings)} listings", flush=True)
    total = 0
    for done, (brand, sub) in enumerate(sorted(listings, key=lambda x: (int(x[0]), int(x[1]))), 1):
        number, pages = 1, 1
        while number <= pages:
            url = f"{SITE}/shop/productsBySubCategory/{brand}/{sub}/{PER_PAGE}/asc/{number}"
            items, stated = parse(session.get(url).text)
            if number == 1 and stated:
                pages = math.ceil(stated / PER_PAGE)
            if items:
                now = datetime.now()
                storage.put(f"raw/sanitarypk/{now:%Y-%m-%d}/{now:%H%M%S}_{brand}_{sub}_p{number}.json",
                            json.dumps(items).encode("utf-8"))
                total += len(items)
            number += 1
        if done % 20 == 0:
            print(f"{done}/{len(listings)} listings, {total} product rows", flush=True)
    print("finished,", total, "product rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
