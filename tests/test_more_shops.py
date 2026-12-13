import pandas as pd

from pipeline import build_dataset, more_shops, shops


def test_woo_card_reads_sale_and_old_price():
    html = ('<li class="product outofstock"><a href="u"><h2>Nuggets</h2><span class="price">'
            '<del><span class="woocommerce-Price-amount">₨ 1,310</span></del>'
            '<ins><span class="woocommerce-Price-amount">₨ 1,100</span></ins></span></a></li>')
    [card] = more_shops.woo_cards(html)
    assert (card["price"], card["original"], card["available"]) == (1100.0, 1310.0, False)


def test_tehzeeb_embedded_items():
    tz = '[{"item_id":"TZ-1","item_name":"Cake","index":0,"price":3100.0,"item_category":"Cakes"}]'
    assert more_shops.tehzeeb_items(tz) == [
        {"id": "TZ-1", "name": "Cake", "price": 3100.0, "category": "Cakes"}]


def test_new_shops_stay_out_of_the_default_run():
    shops.register_more()
    assert set(more_shops.RUNNERS) <= set(shops.SHOPS)
    assert not set(more_shops.RUNNERS) & set(shops.DEFAULT_SHOPS)


def test_bundukhan_reads_the_pages_own_sizes_only():
    page = (r'{\"item_id\":\"9\",\"item_name\":\"Bun\",\"price\":\"[\\\"85\\\"]\"}'
            r'{\"item_id\":\"80\",\"item_name\":\"Halwa\",\"item_slug\":\"Halwa\",\"prices\":['
            r'{\"price\":550,\"pretty_price\":\"Rs. 550\",\"size\":\"250 gm\"},'
            r'{\"price\":1095,\"pretty_price\":\"Rs. 1,095\",\"size\":\"500 gm\"}]}')
    found = more_shops.bundukhan_items(page, "Halwa")
    assert [(i["name"], i["price"]) for i in found] == [("Halwa 250 gm", 550.0), ("Halwa 500 gm", 1095.0)]


def test_dataset_skips_zero_prices(tmp_path):
    path = tmp_path / "x.json"
    path.write_text('[{"name": "Free gift", "price": 0, "url": "u/a"},'
                    ' {"name": "Cable", "price": 5.0, "url": "u/b"}]', encoding="utf-8")
    read = build_dataset.listed_records("priceoye", "Online")
    assert [r["product_name"] for r in read(path, "2026-12-08", {})] == ["Cable"]


def test_bundukhan_reads_a_single_size_product():
    page = (r'{\"item_id\":\"7\",\"item_name\":\"Kabab\",\"item_slug\":\"Kabab\",\"prices\":['
            r'{\"price\":1290,\"pretty_price\":\"Rs. 1,290\",\"size\":null}]}')
    assert [(i["name"], i["price"]) for i in more_shops.bundukhan_items(page, "Kabab")] == [("Kabab", 1290.0)]


def test_item_prices_keeps_only_the_latest_name_and_price():
    frame = pd.DataFrame({"collection_date": ["2026-12-09", "2026-12-08"], "platform": ["a", "a"],
                          "product_id": ["1", "1"], "product_name": ["Tea", "Tea"],
                          "selling_price": [110.0, 100.0], "availability": [True, True]})
    assert build_dataset.item_prices([frame]).to_dict("records") == [
        {"shop": "a", "item_name": "Tea", "price": 110.0}]
