import json

from pipeline import finish, shops


def test_vegas_card_reads_sale_and_regular_price():
    html = ('<article class="product-card"><a href="/pd/b/p"><p>Brand</p><h3>Mascara</h3>'
            "<span>Sale price </span>Rs. 1,680<span>Regular price </span>Rs. 2,800</a></article>")
    [card] = shops.vegas_cards(html)
    assert (card["name"], card["brand"], card["price"], card["original"], card["url"]) == (
        "Mascara", "Brand", 1680.0, 2800.0, "https://www.vegas.pk/pd/b/p")


def test_ld_products_lists_variants_and_drops_reviews():
    group = {"@type": "ProductGroup", "brand": {"name": "C"},
             "review": [{"author": "A Person"}],
             "hasVariant": [{"sku": "1", "name": "Sand",
                             "offers": {"price": 2660, "availability": "x/InStock"}},
                            {"sku": "2", "name": "Beige",
                             "offers": {"price": "100", "availability": "x/OutOfStock"}}]}
    found = shops.ld_products(f'<script type="application/ld+json">{json.dumps(group)}</script>')
    assert [(p["id"], p["price"], p["available"]) for p in found] == [
        ("1", 2660.0, True), ("2", 100.0, False)]
    assert "A Person" not in json.dumps(found)


def test_finished_pass_starts_again(tmp_path, monkeypatch):
    class Session:
        def get(self, url):
            return type("R", (), {"text": ""})()

    monkeypatch.setattr(shops, "STATE", tmp_path)
    monkeypatch.setattr(shops, "PAGE_BUDGET", 2)
    shops.product_pages("x", Session(), lambda *a: None, ["a", "b", "c"])
    assert shops.done_list("x") == {"a", "b"}
    shops.product_pages("x", Session(), lambda *a: None, ["a", "b", "c"])
    assert shops.done_list("x") == set()


def test_watched_pages_are_read_every_run(tmp_path, monkeypatch):
    read = []

    class Session:
        def get(self, url):
            read.append(url)
            return type("R", (), {"text": ""})()

    monkeypatch.setattr(shops, "STATE", tmp_path)
    monkeypatch.setattr(shops, "PAGE_BUDGET", 2)
    for _ in range(2):
        shops.product_pages("x", Session(), lambda *a: None, ["a", "w", "b", "c"], ["w"])
    assert read == ["w", "a", "w", "b"]
    assert shops.done_list("x") == {"a", "b"}


def test_size_buttons_give_the_price_when_the_page_says_zero():
    html = ('<input class="detail-page-options" type="radio" value="1 Kg Sweets,3140"/>'
            '<input class="detail-page-options" type="radio" value="2 Kg Sweets,6280"/>'
            '<input class="detail-page-options" type="checkbox" value="Card,100"/>')
    found = shops.priced_options(html, {"name": "Box", "price": 0.0})
    assert [(p["name"], p["price"]) for p in found] == [
        ("Box - 1 Kg Sweets", 3140.0), ("Box - 2 Kg Sweets", 6280.0)]


def test_finish_retries_a_dropped_connection_but_not_a_refusal():
    calls = []

    def flaky(name, session, save):
        calls.append(name)
        if len(calls) < 3:
            raise RuntimeError("connection lost")

    def refused(name, session, save):
        calls.append(name)
        raise PermissionError("HTTP 403")

    assert finish.complete("a", flaky, None, sleep=lambda s: None)
    assert not finish.complete("b", refused, None, sleep=lambda s: None)
    assert calls == ["a", "a", "a", "b"]


def test_vegas_keeps_cosmetics_and_drops_clothing_and_watches():
    base = "https://www.vegas.pk/pd/"
    keep = ["nivea-pakistan/nivea-soft-cream", "ideas-by-gul-ahmed/gul-ahmed-perfume-30ml",
            "essence/essence-top-coat", "rude-pakistan/brush-hair-dressing"]
    drop = ["negative-apparel-in-pakistan/floral-top", "ideas-by-gul-ahmed/lawn-unstitched-suit",
            "citizen-watches/citizen-nj0150", "essence/essence-cosmetic-bag"]
    assert all(shops.is_cosmetic(base + u) for u in keep)
    assert not any(shops.is_cosmetic(base + u) for u in drop)


def test_vegas_lists_skip_clothing_and_keep_cosmetics():
    from pipeline import vegas_lists

    base = "https://www.vegas.pk/cl/"
    keep = ["lipsticks", "hair-brushes-and-comb", "vitamino-color-range", "body-wash-and-shower-gel",
            "earth", "Makeup%20Sponges", "nail-polish", "deals-and-bundles"]
    drop = ["bra", "men-watches", "shoulder-bags", "printed-linen-suit", "diapers", "earrings"]
    assert all(vegas_lists.wanted_list(base + s) for s in keep)
    assert not any(vegas_lists.wanted_list(base + s) for s in drop)
