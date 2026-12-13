from datetime import date

import pytest

from pipeline.scrapers import occ
from pipeline.units import parse_pack


@pytest.mark.parametrize("name, expected", [
    ("FINE LIFE WHITE SUGAR 1KG", (1, "kg")),
    ("White Sugar per 500GM", (0.5, "kg")),
    ("Gurr per KG", (1, "kg")),
    ("NL Mix Daal Family Pack 500GM x 5", (2.5, "kg")),
    ("Dalda Cooking Oil 1L x5", (5, "l")),
    ("Olpers Procal 1LX12", (12, "l")),
    ("Olpers Milk 250ML x27", (6.75, "l")),
    ("Seasons Cooking Oil Plus 1L (Pack of 5)", (5, "l")),
    ("Ok Eggs White - North x 30", (30, "piece")),
    ("Menu Eggs 12", (12, "piece")),
    ("Vital Tea Bag 50 Pcs", (50, "piece")),
    ("Ok White Chana Big 7-8mm Whole", None),
    ("Bunny Sandwich Bread Large", None),
    ("NESTLE MILKPAK MILK FULL CREAM 1 LTR- CARTON", None),
])
def test_parse_pack(name, expected):
    assert parse_pack(name) == expected


def test_occ_converts_minor_units_and_skips_out_of_stock():
    def item(stock):
        return {"name": "K&#038;N Kabab", "is_in_stock": stock, "permalink": "p",
                "prices": {"price": "106000", "currency_minor_unit": 2}}

    rows = occ.parse([item(True), item(False)], date(2026, 12, 8), "u")
    assert [(r.product_name, r.price, r.city) for r in rows] == [("K&N Kabab", 1060.0, "Islamabad")]


def test_exchange_rates_are_converted_to_rupees():
    from pipeline import exchange

    def row(country, date, value):
        return {"country": {"id": country}, "date": date, "value": value}

    payload = [{}, [row("PAK", "2026M08", 280.0), row("PAK", "2026M09", None),
                    row("PAK", "2005", 59.5), row("SAU", "2026M08", 3.5),
                    row("DEU", "2026M08", 1.95583 * 0.8), row("ARE", "2026M07", 3.67)]]
    assert exchange.parse(payload) == [("usd", "2026-08-15", 280.0), ("eur", "2026-08-15", 350.0),
                                       ("sar", "2026-08-15", 80.0)]
