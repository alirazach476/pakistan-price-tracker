"""Naheed.pk (Karachi supermarket): shelf prices from category listing pages."""
import logging
import re

from bs4 import BeautifulSoup

from . import Row

log = logging.getLogger(__name__)
NAME = "naheed"
CITY = "Karachi"
BASE = "https://www.naheed.pk/groceries-pets/"
CATEGORIES = [
    "food-staples/sugar-salt",
    "food-staples/beans-pulses",
    "baking-cooking/flours-meals",
    "baking-cooking/rice",
    "baking-cooking/cooking-oil",
    "beverages/tea-coffee",
    "dairy/milk-dairy-drinks",
    "breakfast/eggs",
    "bread-bakery/bread-buns",
    "fresh-products/vegetables",
    "fresh-products/meat-poultry",
]
MAX_PAGES = 10  # per category; keeps a run to about a hundred requests


def parse(html: str, today, url: str) -> list[Row]:
    rows = []
    for item in BeautifulSoup(html, "html.parser").select("li.product-item"):
        link = item.select_one(".product-item-link")
        # Simple products mark the current price "finalPrice"; bundles leave the type empty.
        price = item.select_one('[data-price-type="finalPrice"]') or item.select_one(
            '[data-price-amount][data-price-type=""]')
        if not link or not price:
            continue
        amount = float(price["data-price-amount"])
        if amount > 0:
            rows.append(Row(NAME, today.isoformat(), CITY, link.get_text(strip=True), amount,
                            "", "shelf", link.get("href", url)))
    return rows


def page_count(html: str) -> int:
    """From the 'Items 1 - 32 of 51' toolbar text."""
    toolbar = BeautifulSoup(html, "html.parser").select_one(".toolbar-amount")
    numbers = [int(n) for n in re.findall(r"\d+", toolbar.get_text(" ") if toolbar else "")]
    if len(numbers) != 3:
        return 1
    first, last, total = numbers
    return -(-total // (last - first + 1))


def run(session, save_raw, today) -> list[Row]:
    rows, failed = {}, []
    for category in CATEGORIES:
        page, pages = 1, 1
        try:
            while page <= min(pages, MAX_PAGES):
                url = BASE + category + (f"?p={page}" if page > 1 else "")
                response = session.get(url)
                save_raw(f"{category.replace('/', '_')}_p{page}.html", response.content)
                found = parse(response.text, today, url)
                if not found:
                    raise ValueError("page has no products")
                if page == 1:
                    pages = page_count(response.text)
                    if pages > MAX_PAGES:
                        log.warning("%s has %d pages; reading %d", category, pages, MAX_PAGES)
                rows.update({row.url: row for row in found})  # drop repeats across categories
                page += 1
        except Exception as exc:  # one broken category must not lose the others
            log.error("category %s failed: %s", category, exc)
            failed.append(category)
    if len(failed) > len(CATEGORIES) // 3:
        raise RuntimeError(f"{len(failed)} of {len(CATEGORIES)} categories failed: {failed}")
    return list(rows.values())
