import csv
import io
from datetime import date

import openpyxl
import pytest

from pipeline.scrapers import forex, metro, naheed, pbs_spi
from pipeline.storage import LocalStorage, get_storage

TODAY = date(2026, 12, 8)


def annex(rows):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Appendix-A"
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_pbs_reads_each_city_block_and_skips_missing_values():
    content = annex([
        ["SL.", None, None, "Lahore (05)", None, None, "National Average"],
        [1, 2, 3, 4, 5, 6, 7],
        [1, "Sugar Refined", "1 Kg", 140, 141.5, 143, 999],
        ["SL.", None, None, "Quetta (16)", None, None],
        [1, "Sugar Refined", "1 Kg", 0, "N.A.", 150],
    ])
    rows = pbs_spi.parse(content, date(2026, 12, 3), "u")
    assert [(r.city, r.price_type, r.price) for r in rows] == [
        ("Lahore", "min", 140), ("Lahore", "avg", 141.5), ("Lahore", "max", 143),
        ("Quetta", "max", 150),
    ]


def test_pbs_fails_loudly_on_changed_layout():
    with pytest.raises(ValueError):
        pbs_spi.parse(annex([["something else"]]), date(2026, 12, 3), "u")


def test_pbs_picks_the_newest_annex():
    html = '<a href="/Annex_26.11.2026.xlsx">a</a><a href="/Annex_03.12.2026.xlsx">b</a>'
    assert pbs_spi.latest_annex(html) == (date(2026, 12, 3), "/Annex_03.12.2026.xlsx")


def test_forex_uses_open_market_row_not_remittance():
    html = """<table>
    <tr><td>US Dollar DD</td><td>USD-DD</td><td>277.4</td><td>280.6</td></tr>
    <tr><td>US Dollar</td><td>USD</td><td>278.5</td><td>280.75</td></tr></table>"""
    assert [(r.price_type, r.price) for r in forex.parse(html, TODAY)] == [
        ("buy", 278.5), ("sell", 280.75)]


def test_naheed_takes_current_price_not_old_price():
    html = """<ul><li class="product-item"><a class="product-item-link" href="/a">Sugar 1kg</a>
    <span data-price-type="oldPrice" data-price-amount="200"></span>
    <span data-price-type="finalPrice" data-price-amount="180"></span></li></ul>
    <p class="toolbar-amount">Items <span>1</span> - <span>32</span> of <span>51</span></p>"""
    assert [r.price for r in naheed.parse(html, TODAY, "u")] == [180]
    assert naheed.page_count(html) == 2


def test_metro_uses_effective_price_and_skips_out_of_stock():
    def item(variant, price, stock=True):
        return {"variant_id": variant, "variant_name": f"Sugar {variant}", "price": 200,
                "effective_price": price, "store_city_name": "Lahore", "is_in_stock": stock}

    rows = metro.parse({"data": [item(1, 180), item(2, 150, stock=False)]}, TODAY, "u")
    assert [(r.city, r.price) for r in rows.values()] == [("Lahore", 180)]


def test_metro_reads_food_and_non_food_categories_from_sitemap():
    site = "https://www.metro-online.pk/"
    xml = "".join(f"<loc>{site}{path}</loc>" for path in (
        "store/Dairy/Milk", "nf_shopping/store/Mobile-and-Tablets/Mobiles",
        "category/Dairy", "detail/x", "store/Dairy/Milk"))
    found = metro.sitemap_categories(xml)
    assert found == ["Dairy/Milk", "nonfood/Mobile-and-Tablets/Mobiles"]
    assert [metro.category_url(c) for c in found] == [
        site + "store/Dairy/Milk", site + "nf_shopping/store/Mobile-and-Tablets/Mobiles"]


def test_storage_never_overwrites(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.put("raw/x", b"1")
    with pytest.raises(FileExistsError):
        storage.put("raw/x", b"2")


def test_partial_r2_config_is_an_error(monkeypatch):
    monkeypatch.setenv("R2_BUCKET", "b")
    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY", "R2_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError):
        get_storage()


def test_every_mapped_product_points_to_a_known_item():
    with open("mapping/dim_item.csv", encoding="utf-8") as f:
        items = {r["item_key"] for r in csv.DictReader(f)}
    with open("mapping/map_product.csv", encoding="utf-8") as f:
        assert all(r["item_key"] in items and float(r["pack_size"]) > 0 for r in csv.DictReader(f))
