"""Pharmacy price lists: D. Watson and Dawaai. Name and price only, one pass.

    python -m pipeline.pharmacies dawaai
    python -m pipeline.pharmacies dwatson

Checked 2026-12-09 (see research/platforms.md): robots.txt allows these pages and the terms
carry no scraping ban. Dawaai's terms allow non-commercial personal use of its information,
so keep this data private. Resumable: finished pages are listed in data/state/.
"""
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from .http import PoliteSession
from .storage import get_storage

DWATSON = "https://dwatson.pk"
DAWAAI = "https://dawaai.pk"
PER_PAGE = 12  # D. Watson's fixed page size (changing it is disallowed by robots.txt)


def money(text: str):
    found = re.search(r"Rs\.?\s*([\d,]+(?:\.\d+)?)", text)
    return float(found[1].replace(",", "")) if found else None


def dwatson_items(page: str) -> tuple[list[dict], int | None]:
    """Products on one category page, and the total the page states."""
    soup = BeautifulSoup(page, "html.parser")
    numbers = [n.get_text(strip=True) for n in soup.select(".toolbar-number")]
    total = int(numbers[-1].replace(",", "")) if numbers and numbers[-1].replace(",", "").isdigit() else None
    items = []
    for card in soup.select("li.product-item"):
        link = card.select_one("a.product-item-link")
        price = card.select_one("[data-price-amount]")
        if not link or not price or not link.get_text(strip=True):
            continue
        amount = float(price["data-price-amount"])
        info = card.select_one("[id^=product-item-info_]")
        if amount > 0:
            items.append({
                "id": info["id"].rsplit("_", 1)[-1] if info else link["href"].rsplit("/", 1)[-1],
                "name": link.get_text(" ", strip=True), "price": amount, "url": link["href"],
                "available": "out of stock" not in card.get_text(" ").lower(),
            })
    return items, total


def dawaai_items(page: str) -> list[dict]:
    """Medicine boxes on a Dawaai A-Z page: name, pack size and the price shown."""
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup(["script", "style"]):
        tag.extract()
    found = {}
    for link in soup.find_all("a", href=re.compile(r"/(medicine|otc)/[^/?]+\.html")):
        url = link["href"].split("?")[0]
        box = link
        for _ in range(5):
            box = box.parent
            urls = {a["href"].split("?")[0] for a in box.find_all("a", href=re.compile(r"/(medicine|otc)/"))}
            if len(urls) > 1:
                break
            if "Rs" in box.get_text(" "):
                texts = list(box.stripped_strings)
                names = [t for t in texts if not re.match(r"(\d+% Off|Rs|Pack Size|Sold Out|Add)", t)]
                prices = [money(t) for t in texts if t.startswith("Rs")]
                if names and prices and prices[0]:
                    size = next((t.split(":", 1)[1].strip() for t in texts if t.startswith("Pack Size")), None)
                    found.setdefault(url, {
                        "id": url.rsplit("-", 1)[-1].removesuffix(".html"), "name": names[0],
                        "description": size or "", "price": prices[0],
                        "original": max(prices) if len(prices) > 1 else None, "url": url,
                        # No availability: "Sold Out" sits in the hidden text of most boxes.
                    })
                break
    return list(found.values())


def done_set(name):
    path = Path(f"data/state/{name}_done.txt")
    return path, set(path.read_text().split("\n")) if path.exists() else set()


def save(storage, shop, label, items):
    now = datetime.now()
    storage.put(f"raw/{shop}/{now:%Y-%m-%d}/{now:%H%M%S}_{label}.json", json.dumps(items).encode("utf-8"))


def dawaai(session, storage):
    path, done = done_set("dawaai")
    total = 0
    for letter in "abcdefghijklmnopqrstuvwxyz":
        url = f"{DAWAAI}/all-medicines/{letter}"
        if url in done:
            continue
        items = dawaai_items(session.get(url).text)
        print(f"{letter}: {len(items)} medicines", flush=True)
        save(storage, "dawaai", f"az_{letter}", items)
        total += len(items)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(url + "\n")
    print("dawaai new this run:", total)


def dwatson_categories(session) -> list[str]:
    home = session.get(DWATSON + "/").text
    top = sorted(set(re.findall(r'href="(https://dwatson\.pk/[a-z0-9-]+\.html)"', home)))
    return [u for u in top if "hot-deals" not in u]


def dwatson(session, storage):
    path, done = done_set("dwatson")
    path.parent.mkdir(parents=True, exist_ok=True)
    for category in dwatson_categories(session):
        slug = category.rsplit("/", 1)[-1].removesuffix(".html")
        first = session.get(category).text
        items, stated = dwatson_items(first)
        pages = math.ceil(stated / PER_PAGE) if stated else 1
        print(f"{slug}: {stated} products, {pages} pages", flush=True)
        for number in range(1, pages + 1):
            url = f"{category}?p={number}"
            if url in done:
                continue
            page_items = items if number == 1 else dwatson_items(session.get(url).text)[0]
            for item in page_items:
                item["category"] = slug
            save(storage, "dwatson", f"{slug}_p{number}", page_items)
            with open(path, "a") as f:
                f.write(url + "\n")
            if number % 20 == 0:
                print(f"  {slug} page {number}/{pages}", flush=True)


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("dawaai", "dwatson"):
        print(__doc__)
        return 2
    session, storage = PoliteSession(), get_storage()
    {"dawaai": dawaai, "dwatson": dwatson}[args[0]](session, storage)
    return 0


if __name__ == "__main__":
    sys.exit(main())
