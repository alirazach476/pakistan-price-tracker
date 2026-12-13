"""Bakeries, K&N's and PriceOye. Run through pipeline.shops, for example:
python -m pipeline.shops --shop kandns --shop tehzeeb

Checked 2026-12-08 (see research/platforms.md). None of these is part of the daily run.
"""
import json
import logging
import random
import re

import requests
from bs4 import BeautifulSoup

from . import shops

log = logging.getLogger("shops")

# Sites with a product sitemap and one JSON-LD product per page.
LD_SITES = {
    "chashni": "https://chashni.pk/sitemap-products.xml",
    "baba": "https://baba.pk/sitemap-products.xml",
    "shezan": "https://shezanbakers.pk/sitemap-products.xml",
    "layers": "https://layers.pk/sitemap-products/1.xml",
}
TEHZEEB = "https://tehzeeb.com"
BUNDUKHAN = "https://bundukhansweets.pk"
KANDNS = "https://shop-kandns.pk/lhe/shop/"  # the Lahore price list
PRICEOYE = "https://priceoye.pk"


def ld_site(name, session, save):
    shops.product_pages(name, session, save, shops.sitemap_locs(session, LD_SITES[name]))


def tehzeeb_items(html: str) -> list[dict]:
    """Products in the analytics data a category page carries."""
    found = []
    for match in re.finditer(r'\{"item_id":"[^{}]*"item_name":[^{}]*\}', html):
        try:
            item = json.loads(match[0])
        except ValueError:
            continue
        if item.get("price"):
            found.append({"id": item["item_id"], "name": item["item_name"],
                          "price": float(item["price"]), "category": item.get("item_category")})
    return found


def tehzeeb(name, session, save):
    home = shops.get(session, TEHZEEB + "/").text
    pages = sorted(set(re.findall(r'href="(https://tehzeeb\.com/[a-z0-9\-/]+\.html)/?"', home)))
    pages = [p for p in pages if not re.search("contact|best-sellers|new", p)][:shops.PAGE_BUDGET]
    total = {}
    for number, url in enumerate(pages, 1):
        try:
            items = tehzeeb_items(shops.get(session, url).text)
        except requests.HTTPError as exc:
            log.warning("%s: %s", url, exc)
            continue
        for item in items:
            item["url"] = url
        if items:
            save(f"category_{number:02d}.json", json.dumps(items).encode("utf-8"))
        total.update({i["id"]: i for i in items})
        log.info("tehzeeb %d/%d %s: %d items", number, len(pages), url, len(items))
    log.info("tehzeeb: %d different products", len(total))


def bundukhan_items(html: str, slug: str) -> list[dict]:
    """The page's own product, one entry per size (not the related items beside it)."""
    flat = html.replace('\\\\\\"', "'").replace('\\"', '"')
    main = re.search(r'"item_id":"(\d+)","item_name":"([^"]+)","item_slug":"' + re.escape(slug) + '"',
                     flat)
    if not main:
        return []
    block = flat[main.end():].split('"item_slug":"')[0]
    found = {}
    # A product sold in one size has "size": null.
    for price, size in re.findall(
            r'"price":(\d+(?:\.\d+)?),"pretty_price":"[^"]*","size":(?:"([^"]*)"|null)', block):
        if float(price) > 0:
            found[size] = {"id": f"{main[1]}-{size}", "name": f"{main[2]} {size}".strip(),
                           "size": size, "price": float(price)}
    return list(found.values())


def bundukhan(name, session, save):
    urls = [u for u in shops.sitemap_locs(session, BUNDUKHAN + "/sitemap.xml") if "/product/" in u]
    urls = urls[:shops.PAGE_BUDGET]
    batch, count = [], 0
    for number, url in enumerate(urls, 1):
        try:
            slug = url.rstrip("/").rsplit("/", 1)[-1]
            batch += [{**i, "url": url} for i in bundukhan_items(shops.get(session, url).text, slug)]
        except requests.HTTPError as exc:
            log.warning("%s: %s", url, exc)
        if number % 25 == 0 or number == len(urls):
            if batch:
                save(f"products_{number:03d}.json", json.dumps(batch).encode("utf-8"))
            count += len(batch)
            log.info("bundukhan: %d/%d pages, %d priced sizes", number, len(urls), count)
            batch = []


