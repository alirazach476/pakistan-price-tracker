"""Estimate prices for products a shop shows without one (Rs 0, "message for price").

    python -m pipeline.estimates

An estimate is the median price of the most similar priced products (by words in the name)
in the same shop. It is a guess, not a shop price: item_prices.csv marks these rows
estimated=yes. Writes data/external/estimated_prices.csv.
"""
import csv
import html
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

from . import shop_pages
from .build_dataset import price_of

OUT = Path("data/external/estimated_prices.csv")
RAW = Path("data/raw")
API_SHOPS = ("porta", "iqbalsanitary", "subrang", "pakcommunications", "esupplier",
             "toolstation", "asiantoolscenter", "myperfume")


def words(name: str) -> set:
    return set(re.findall(r"[a-z0-9]+", name.lower()))


def unpriced(shop: str, page: str) -> dict:
    """{address: name} of product boxes that have a name but no price above zero."""
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.extract()
    found = {}
    for card in soup.select(shop_pages.SHOPS[shop][1]):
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
        prices = [float(m[1].replace(",", "")) for t in texts
                  if (m := shop_pages.PRICE.fullmatch(t.strip()))]
        if name and not any(p > 0 for p in prices):
            url = links[0]["href"].split("?")[0].rstrip("/")
            found[re.sub(r"/collections/[^/]+(?=/products/)", "", url)] = " ".join(name.split())
    return found


def estimate(name: str, priced: list, weight: dict, index: dict, nearest: int = 5):
    """(median price of the nearest names, similarity of the closest one) or None."""
    mine = words(name)
    candidates = {i for w in mine for i in index.get(w, ())}
    scored = []
    for i in candidates:
        other = priced[i][2]
        shared = sum(weight.get(w, 0) for w in mine & other)
        total = sum(weight.get(w, 0) for w in mine | other)
        if total:
            scored.append((shared / total, i))
    if not scored:
        return None
    top = sorted(scored, reverse=True)[:nearest]
    return statistics.median(priced[i][1] for _, i in top), top[0][0]


def guesses(shop: str, have: list, missing: list) -> list:
    """Rows of (shop, name, price, match) for the missing names; have is [(name, price)]."""
    priced = [(name, price, words(name)) for name, price in have]
    counts = Counter(w for p in priced for w in p[2])
    # Rare words say more about a product than common ones.
    weight = {w: math.log(1 + len(priced) / (1 + counts[w]))
              for w in set(counts) | {w for n in missing for w in words(n)}}
    index = defaultdict(list)
    for i, p in enumerate(priced):
        for w in p[2]:
            index[w].append(i)
    rows = []
    for name in missing:
        guess = estimate(name, priced, weight, index)
        if guess:
            rows.append((shop, name, round(guess[0]), "close" if guess[1] >= 0.35 else "rough"))
    return rows


def api_products(shop: str) -> tuple[list, list]:
    """([(name, price)], [names without a price]) from a WooCommerce shop's raw files."""
    items = {}
    for path in sorted(RAW.glob(f"{shop}/*/*.json")):
        items.update({r["id"]: r for r in json.loads(path.read_bytes())})
    have, missing = [], []
    for item in items.values():
        name = " ".join(html.unescape(item["name"]).split())
        price = price_of(item["prices"], "price")
        if price:
            have.append((name, price))
        else:
            missing.append(name)
    return have, missing


def saved_products(shop: str, folder: str) -> tuple[list, list]:
    """The same pair from pages the user saved."""
    have, missing = {}, {}
    for path in sorted(Path(folder).glob("*.htm*")):
        page = path.read_text(encoding="utf-8", errors="replace")
        have.update({r["url"]: r for r in shop_pages.parse(shop, page)})
        missing.update(unpriced(shop, page))
    return ([(r["name"], r["price"]) for r in have.values()],
            [n for u, n in missing.items() if u not in have])


def main() -> int:
    sources = {shop: saved_products(shop, folder)
               for shop, (folder, _) in shop_pages.SHOPS.items() if Path(folder).is_dir()}
    sources.update({shop: api_products(shop) for shop in API_SHOPS})
    rows = []
    for shop, (have, missing) in sources.items():
        rows.extend(guesses(shop, have, missing))
        print(f"{shop}: {len(missing)} without a price")
    # Keep earlier estimates for shops not read this time (saved page folders since deleted).
    if OUT.exists():
        with open(OUT, encoding="utf-8-sig", newline="") as f:
            rows.extend((r["shop"], r["item_name"], int(float(r["price"])), r["match"])
                        for r in csv.DictReader(f) if r["shop"] not in sources)
    if not rows:
        print("nothing to estimate")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["shop", "item_name", "price", "match"])
        writer.writerows(sorted(rows))
    print(f"{len(rows)} estimates -> {OUT}", Counter(r[3] for r in rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
