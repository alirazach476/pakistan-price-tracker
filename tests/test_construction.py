import io

import openpyxl

from pipeline import construction


def book(rows, title="Sheet1") -> bytes:
    workbook = openpyxl.Workbook()
    workbook.active.title = title
    for row in rows:
        workbook.active.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def test_construction_prices_skip_missing_and_fuel_columns():
    content = book([["Urban prices"], ["November, 2026"],
                    ["Names of Urban Centers", "Bricks\n(1000)", "Cement\n(local)\n(50kg\nbag)", "Petrol Super"],
                    ["Lahore", "-", 1659.51, 320], [None, None, None, None]])
    table = construction.parse_construction(content, "Urban")
    assert table.values.tolist() == [["2026-11-01", "Urban", "Lahore", "Cement", "50 kg bag", "Material", 1659.51]]


def test_fossil_fuels_keep_recent_months():
    names = list(construction.FOSSILS)
    head = [None, *[n + " **" if n == "Coal, South African" else n for n in names]]
    content = book([head, ["1999M01", *[1] * len(names)], ["2026M11", "…", *[2.5] * (len(names) - 1)]], "Monthly Prices")
    table = construction.parse_fossils(content)
    assert set(table.date) == {"2026-11-01"}
    assert len(table) == len(names) - 1  # the missing value is left out
    assert "Coal, South African" in set(table.commodity)
