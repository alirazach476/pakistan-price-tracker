"""New vehicle list prices from autodeals.pk, one brand page at a time:

    python -m pipeline.bikes          # bikes
    python -m pipeline.bikes --cars   # cars, every variant, ex-factory price

Writes data/processed/bike_prices.csv or car_prices.csv (brand, model, price in rupees). The site rounds
prices to two decimals of a lakh, so they are to the nearest Rs 1,000.
robots.txt and the terms of service were read on 2026-12-08.
"""
import csv
import json
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from .http import PoliteSession
from .storage import get_storage

log = logging.getLogger("bikes")
INDEX = "https://autodeals.pk/new-bikes/pricelist/"
CARS = "https://autodeals.pk/new-cars/pricelist/"
UNITS = {"lac": 100_000, "lacs": 100_000, "lakh": 100_000, "crore": 10_000_000, "crores": 10_000_000, "": 1}
PRICE = re.compile(r"PKR\s*([\d,]+(?:\.\d+)?)\s*([A-Za-z]*)")


def parse(text: str) -> tuple[int, list[dict]]:
    """(models the page says it has, models read) from a brand page's visible text."""
    stated = re.search(r"(\d+)\s+(?:models?|variants?)\b", text)
    table = text.partition("Compare\n")[2].partition("Browse More")[0]
    lines = [line.strip() for line in table.splitlines() if line.strip()]
    rows = []
    for name, below in zip(lines, lines[1:]):
        price = PRICE.fullmatch(below)
        if price and price[2].lower() in UNITS and not PRICE.match(name):
            rupees = float(price[1].replace(",", "")) * UNITS[price[2].lower()]
            if rupees > 0:
                rows.append({"model": name, "price": round(rupees)})
    return int(stated[1]) if stated else 0, rows


def main(argv=None):
    cars = "--cars" in (sys.argv[1:] if argv is None else argv)
    index, kind = (CARS, "car") if cars else (INDEX, "bike")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    session, storage = PoliteSession(), get_storage()
    now = datetime.now()
    found, short = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=session.user_agent)
        page.route("**/*", lambda r: r.abort()
                   if r.request.resource_type in ("image", "media", "font")
                   or "google" in r.request.url else r.continue_())

        def visit(url):
            if not session.allowed(url):
                raise PermissionError(f"robots.txt disallows {url}")
            page.wait_for_timeout(3_000)
            response = page.goto(url, timeout=180_000, wait_until="domcontentloaded")
            if response.status in (403, 429):
                raise PermissionError(f"HTTP {response.status} from {url}; stopping")

        visit(index)
        page.wait_for_function(
            r"() => [...document.links].some(a => /pricelist\/[^/]+-\d+/.test(a.href))",
            timeout=90_000)
        page.wait_for_timeout(8_000)
        links = page.eval_on_selector_all("a[href]", "e => e.map(a => a.href)")
        brands = {}
        for link in links:
            slug = re.fullmatch(re.escape(index) + r"([^/#?]+?)-+(\d+)/?", link)
            if slug:
                brands.setdefault(slug[2], (link, slug[1]))
        log.info("%d brand pages", len(brands))
        for number, (url, brand) in enumerate(brands.values(), 1):
            try:
                visit(url)
                page.wait_for_function(r"() => /\d+\s+(models?|variants?)\b/.test(document.body.innerText)",
                                       timeout=60_000)
                page.wait_for_timeout(3_000)
                text = page.inner_text("body")
            except PermissionError:
                raise
            except Exception as exc:
                log.error("%s: %s", brand, str(exc).splitlines()[0])
                short.append(brand)
                continue
            stated, rows = parse(text)
            title = re.search(r"Home \| (?:Bike|Car) Prices \| (.+)", text)
            name = title[1].strip() if title else brand
            found += [{"brand": name, **row, "url": url} for row in rows]
            if len(rows) != stated:
                short.append(name)
            log.info("%d/%d %s: %d of %d prices", number, len(brands), name, len(rows), stated)
        browser.close()

    if not found:
        raise SystemExit(f"no {kind} prices read")
    storage.put(f"raw/autodeals/{now:%Y-%m-%d}/{now:%H%M%S}_{kind}s.json",
                json.dumps(found, ensure_ascii=False).encode("utf-8"))
    out = Path(f"data/processed/{kind}_prices.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, ["brand", "model", "price"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(found)
    log.info("%d prices from %d brands -> %s", len(found), len({r["brand"] for r in found}), out)
    log.info("pages not read in full: %s", ", ".join(short) or "none")


if __name__ == "__main__":
    main()
