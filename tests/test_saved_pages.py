from pipeline import saved_pages


def test_saved_category_page_gives_name_size_and_price():
    page = ('<div>Delivery to</div><div>Dream Garden, Lahore</div>'
            '<span>Home</span><span>&gt;</span><span>ULTRA FRESH</span><span>&gt;</span>'
            '<span>BEEF</span><h1>BEEF</h1>'
            '<div id="product-item-7"><p>Best Seller</p><p>Fresh Beef Qeema</p><p>Per Kg</p>'
            '<span>Rs.</span><span>1,349.00</span></div>')
    rows = saved_pages.parse(page)
    assert [(r["id"], r["name"], r["description"], r["price"], r["section"], r["city"])
            for r in rows] == [("7", "Fresh Beef Qeema", "Per Kg", 1349.0, "BEEF",
                                "Dream Garden, Lahore")]


def test_three_level_and_one_level_breadcrumbs():
    card = '<div id="product-item-1"><p>A</p><p>1Pcs</p><span>Rs.</span><span>5.00</span></div>'
    deep = ('<p>Home</p><p>&gt;</p><p>NON FOOD</p><p>&gt;</p><p>STATIONERY</p><p>&gt;</p>'
            '<p>BALL POINT</p><h1>BALL POINT</h1>')
    row = saved_pages.parse(deep + card)[0]
    assert (row["category"], row["section"]) == ("NON FOOD", "BALL POINT")
    row = saved_pages.parse('<p>Home</p><p>&gt;</p><p>DRY FRUITS</p><h1>DRY FRUITS</h1>' + card)[0]
    assert (row["category"], row["section"]) == ("DRY FRUITS", "DRY FRUITS")
