"""Metro Online (Lahore store): shelf prices from category pages.

The pages load products with JavaScript, so a headless browser opens each category and we
keep the product JSON the page itself receives. We never call that API on our own.
"""
import html
import json
import logging
import random
import re

from . import Row

log = logging.getLogger(__name__)
NAME = "metro"
SITE = "https://www.metro-online.pk/"
BASE = SITE + "store/"
SITEMAP = SITE + "sitemap.xml"
# Listings that repeat products from the ordinary categories.
COLLECTIONS = ("METRO-Brands", "Promotions", "Natural-Range", "All-Natural")
BLOCKED = (403, 429)
CATEGORIES = [
    "Cooking-Essentials/Commodities/Sugar",
    "Cooking-Essentials/Commodities/Rice",
    "Cooking-Essentials/Commodities/Pulses",
    "Cooking-Essentials/Commodities/Flour/White-Flour-and-Whole-Wheat-Flour",
    "Cooking-Essentials/Commodities/Oil-and-Ghee/Cooking-Oil",
    "Cooking-Essentials/Commodities/Oil-and-Ghee/Banaspati",
    "Cooking-Essentials/Cooking-Ingredients/Spices-and-Herbs/Salt-and-Pepper",
    "Grocery/Tea-and-Coffee/Tea",
    "Dairy/Milk/UHT-and-Pasteurized-Milk",
    "Dairy/Eggs/Plain-Eggs",
    "Bakery/Breads-and-Buns/Breads",
    "Fresh-Food/Fruits-And-Vegetables/Fresh-Vegetables",
    "Fresh-Food/Meat/Chicken",
    "Fresh-Food/Meat/Beef",
]
PRODUCTS_RE = re.compile(r"/api/client/categories/\d+/products\?.*includeFacets=false")
MAX_SCROLLS = 3000
IDLE_SCROLLS = 40  # give up after this many scrolls bring no new page
SCROLL_STEP = 600  # pixels; bigger jumps overshoot the point that loads the next page


class Blocked(RuntimeError):
    """The site refused a request, so the whole run stops."""


def sitemap_categories(xml: str) -> list[str]:
    """Category paths: food as 'A/B', non-food as 'nonfood/A/B'."""
    found = set()
    for loc in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml):
        match = re.match(r"https://www\.metro-online\.pk/(nf_shopping/)?store/(.+)", loc)
        if match:
            prefix = "nonfood/" if match[1] else ""
            found.add(prefix + html.unescape(match[2]).strip("/"))
    return sorted(found)


def category_url(category: str) -> str:
    if category.startswith("nonfood/"):
        return SITE + "nf_shopping/store/" + category.removeprefix("nonfood/")
    return BASE + category


def parse(payload: dict, today, url: str) -> dict:
    """Return {variant_id: Row} for the priced, in-stock products in one API response."""
    rows = {}
    for item in payload.get("data") or []:
        price = item.get("effective_price") or item.get("price")
        if price and price > 0 and item.get("is_in_stock", True):
            rows[item["variant_id"]] = Row(
                NAME, today.isoformat(), item["store_city_name"], item["variant_name"].strip(),
                float(price), "", "shelf", url)
    return rows


def read_category(page, url, pause_ms) -> list[bytes]:
    """Open one category and scroll until the last page of products has arrived."""
    responses = []

    def keep(response):
        if PRODUCTS_RE.search(response.url):
            responses.append(response)
        elif "/api/client/" in response.url and response.status in BLOCKED:
            responses.append(response)

    page.on("response", keep)
    try:
        main = page.goto(url, timeout=90_000)
        if main and main.status in BLOCKED:
            raise Blocked(f"HTTP {main.status} for {url}")
        if not main or not main.ok:
            raise RuntimeError(f"HTTP {main.status if main else '?'}")  # no retry on a block
        if not responses:
            page.wait_for_event(
                "response", lambda r: bool(PRODUCTS_RE.search(r.url)), timeout=30_000)
        idle, seen = 0, 0
        for _ in range(MAX_SCROLLS):
            if len(responses) > seen:
                seen, idle = len(responses), 0
                if responses[-1].status in BLOCKED:
                    raise Blocked(f"HTTP {responses[-1].status} for {url}")
                if not responses[-1].ok:
                    break
                if not json.loads(responses[-1].body()).get("nextPage"):
                    break
                page.wait_for_timeout(pause_ms())  # space out the product requests
            elif idle >= IDLE_SCROLLS:
                log.warning("%s stopped before the last page", url)
                break
            at_bottom = page.evaluate("innerHeight + scrollY >= document.body.scrollHeight - 5")
            if at_bottom:
                page.evaluate("scrollTo(0, 0)")  # pass the loading point again
            else:
                page.mouse.wheel(0, SCROLL_STEP)
            page.wait_for_timeout(500)
            idle += 1
        for response in responses:
            if not response.ok:
                raise RuntimeError(f"product request returned HTTP {response.status}")
        return [response.body() for response in responses]
    finally:
        page.remove_listener("response", keep)


def run(session, save_raw, today, full=False) -> list[Row]:
    from playwright.sync_api import sync_playwright

    def pause_ms():
        return int(random.uniform(*session.delay) * 1000)

    categories = CATEGORIES
    if full:
        xml = session.get(SITEMAP).text
        save_raw("sitemap.xml", xml.encode("utf-8"))
        categories = sitemap_categories(xml)
        log.info("sitemap lists %d category pages", len(categories))
        if not categories:
            raise ValueError("no categories in the sitemap")

    rows, failed, short = {}, [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=session.user_agent)
        # Skip pictures and fonts: we do not use them and they cost the site bandwidth.
        page.route("**/*", lambda route: route.abort()
                   if route.request.resource_type in ("image", "media", "font")
                   else route.continue_())
        for position, category in enumerate(categories, 1):
            url = category_url(category)
            try:
                if not session.allowed(url):
                    raise PermissionError("robots.txt disallows this page")
                page.wait_for_timeout(pause_ms())
                found, listed, total = {}, set(), 0
                for number, body in enumerate(read_category(page, url, pause_ms), 1):
                    save_raw(f"{category.replace('/', '_')}_p{number}.json", body)
                    payload = json.loads(body)
                    total = payload.get("total") or total
                    listed.update(item["variant_id"] for item in payload.get("data") or [])
                    found.update(parse(payload, today, url))
                if len(listed) < total:
                    short.append(f"{category} ({len(listed)}/{total})")
                log.info("%d/%d %s: %d listed of %d, %d in stock",
                         position, len(categories), category, len(listed), total, len(found))
                rows.update(found)
            except Blocked:
                raise
            except Exception as exc:  # one broken category must not lose the others
                log.error("category %s failed: %s", category, str(exc).splitlines()[0])
                failed.append(category)
        browser.close()
    if short:
        log.warning("%d categories incomplete: %s", len(short), ", ".join(short))
    if failed:
        log.warning("%d categories failed: %s", len(failed), ", ".join(failed))
    if len(failed) > len(categories) // 3:
        raise RuntimeError(f"{len(failed)} of {len(categories)} categories failed")
    return list(rows.values())
