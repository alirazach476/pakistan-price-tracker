from pipeline import bikes


def test_bike_page_prices_are_read_in_rupees():
    text = ("Home | Bike Prices | Honda\n2 models \u2014 tick up to 3\nBike Model\nPrice\nCompare\n"
            "Honda CD 70\n\nPKR 1.60 Lacs\n\nFind used Honda CD 70\n"
            "Honda CB 125F\n\nPKR 3.97 Lacs\n\nFind used Honda CB 125F\n"
            "Browse More New Bikes\nHonda bikes (11+)\n")
    stated, rows = bikes.parse(text)
    assert stated == 2
    assert rows == [{"model": "Honda CD 70", "price": 160000},
                    {"model": "Honda CB 125F", "price": 397000}]


def test_bikes_over_one_crore_are_read():
    text = "1 model\nCompare\nBMW S1000RR\nPKR 1.26 Crores\n"
    assert bikes.parse(text) == (1, [{"model": "BMW S1000RR", "price": 12600000}])


def test_car_pages_with_several_model_tables_are_read():
    text = ("3 variants across 2 models\nJump to:\nAqua\nVariant\nEx-Factory Price\nCompare\n"
            "Toyota Aqua X\nPKR 42.00 Lacs\nGet On Road Price\nToyota Aqua Z\nPKR 45.00 Lacs\n"
            "Toyota Camry 2026 Prices\nVariant\nEx-Factory Price\nCompare\n"
            "Toyota Camry X\nPKR 2.39 Crores\nBrowse More New Cars\n")
    stated, rows = bikes.parse(text)
    assert stated == 3
    assert [r["price"] for r in rows] == [4200000, 4500000, 23900000]
