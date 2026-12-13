"""Official inflation and recent daily exchange rates: python -m pipeline.recent

Inflation: World Bank Global Economic Monitor, all-items consumer price index (credit the World Bank).
Daily rates: fawazahmed0/exchange-api (CC0). These are market mid rates, not the official average.
"""
import json
from pathlib import Path

import pandas as pd

from .http import PoliteSession

CPI_URL = ("https://api.worldbank.org/v2/country/PAK/indicator/CPTOTSAXNZGY"
           "?source=15&format=json&per_page=1000&date=2004M01:2030M12")
# The project's documented address; it serves a robots.txt, which jsDelivr does not.
DAILY_URL = "https://{day}.currency-api.pages.dev/v1/currencies/usd.min.json"
CPI_FILE = Path("external/worldbank/cpi_yearly_change.csv")  # under data/
DAILY_FILE = Path("external/fx/daily_rates.csv")
CURRENCIES = ("USD", "EUR", "GBP", "SAR", "AED", "CNY")


def parse_cpi(payload: list) -> pd.DataFrame:
    rows = [(f"{r['date'][:4]}-{r['date'][5:]}-01", round(r["value"], 2)) for r in payload[1] if r["value"] is not None]
    return pd.DataFrame(sorted(rows), columns=["date", "change_pct"])


def rupees(payload: dict) -> dict:
    """Rupees per unit of each currency, from a table of units per US dollar."""
    per_dollar = payload["usd"]
    return {c: round(per_dollar["pkr"] / per_dollar[c.lower()], 4) for c in CURRENCIES}


def main(since="2026-08-01", root="data"):
    session, root = PoliteSession(delay=(0.5, 1.0), timeout=60), Path(root)
    cpi = parse_cpi(session.get(CPI_URL).json())
    (root / CPI_FILE).parent.mkdir(parents=True, exist_ok=True)
    cpi.to_csv(root / CPI_FILE, index=False)
    print(f"inflation: {len(cpi)} months, to {cpi.date.iloc[-1]}")

    path = root / DAILY_FILE
    kept = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["date", *CURRENCIES])
    missed = 0
    for day in pd.date_range(since, pd.Timestamp.now().normalize()).strftime("%Y-%m-%d"):
        if day in set(kept.date):
            continue
        try:
            row = {"date": day, **rupees(json.loads(session.get(DAILY_URL.format(day=day)).content))}
        except Exception:  # not every day is published
            missed += 1
            continue
        kept.loc[len(kept)] = row
    path.parent.mkdir(parents=True, exist_ok=True)
    kept.sort_values("date").to_csv(path, index=False)
    print(f"daily rates: {len(kept)} days, to {kept.date.max()}; {missed} days not available")


if __name__ == "__main__":
    main()
