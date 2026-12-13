"""Read Rainbow category pages that a person saved from their browser:

    python -m pipeline.saved_pages [folder]      # default folder: rainbowcc

Save each page with Ctrl+S, "Webpage, Complete", after scrolling to the bottom. Nothing is
requested from the website. Writes the prices into data/raw/rainbow and a simple list to
data/processed/rainbow_saved_pages.csv.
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
    """Product boxes on one saved category page."""
    soup = BeautifulSoup(page, "html.parser")
    text = soup.get_text("\n", strip=True)
    trail = re.search(r"\nHome\n((?:>\n.+\n)+)", f"\n{text}\n")
    # "Home > NON FOOD > STATIONERY > BALL POINT": the category is first, the section last.
    crumbs = trail[1].split("\n")[1::2] if trail else []
    area = re.search(r"Delivery to\n(.+)", text)
    source = re.search(r"saved from url=\(\d+\)(\S+)", page)
    rows = []
    for card in soup.find_all("div", id=re.compile(r"^product-item-\d+$")):
        lines = list(card.stripped_strings)
        if "Rs." not in lines:
            continue
        at = lines.index("Rs.")
        price = float(lines[at + 1].replace(",", ""))
        if at >= 2 and price > 0:
            rows.append({
                "id": card["id"].rsplit("-", 1)[-1], "name": lines[at - 2],
                "description": lines[at - 1], "price": price,
                "category": crumbs[0] if crumbs else None,
                "section": crumbs[-1] if crumbs else None,
                "city": area[1] if area else "Not verified",
                "url": source[1] if source else None, "brand": None, "available": True,
            })
    return rows


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0] if args else "rainbowcc")
    storage, found = get_storage(), {}
    for path in sorted(folder.glob("*.htm*")):
        rows = parse(path.read_text(encoding="utf-8", errors="replace"))
        sections = {r["section"] for r in rows}
        print(f"{path.name}: {len(rows)} products, section {', '.join(map(str, sections)) or '-'}")
        if not rows:
            continue
        saved = datetime.fromtimestamp(path.stat().st_mtime)
        now = datetime.now()
        # Dated by when the page was saved; named by when it was read, so nothing is overwritten.
        storage.put(f"raw/rainbow/{saved:%Y-%m-%d}/{now:%H%M%S}_saved_{path.stem}.json",
                    json.dumps(rows).encode("utf-8"))
        found.update({r["id"]: r for r in rows})
    if not found:
        print(f"no products found in {folder}")
        return 1
    out = Path("data/processed/rainbow_saved_pages.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["section", "item_name", "size", "price"])
        writer.writerows(sorted((r["section"], r["name"], r["description"], r["price"])
                                for r in found.values()))
    print(f"{len(found)} different products -> {out}")
    build_dataset.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
