"""Download monthly exchange rates in rupees: python -m pipeline.exchange

World Bank Global Economic Monitor, official rate, period average. Credit the World Bank.
The source quotes each currency against the US dollar, so only the dollar is a published
rupee rate; the others are calculated as (rupees per dollar) / (currency per dollar).
"""
from pathlib import Path

from .http import PoliteSession

URL = ("https://api.worldbank.org/v2/country/PAK;GBR;DEU;CHN;SAU;ARE/indicator/DPANUSLCU"
       "?source=15&format=json&per_page=5000&date=2004M01:2030M12")  # months, or it sends years
FILE = Path("external/worldbank/exchange_rates_monthly.json")  # under data/
# key: (name, country series, units of that series in one unit of the currency)
CURRENCIES = {
    "usd": ("US dollar", None, 1),
    "gbp": ("British pound", "GBR", 1),
    # Germany's series is still quoted in marks; 1 euro is fixed at 1.95583 marks.
    "eur": ("Euro", "DEU", 1.95583),
    "cny": ("Chinese yuan", "CHN", 1),
    "sar": ("Saudi riyal", "SAU", 1),
    "aed": ("UAE dirham", "ARE", 1),
}


def parse(payload: list) -> list[tuple[str, str, float]]:
    """(item_key, date, rupees per 1 unit); a month is dated the 15th, like WFP."""
    series: dict[str, dict[str, float]] = {}
    for row in payload[1]:
        if row["value"] is not None and "M" in row["date"]:
            date = f"{row['date'][:4]}-{row['date'][5:]}-15"
            series.setdefault(row["country"]["id"], {})[date] = float(row["value"])
    rupees = series.get("PAK", {})
    rates = []
    for key, (_, country, factor) in CURRENCIES.items():
        for date in sorted(rupees):
            per_dollar = 1 if country is None else series.get(country, {}).get(date)
            if per_dollar:
                value = rupees[date] if country is None else rupees[date] * factor / per_dollar
                rates.append((key, date, round(value, 4)))
    return rates


def main():
    response = PoliteSession(timeout=180).get(URL)
    payload = response.json()
    if payload[0].get("pages") != 1:
        raise ValueError("the reply is split into pages; raise per_page")
    rates = parse(payload)
    missing = set(CURRENCIES) - {key for key, _, _ in rates}
    if missing:
        raise ValueError(f"no rates for: {', '.join(sorted(missing))}")
    path = Path("data") / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    for key in CURRENCIES:
        months = [(date, value) for k, date, value in rates if k == key]
        print(f"{key}: {len(months)} months, {months[0][0]} to {months[-1][0]}, "
              f"latest {months[-1][1]}")


if __name__ == "__main__":
    main()
