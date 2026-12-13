"""Pakistan Bureau of Statistics weekly SPI annex: item prices (food and fuel) by city."""
import io
import logging
import re
from datetime import date, timedelta

import openpyxl
import requests
from bs4 import BeautifulSoup

from . import Row

log = logging.getLogger(__name__)
NAME = "pbs_spi"
INDEX_URL = "https://www.pbs.gov.pk/price-statistics/"
ANNEX_URL = "https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_{:%d.%m.%Y}.xlsx"
ANNEX_RE = re.compile(r"Annex_(\d{2})\.(\d{2})\.(\d{4})\.xlsx$", re.I)
CITY_RE = re.compile(r"^(.+?)\s*\(\d{2}\)$")


def latest_annex(html: str):
    found = []
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        match = ANNEX_RE.search(a["href"])
        if match:
            d, m, y = map(int, match.groups())
            found.append((date(y, m, d), a["href"]))
    if not found:
        raise ValueError("no SPI annex link found on the PBS page")
    return max(found)


def parse(content: bytes, week: date, url: str) -> list[Row]:
    """Appendix-A repeats a header row of cities, each spanning MIN, AVG and MAX columns."""
    workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    rows, cities = [], {}
    for cells in workbook["Appendix-A"].iter_rows(values_only=True):
        if not cells:
            continue
        if cells[0] == "SL.":
            cities = {}
            for i, value in enumerate(cells):
                match = CITY_RE.match(str(value or "").strip())
                if match:
                    cities[i] = match.group(1)
            continue
        if len(cells) < 3 or not isinstance(cells[0], int):
            continue
        name, unit = cells[1], cells[2]
        if not isinstance(name, str) or not isinstance(unit, str):
            continue  # the column-number row
        for start, city in cities.items():
            for offset, price_type in enumerate(("min", "avg", "max")):
                value = cells[start + offset] if start + offset < len(cells) else None
                if isinstance(value, (int, float)) and value > 0:  # 0 / "N.A." = not quoted
                    rows.append(Row(NAME, week.isoformat(), city, name.strip(), float(value),
                                    unit.strip(), price_type, url))
    if not rows:
        raise ValueError(f"no prices parsed from {url}; the annex layout may have changed")
    return rows


def run(session, save_raw, today, backfill_weeks=0) -> list[Row]:
    index = session.get(INDEX_URL)
    save_raw("index.html", index.content)
    week, url = latest_annex(index.text)
    rows = []
    for n in range(backfill_weeks + 1):
        day = week - timedelta(weeks=n)
        address = url if n == 0 else ANNEX_URL.format(day)
        try:
            response = session.get(address)
        except requests.HTTPError as exc:
            if n == 0:
                raise
            # Holiday weeks are published under a different day.
            log.warning("no annex for %s: %s", day, exc)
            continue
        save_raw(f"annex_{day.isoformat()}.xlsx", response.content)
        rows += parse(response.content, day, address)
    return rows
