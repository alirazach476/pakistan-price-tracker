"""Online Cash and Carry (Islamabad): whole catalogue from the public WooCommerce Store API."""
import html

from . import Row

NAME = "occ"
CITY = "Islamabad"
URL = "https://occ.com.pk/wp-json/wc/store/v1/products?per_page=100&page={}"
MAX_PAGES = 60


def price_of(prices: dict, key: str):
    """The API gives integer strings in minor units: "106000" with 2 decimals is Rs 1,060."""
    value = prices.get(key)
    return int(value) / 10 ** prices["currency_minor_unit"] if value else None


def parse(products: list, today, url: str) -> list[Row]:
    rows = []
    for item in products:
        price = price_of(item["prices"], "price")
        if price and item.get("is_in_stock", True):
            rows.append(Row(NAME, today.isoformat(), CITY, html.unescape(item["name"]).strip(),
                            price, "", "shelf", item.get("permalink") or url))
    return rows


def run(session, save_raw, today) -> list[Row]:
    rows, page, pages = [], 1, 1
    while page <= pages:
        response = session.get(URL.format(page))
        save_raw(f"products_p{page}.json", response.content)
        pages = int(response.headers["X-WP-TotalPages"])
        if pages > MAX_PAGES:
            raise ValueError(f"catalogue has {pages} pages, more than the {MAX_PAGES} expected")
        rows += parse(response.json(), today, response.url)
        page += 1
    return rows
