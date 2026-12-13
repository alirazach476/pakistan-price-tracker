from pipeline import pharmacies


def test_dwatson_card_gives_name_price_and_stated_total():
    page = ('<div class="toolbar"><span class="toolbar-number">1</span>'
            '<span class="toolbar-number">12</span><span class="toolbar-number">122</span></div>'
            '<ol><li class="item product product-item"><div id="product-item-info_19385">'
            '<strong class="product-item-name"><a class="product-item-link" href="https://dwatson.pk/a.html">'
            ' Angel Puff </a></strong><span data-price-amount="900"></span></div></li></ol>')
    items, total = pharmacies.dwatson_items(page)
    assert total == 122
    assert items == [{"id": "19385", "name": "Angel Puff", "price": 900.0,
                      "url": "https://dwatson.pk/a.html", "available": True}]


def test_dawaai_box_gives_name_size_and_shown_price():
    page = ('<ul><li><a href="https://dawaai.pk/medicine/arnil-1-34352.html"><span>10% Off</span>'
            '<p>Arnil</p><p>Brookes</p><p>Pack Size: 2x10\'s</p><p>Rs 68</p><p>Rs 75</p></a></li>'
            '<li><a href="https://dawaai.pk/medicine/other-5.html"><p>Other</p><p>Rs 10</p></a></li></ul>')
    items = pharmacies.dawaai_items(page)
    first = items[0]
    assert (first["id"], first["name"], first["description"], first["price"], first["original"]) == (
        "34352", "Arnil", "2x10's", 68.0, 75.0)
    assert len(items) == 2
