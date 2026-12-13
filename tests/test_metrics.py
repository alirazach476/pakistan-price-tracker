import numpy as np
import pandas as pd
import pytest

from pipeline import catalogue, metrics


def rows(data):
    return pd.DataFrame(data, columns=["date", "city", "item_key", "price"]).assign(date=lambda d: pd.to_datetime(d.date))


def test_index_keeps_the_change_across_a_gap():
    months = pd.date_range("2026-01-01", periods=3, freq="MS")
    table = pd.DataFrame({"a": [100.0, np.nan, 144.0]}, index=months)
    assert metrics.index(table).iloc[-1] == pytest.approx(144)


def test_food_index_waits_for_enough_items():
    months = pd.date_range("2026-01-01", periods=3, freq="MS")
    table = pd.DataFrame({"a": [1.0, 2, 3], "b": [np.nan, 2, 3], "c": [np.nan, np.nan, 3]}, index=months)
    assert metrics.settled(table).index[0] == months[1]


def test_basket_only_holds_items_every_city_reports_every_time():
    table = metrics.basket(rows([("2026-01-01", "X", "a", 10), ("2026-01-01", "Y", "a", 20), ("2026-01-01", "X", "b", 5),
                                 ("2026-01-08", "X", "a", 11), ("2026-01-08", "Y", "a", 21), ("2026-01-08", "Y", "b", 5)]))
    assert table.attrs["items"] == ["a"]
    assert table.loc["2026-01-08", "Y"] == 21


def test_contributions_add_up_to_the_basket_change():
    prices = rows([("2026-01-01", "X", "a", 60), ("2026-01-01", "X", "b", 40), ("2026-01-08", "X", "a", 66), ("2026-01-08", "X", "b", 38)])
    parts = metrics.contributions(prices, {"a": "A", "b": "B"}, pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-08"))
    assert parts.to_dict() == pytest.approx({"A": 6, "B": -2})


def test_part_months_are_left_out():
    weeks = pd.to_datetime(["2026-01-01", "2026-01-08", "2026-02-05"])
    assert list(metrics.month_means(pd.DataFrame({"a": [1.0, 3.0, 9.0]}, index=weeks)).a) == [2.0]


def test_match_key_ignores_order_and_size_but_not_strength():
    assert catalogue.match_key("Shan Achar Gosht Masala 50Gm") == catalogue.match_key("SHAN MASALA ACHAR GOSHT 50 GM")
    assert catalogue.match_key("Panadol 500mg Syrup 60ml") != catalogue.match_key("Panadol 250mg Syrup 60ml")


def test_shops_sharing_the_lowest_price_count_as_a_tie():
    table = pd.DataFrame({"match_id": ["m"] * 3, "price": [100.0, 100.0, 120.0], "shop": ["A", "B", "C"], "product_name": ["p"] * 3,
                          "category_group": ["g"] * 3})
    assert catalogue.matches(table).iloc[0].tie


def test_baby_weight_and_model_numbers_are_not_pack_sizes():
    table = pd.DataFrame({"product_name": ["Molfix Diapers 7-14 Kg 25 Pcs", "Walking stick ky920l", "Nexton diaper care cream 75ml", "Atta 10kg"],
                          "pack_size": [14, 920, 0.075, 10]})
    assert list(catalogue.packed(table)) == [False, False, True, True]


def test_matches_report_the_cheapest_shop():
    table = pd.DataFrame({"match_id": ["m", "m", None], "price": [120.0, 100.0, 5.0], "shop": ["A", "B", "A"], "product_name": ["p"] * 3,
                          "category_group": ["g"] * 3})
    found = catalogue.matches(table).iloc[0]
    assert (found.cheapest, found.low, found.high, round(found.gap_pct)) == ("B", 100, 120, 20)
