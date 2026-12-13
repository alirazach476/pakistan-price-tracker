"""Networking and paint shops: names and prices from listing pages, one pass.

    python -m pipeline.trade_shops mbcommunication
    python -m pipeline.trade_shops pakpaint

Checked 2026-12-13 (see research/platforms.md): robots.txt allows these pages; MB
Communication's terms carry no scraping ban and Pak Paint Store has no terms page.
"""
import json
import re
import sys
from datetime import datetime

from bs4 import BeautifulSoup

from .http import PoliteSession
from .storage import get_storage

MBC = "https://www.mbcommunication.com.pk"
PAINT = "https://pakpaintstore.com"
NETWORK = re.compile(r"network|switch|router|wireless|wifi|wi-fi|access-point|patch|cat-?[5678]|"
                     r"ethernet|lan|fiber|fibre|optic|rack|cabinet|modem|poe|cable|connector")


def mbc_items(page: str) -> tuple[list[dict], int | None]:
    """Products on one MB Communication category page, and the total it states."""
    soup = BeautifulSoup(page, "html.parser")
    items = {}
    for card in soup.select("li.ajax_block_product"):
        link = card.select_one(".right-block a[href]")
        price = re.search(r"Rs\.?\s*([\d,]+)", card.get_text(" "))
        if not link or not price:
            continue
        amount = float(price[1].replace(",", ""))
        url = link["href"].split("?")[0]
        number = re.search(r"/(\d+)-[^/]*$", url)
        if amount > 0 and link.get_text(strip=True):
            items[url] = {"id": number[1] if number else url.rsplit("/", 1)[-1],
                          "name": " ".join(link.get_text(" ", strip=True).split()),
                          "price": amount, "url": url}
    stated = re.search(r"There (?:are|is) ([\d,]+) products?", soup.get_text(" "))
    return list(items.values()), int(stated[1].replace(",", "")) if stated else None


def paint_items(page: str) -> list[dict]:
    """Cards on a Pak Paint Store brand page. The price shown is for the smallest pack."""
    soup = BeautifulSoup(page, "html.parser")
    items = {}
    for link in soup.find_all("a", href=re.compile(r"^/products/")):
        # The product's box: the nearest parent with a price that holds no other product.
        card = link
        while card.parent and "PKR" not in card.get_text():
            card = card.parent
        if len({a["href"] for a in card.find_all("a", href=re.compile(r"^/products/"))}) > 1:
            continue
        texts = list(card.stripped_strings)
        at = next((i for i, t in enumerate(texts) if re.fullmatch(r"PKR\s*[\d,]+", t)), None)
        if not link or at is None or at < 2:
            continue
        name_at = at - 2 if texts[at - 1] == "Starting from" else at - 1
        brand = link["href"].removeprefix("/products/")
        size = " ".join(t for t in texts[at + 2:at + 4] if t != "In stock")
        items[link["href"]] = {
            "id": brand, "name": f"{texts[name_at - 2] if name_at >= 2 else ''} {texts[name_at]}".strip(),
            "description": size, "price": float(re.sub(r"[^\d]", "", texts[at])),
            "url": PAINT + link["href"]}
    return list(items.values())


def save(storage, shop, label, items):
    if items:
        now = datetime.now()
        storage.put(f"raw/{shop}/{now:%Y-%m-%d}/{now:%H%M%S}_{label}.json",
                    json.dumps(items).encode("utf-8"))


def mbcommunication(session, storage):
    home = session.get(MBC + "/").text
    categories = sorted({u for u in re.findall(rf'href="({MBC}/\d+-[a-z0-9-]+)"', home)
                         if NETWORK.search(u.rsplit("/", 1)[-1])})
    print(f"{len(categories)} networking categories", flush=True)
    seen = set()
    for done, category in enumerate(categories, 1):
        number = 1
        while True:
            url = category if number == 1 else f"{category}?p={number}"
            items, stated = mbc_items(session.get(url).text)
            new = [i for i in items if i["url"] not in seen]
            seen.update(i["url"] for i in new)
            save(storage, "mbcommunication", f"{category.rsplit('/', 1)[-1][:40]}_p{number}", items)
            # The page size is the number of boxes; stop when the stated total is covered.
            if not items or not stated or number * len(items) >= stated or number >= 60:
                break
            number += 1
        if done % 10 == 0:
            print(f"{done}/{len(categories)} categories, {len(seen)} products", flush=True)
    print("finished,", len(seen), "different products")


def pakpaint(session, storage):
    home = session.get(PAINT + "/").text
    listings = sorted(set(re.findall(r'href="(/brands/[a-z0-9-]+|/products/category/[a-z0-9-]+)"', home)))
    seen = set()
    queue = list(listings)
    while queue:
        listing = queue.pop(0)
        page = session.get(PAINT + listing).text
        # Listing pages link to further categories that the home page does not.
        for more in re.findall(r'href="(/products/category/[a-z0-9-]+)"', page):
            if more not in listings:
                listings.append(more)
                queue.append(more)
        items = paint_items(page)
        seen.update(i["url"] for i in items)
        print(f"{listing}: {len(items)} with a price", flush=True)
        save(storage, "pakpaint", listing.strip("/").replace("/", "_"), items)
    print("finished,", len(seen), "different products from", len(listings), "listings")


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("mbcommunication", "pakpaint"):
        print(__doc__)
        return 2
    {"mbcommunication": mbcommunication, "pakpaint": pakpaint}[args[0]](PoliteSession(), get_storage())
    return 0


if __name__ == "__main__":
    sys.exit(main())
