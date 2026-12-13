"""Read Servaid category pages that a person saved from their browser:

    python -m pipeline.servaid_pages [folder]      # default folder: servaid

PRIVATE USE ONLY. Servaid's terms bar harvesting data and copying its content without written
permission, so this data must not be published or shared. Nothing is requested from the
website; only the item name and price are kept. Scroll to the bottom (and press any "load
more" button) before saving, or the page holds only part of the list.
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


def parse(page: str) -> tuple[list[dict], int | None, str | None]:
    """Product cards, the count the page states, and the category it shows."""
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup(["script", "style"]):
        tag.extract()
    text = "\n".join(soup.stripped_strings)
    stated = re.search(r"\n([\d,]+) products?\n", text)
    category = re.search(r"\nShop\n·\s*(.+)\n", text)
    rows = []
    for card in soup.find_all("div", class_="pcard"):
        link = card.find("a", href=re.compile(r"/product/"))
        parts = list(card.stripped_strings)
        price = next((m for t in parts if (m := re.fullmatch(r"Rs\.?\s*([\d,]+(?:\.\d+)?)", t))), None)
        if not link or not price or not parts or float(price[1].replace(",", "")) <= 0:
            continue
        rows.append({"name": parts[0], "price": float(price[1].replace(",", "")),
                     "category": category[1] if category else None, "url": link["href"]})
    return rows, int(stated[1].replace(",", "")) if stated else None, category[1] if category else None


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0] if args else "servaid")
    storage, found = get_storage(), {}
    for path in sorted(folder.glob("*.htm*")):
        rows, stated, category = parse(path.read_text(encoding="utf-8", errors="replace"))
        flag = "" if stated is None or len(rows) >= stated else f"  <-- only {len(rows)} of {stated}"
        print(f"{path.name}: {category}, {len(rows)} products{flag}")
        if not rows:
            continue
        saved = datetime.fromtimestamp(path.stat().st_mtime)
        now = datetime.now()
        storage.put(f"raw/servaid/{saved:%Y-%m-%d}/{now:%H%M%S}_saved_{path.stem}.json",
                    json.dumps(rows).encode("utf-8"))
        for r in rows:
            found.setdefault(r["url"], r)
    if not found:
        return 1
    out = Path("data/processed/servaid_pages.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["category", "item_name", "price"])
        writer.writerows(sorted((r["category"] or "", r["name"], r["price"]) for r in found.values()))
    print(f"{len(found)} different products -> {out}")
    build_dataset.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