def woo_cards(html: str) -> list[dict]:
    """Product tiles on a WooCommerce shop page."""
    cards = []
    for card in BeautifulSoup(html, "html.parser").select("li.product"):
        title = card.select_one(".woocommerce-loop-product__title, h2, h3")
        link = card.find("a", href=True)
        amounts = [float(a.get_text().replace(",", "").strip("₨Rs. \xa0"))
                   for a in card.select(".price .woocommerce-Price-amount")]
        if title and link and amounts:
            old = card.select_one(".price del")
            cards.append({
                "url": link["href"], "name": title.get_text(" ", strip=True),
                "price": amounts[-1] if old else min(amounts),
                "original": amounts[0] if old else None,
                "available": "outofstock" not in card.get("class", []),
            })
    return cards


def kandns(name, session, save):
    """Shop pages show prices only after a city and area are chosen, as a visitor would."""
    from playwright.sync_api import sync_playwright

    pause = lambda: int(random.uniform(*session.delay) * 1000)
    if not session.allowed(KANDNS):
        raise PermissionError("robots.txt disallows the shop page")
    seen = set()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=session.user_agent)
        page.route("**/*", lambda route: route.abort()
                   if route.request.resource_type in ("image", "media", "font")
                   else route.continue_())
        page.goto("https://shop-kandns.pk/", timeout=90_000)
        page.wait_for_timeout(5_000)
        page.locator("select").nth(0).select_option(label="Lahore", force=True)
        page.wait_for_timeout(3_000)
        area = page.locator("select").nth(1)
        area.select_option(index=1, force=True)
        log.info("kandns: Lahore, area %s", area.locator("option").nth(1).inner_text())
        page.locator("button:visible, input[type=submit]:visible").first.click()
        page.wait_for_timeout(8_000)
        for number in range(1, 31):
            page.wait_for_timeout(pause())
            response = page.goto(KANDNS if number == 1 else f"{KANDNS}page/{number}/", timeout=90_000)
            if response and response.status == 404:
                break
            if not response or not response.ok:
                raise RuntimeError(f"HTTP {response.status if response else '?'}")
            page.wait_for_timeout(3_000)
            new = [c for c in woo_cards(page.content()) if c["url"] not in seen]
            if not new:
                break
            seen.update(c["url"] for c in new)
            save(f"shop_p{number}.json", json.dumps(new).encode("utf-8"))
            log.info("kandns page %d: %d priced products", number, len(new))
        browser.close()
    if not seen:
        raise RuntimeError("no products on the K&N's shop page")


def priceoye_cards(html: str) -> list[dict]:
    cards = []
    for box in BeautifulSoup(html, "html.parser").select(".productBox"):
        link = box.find("a", href=True) or box.find_parent("a")
        title = box.select_one(".p-title, .detail-box h4, h4")
        text = box.get_text(" ", strip=True)
        amounts = [float(v.replace(",", "")) for v in re.findall(r"Rs\.?\s*([\d,]+)", text)]
        name = title.get_text(" ", strip=True) if title else None
        if not name:
            image = box.find("img", alt=True)
            name = image["alt"].strip() if image else None
        if link and name and amounts:
            cards.append({"url": link["href"], "name": name, "price": amounts[0],
                          "original": amounts[1] if len(amounts) > 1 else None,
                          "available": "out of stock" not in text.lower()})
    return cards


def priceoye(name, session, save):
    # robots.txt forbids query strings except ?page=, so nothing else is ever added.
    listed = shops.sitemap_locs(session, PRICEOYE + "/sitemap/sitemap-category.xml")
    categories = sorted({u.split("/")[3] for u in listed if len(u.split("/")) > 3})
    done, used = shops.done_list(name), 0
    for category in categories:
        number, pages = 1, 1
        while number <= pages:
            key = f"{category}?page={number}"
            if used >= shops.PAGE_BUDGET:
                log.warning("priceoye: page budget used; run again later to continue")
                return
            if key in done and number > 1:
                number += 1
                continue
            url = f"{PRICEOYE}/{category}" + (f"?page={number}" if number > 1 else "")
            try:
                text = shops.get(session, url).text
            except requests.HTTPError as exc:
                log.warning("%s: %s", url, exc)
                break
            used += 1
            pages = max([pages] + [int(n) for n in re.findall(r"\?page=(\d+)", text)])
            cards = priceoye_cards(text)
            if not cards:
                break
            if key not in done:
                for card in cards:
                    card["category"] = category
                save(f"{category}_p{number}.json", json.dumps(cards).encode("utf-8"))
                shops.mark_done(name, key)
            log.info("priceoye %s page %d/%d: %d products", category, number, pages, len(cards))
            number += 1
    shops.clear_done(name)


RUNNERS = {**{name: ld_site for name in LD_SITES}, "tehzeeb": tehzeeb, "bundukhan": bundukhan,
           "kandns": kandns, "priceoye": priceoye}
