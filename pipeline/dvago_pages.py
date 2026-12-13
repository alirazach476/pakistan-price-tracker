"""Read Dvago category pages that a person saved from their browser:

    python -m pipeline.dvago_pages [folder]      # default folder: dvago

PRIVATE USE ONLY. Dvago's terms bar copying its content without written permission, so this
data must not be published or shared. Nothing is requested from the website; only the item
name and price are kept. Writes raw JSON into data/raw/dvago and a simple list to
data/processed/dvago_pages.csv.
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


def parse(page: str) -> list[dict]:
    """Product boxes on one saved category page: name, price shown, price before discount."""
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup(["script", "style"]):
        tag.extract()
    lines = list(soup.stripped_strings)
    source = re.search(r"saved from url=\(\d+\)(\S+)", page)
    cards = soup.find_all("li", class_=re.compile(r"ProductCard_productListWrapper"))
    # "Home", the levels, then the page heading again: Home > Medicine > Derma > Acne > Acne.
    crumbs = []
    if cards and "Home" in lines:
        first = list(cards[0].stripped_strings)[0]
        start = lines.index("Home")
        crumbs = lines[start + 1:lines.index(first, start)]
        if len(crumbs) > 1 and crumbs[-1] == crumbs[-2]:
            crumbs.pop()
    rows = []
    for card in cards:
        link = card.find("a", href=re.compile(r"/p/"))
        # Some pages put "Rs." and the number in separate elements; join them.
        text = re.sub(r"Rs\.\s*\n", "Rs. ", "\n".join(card.stripped_strings)).split("\n")
        prices = [float(m[1].replace(",", "")) for t in text if (m := re.fullmatch(r"Rs\.\s*([\d,.]+)", t))]
        named = [t for t in text if not t.startswith("Rs.")]
        if not link or not prices or len(named) < 1 or prices[0] <= 0:
            continue
        rows.append({
            "name": named[-1], "price": prices[0],
            "original": max(prices) if len(prices) > 1 else None,
            "category": " > ".join(crumbs) or None, "url": link["href"],
            "available": not any("out of stock" in t.lower() for t in text),
        })
    return rows


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0] if args else "dvago")
    storage, found = get_storage(), {}
    pages = sorted(folder.glob("*.htm*"))
    empty = []
    for path in pages:
        rows = parse(path.read_text(encoding="utf-8", errors="replace"))
        if not rows:
            empty.append(path.name)
            continue
        saved = datetime.fromtimestamp(path.stat().st_mtime)
        now = datetime.now()
        storage.put(f"raw/dvago/{saved:%Y-%m-%d}/{now:%H%M%S}_saved_{path.stem}.json",
                    json.dumps(rows).encode("utf-8"))
        for r in rows:
            found.setdefault(r["url"], r)  # the first category a product appears under
    print(f"{len(pages)} pages, {len(empty)} without products: {empty}")
    if not found:
        return 1
    out = Path("data/processed/dvago_pages.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["category", "item_name", "price"])
        writer.writerows(sorted((r["category"], r["name"], r["price"]) for r in found.values()))
    print(f"{len(found)} different products -> {out}")
    build_dataset.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
