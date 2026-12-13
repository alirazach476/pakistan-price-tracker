"""Read electrical and electronics shop pages that a person saved from their browser:

    python -m pipeline.shop_pages

PRIVATE USE ONLY: these shops either ban scraping or restrict automated access, so this data
must not be published or shared. Nothing is requested from any website; only the item name
and price are kept. Writes raw JSON into data/raw/<shop> and one list to
data/processed/electrical_pages.csv.
"""
import csv
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

from . import build_dataset
from .storage import get_storage

# shop: (folder, selector of one product box)
SHOPS = {
    "alfatah": ("Al Fatah", "div.product-item__information"),
    "clopal": ("clopal", "div.bls__product-details"),
    "digilog": ("Digilogs", "div.hdt-card-product__info"),
    "electrobes": ("electrobes", "div.product-inner"),
    "zamzam": ("zam zam store", "div.m-product-card"),
}
# A string that is only a price, so "Save Rs.500" is not mistaken for one.
PRICE = re.compile(r"(?:Rs\.?|PKR|₨)\s*([\d,]+(?:\.\d+)?)(?:\s*PKR)?")


def parse(shop: str, page: str) -> list[dict]:
    """One row per product box. Where a box shows two prices, the lower is what is charged."""
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    rows = []
    for card in soup.select(SHOPS[shop][1]):
        links = card.find_all("a", href=re.compile(r"/products?/"))
        if not links:
            continue
        if shop == "electrobes":
            title = card.select_one(".woocommerce-loop-product__title")
            name = title.get_text(" ", strip=True) if title else ""
            texts = [a.get_text("", strip=True) for a in card.select(".woocommerce-Price-amount")]
        else:
            name = next((t for a in links if len(t := a.get_text(" ", strip=True)) > 3), "")
            texts = list(card.stripped_strings)
        prices = [float(m[1].replace(",", "")) for t in texts if (m := PRICE.fullmatch(t.strip()))]
        prices = [p for p in prices if p > 0]
        if not name or not prices:
            continue
        url = links[0]["href"].split("?")[0].rstrip("/")
        url = re.sub(r"/collections/[^/]+(?=/products/)", "", url)
        rows.append({
            "name": " ".join(name.split()), "price": min(prices),
            "original": max(prices) if max(prices) > min(prices) else None, "url": url,
        })
    return rows


def main() -> int:
    storage, everything = get_storage(), {}
    for shop, (folder, _) in SHOPS.items():
        pages = sorted(Path(folder).glob("*.htm*"))
        found, empty = {}, []
        for number, path in enumerate(pages):
            rows = parse(shop, path.read_text(encoding="utf-8", errors="replace"))
            if not rows:
                empty.append(path.name)
                continue
            saved = datetime.fromtimestamp(path.stat().st_mtime)
            now = datetime.now()
            category = re.split(r" [–—_|] | – |– ", path.stem)[0].strip()
            for r in rows:
                r["category"] = category
            storage.put(f"raw/{shop}/{saved:%Y-%m-%d}/{now:%H%M%S}_saved_{number:03d}_{path.stem[:50]}.json",  # long names can share a start
                        json.dumps(rows).encode("utf-8"))
            for r in rows:
                found.setdefault(r["url"], r)
        print(f"{shop}: {len(pages)} pages, {len(found)} different products, "
              f"{len(empty)} pages without products {empty}")
        everything.update({(shop, url): r for url, r in found.items()})
    if not everything:
        return 1
    out = Path("data/processed/electrical_pages.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["shop", "item_name", "price"])
        writer.writerows(sorted((shop, r["name"], r["price"]) for (shop, _), r in everything.items()))
    print(f"{len(everything)} different products -> {out}")
    build_dataset.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
