"""Every cosmetic category and brand list on Vegas, all pages: python -m pipeline.vegas_lists

Reads only listing pages (48 products each), never single product pages. Clothing, watches,
bags, household and similar lists are skipped. Progress is saved after each page, so the same
command carries on after a stop.
"""
import json
import logging
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

import requests

from . import shops
from .http import PoliteSession
from .storage import get_storage

log = logging.getLogger("vegas_lists")
NAME = "vegas_lists"
NOT_COSMETIC_LIST = re.compile(
    r"leather|watch|undergarment|lingerie|underwear|shoes|footwear|bottle|bag|wallet|key-chain|"
    r"(^|-)bra($|-)|pantie|sleep-wear|loungewear|corset|body-shaper|condom|fashion|clothing|dress|"
    r"tops$|bottoms$|suit|shawl|lawn|jacquard|voile|gul-ahmed|chinar|corduroy|eid-collection|"
    r"springs-collection|mothers-collection|black-and-white|chunri|mobile|diaper|candle|household|"
    r"laundry|fabric|cleaners|multipurpose|vitamin|health-&-care|toys|home-|homewear|home-wear|"
    r"bedding|appliance|disinfectant|sanitary|necklace|earring|rings$|bracelet|travler|apparel|"
    r"polo-assn|slazenger|lee-cooper|nurteks|nilay|sevim|yeni-inci|gece-golge|miss-fit|"
    r"yas-collection|collection$|dominant-womens|vegas-products|ring-lights|garmont|penguins")
# The list of care products by this name is cosmetic although it contains a skipped word.
KEEP = {"vitamino-color-range"}


def wanted_list(url: str) -> bool:
    slug = unquote(url.rstrip("/").rsplit("/", 1)[-1]).lower().replace(" ", "-")
    return slug in KEEP or not NOT_COSMETIC_LIST.search(slug)


def non_cosmetic_urls() -> set[str]:
    """Products already seen in the clothing, bags and watches departments."""
    found = set()
    for path in Path("data/raw/vegas").glob("*/*.json"):
        found.update(card["url"].lower() for card in json.loads(path.read_bytes())
                     if card["category"] in shops.VEGAS_NOT_COSMETIC_DEPARTMENTS)
    return found


def read_list(session, save, url, done, other, seen) -> None:
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    kind = url.rstrip("/").rsplit("/", 2)[-2]
    number, pages = 1, 1
    while number <= pages:
        key = f"{kind}/{slug}?page={number}"
        if key in done and number > 1:
            number += 1
            continue
        text = shops.get(session, url + (f"?page={number}" if number > 1 else "")).text
        total = re.search(r'"numberOfItems":\s*(\d+)', text)
        pages = math.ceil(int(total[1]) / 48) if total else 1
        cards = shops.vegas_cards(text)
        if not cards:
            return
        keep = [c for c in cards
                if c["url"].lower() not in other and shops.is_cosmetic(c["url"])]
        if key not in done:
            for card in keep:
                card["category"] = unquote(slug) if kind == "cl" else None
            if keep:
                name = re.sub(r"[^A-Za-z0-9-]", "_", unquote(slug))
                save(f"{kind}_{name}_p{number}.json", json.dumps(keep).encode("utf-8"))
            shops.mark_done(NAME, key)
        seen.update(c["url"].lower() for c in keep)
        number += 1


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    session, storage = PoliteSession(), get_storage()
    now = datetime.now(shops.PKT)

    def save(filename, body):
        storage.put(f"raw/{NAME}/{now.date()}/{now:%H%M%S}_{filename}", body)

    lists = []
    for part in ("categories", "brands"):
        lists += shops.sitemap_locs(session, f"{shops.VEGAS}/sitemaps/sitemap/{part}.xml")
    todo = [u for u in lists if wanted_list(u)]
    log.info("%d lists to read, %d skipped as not cosmetics", len(todo), len(lists) - len(todo))
    done, other, seen, failed = shops.done_list(NAME), non_cosmetic_urls(), set(), []
    for position, url in enumerate(todo, 1):
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        try:
            read_list(session, save, url, done, other, seen)
        except PermissionError:
            raise
        except (requests.RequestException, RuntimeError) as exc:
            if "HTTP 429" in str(exc):
                raise
            failed.append(slug)
            log.warning("%s: %s", slug, str(exc)[:200])
            if len(failed) > 25:
                raise RuntimeError("too many lists failing; run again later")
        if position % 10 == 0 or position == len(todo):
            log.info("%d/%d lists, %d different products seen", position, len(todo), len(seen))
    if not failed:
        shops.clear_done(NAME)
    log.info("finished; failed lists: %s", ", ".join(failed) or "none")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
