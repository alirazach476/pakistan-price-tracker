"""Forex.pk open-market USD buying and selling rate."""
from bs4 import BeautifulSoup

from . import Row

NAME = "forex"
URL = "https://www.forex.pk/open_market_rates.asp"


def parse(html: str, today, url: str = URL) -> list[Row]:
    for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
        cells = [c.get_text(strip=True) for c in tr.find_all("td", recursive=False)]
        # Exact symbol match: USD-DD and USD-TT are remittance rates, not open market.
        if len(cells) >= 4 and cells[1] == "USD":
            buy, sell = float(cells[2]), float(cells[3])
            if not 0 < buy <= sell:
                raise ValueError(f"implausible USD rate: buy={buy} sell={sell}")
            return [Row(NAME, today.isoformat(), "", "USD", value, "1 USD", kind, url)
                    for kind, value in (("buy", buy), ("sell", sell))]
    raise ValueError("USD row not found; the page layout may have changed")


def run(session, save_raw, today) -> list[Row]:
    response = session.get(URL)
    save_raw("open_market_rates.html", response.content)
    return parse(response.text, today)
