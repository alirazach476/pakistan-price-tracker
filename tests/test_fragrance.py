from pipeline.fragrance import product


def test_product_reads_name_and_price_from_json_ld():
    page = ('<script type="application/ld+json">{"@graph": [{"@type": "Product", "name": "Marj",'
            ' "url": "https://scentnblush.com/product/marj", "sku": "SNB-MARJ",'
            ' "offers": {"@type": "Offer", "price": 9999}}]}</script>')
    assert product(page)["price"] == 9999
    assert product(page)["name"] == "Marj"
    assert product("<html></html>") is None
