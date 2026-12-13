"""Construction material and fossil fuel prices: python -m pipeline.construction

Pakistan Bureau of Statistics: prices by city of building materials and daily wages. PBS
overwrites these files each month, so only the latest month is online; each run keeps the raw
file and adds its month to the CSV.
World Bank Commodity Price Data ("Pink Sheet"): international coal, crude oil and natural gas,
monthly, in US dollars. These are not Pakistani pump or depot prices. Credit the World Bank.
"""
import io
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

from .http import PoliteSession
from .storage import get_storage

PBS = "https://www.pbs.gov.pk/wp-content/uploads/2020/07/"
FILES = {"Urban": PBS + "Urbn-Construction-13.xlsx", "Rural": PBS + "Rural-Construction-14.xlsx"}
PINK = ("https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/"
        "CMO-Historical-Data-Monthly.xlsx")
BUILD_FILE = Path("external/pbs_construction/prices.csv")  # under data/
FOSSIL_FILE = Path("external/worldbank/fossil_fuels_monthly.csv")
# column heading starts with -> (item, unit, group)
ITEMS = {
    "Bricks": ("Bricks, first class", "1,000 bricks", "Material"),
    "Cement Blocks": ("Cement blocks 6x8x12 in", "100 blocks", "Material"),
    "Bajri": ("Bajri (gravel)", "truck of 100 cft", "Material"),
    "Sand": ("Sand", "truck of 100 cft", "Material"),
    "Cement (local)": ("Cement", "50 kg bag", "Material"),
    "Iron bars": ("Iron bars, 1/2 in grade 40", "tonne", "Material"),
    "Synthetic Enamel": ("Enamel paint", "3.64 litre tin", "Material"),
    "Painter": ("Painter", "day", "Labour"),
    "Mason": ("Mason", "day", "Labour"),
    "Labour": ("Unskilled labourer", "day", "Labour"),
    "Plumber": ("Plumber", "day", "Labour"),
    "Electrician": ("Electrician", "point", "Labour"),
    "Carpenter": ("Carpenter", "day", "Labour"),
}  # petrol and diesel are in the files too, but the weekly PBS data already has them
# Pink Sheet column -> (name, unit, kind)
FOSSILS = {
    "Crude oil, average": ("Crude oil, average", "US$ per barrel", "Crude oil"),
    "Crude oil, Brent": ("Crude oil, Brent", "US$ per barrel", "Crude oil"),
    "Crude oil, WTI": ("Crude oil, WTI", "US$ per barrel", "Crude oil"),
    "Crude oil, Dubai": ("Crude oil, Dubai", "US$ per barrel", "Crude oil"),
    "Coal, Australian": ("Coal, Australian", "US$ per tonne", "Coal"),
    "Coal, South African": ("Coal, South African", "US$ per tonne", "Coal"),
    "Natural gas, US": ("Natural gas, US", "US$ per mmbtu", "Natural gas"),
    "Natural gas, Europe": ("Natural gas, Europe", "US$ per mmbtu", "Natural gas"),
    "Liquefied natural gas, Japan": ("LNG, Japan", "US$ per mmbtu", "Natural gas"),
}


# building materials traded on world markets, from the same Pink Sheet
WORLD_FILE = Path("external/worldbank/materials_monthly.csv")
WORLD = {
    "Aluminum": ("Aluminium", "US$ per tonne", "Metal"), "Iron ore, cfr spot": ("Iron ore", "US$ per dry tonne", "Metal"),
    "Copper": ("Copper", "US$ per tonne", "Metal"), "Lead": ("Lead", "US$ per tonne", "Metal"),
    "Tin": ("Tin", "US$ per tonne", "Metal"), "Nickel": ("Nickel", "US$ per tonne", "Metal"),
    "Zinc": ("Zinc", "US$ per tonne", "Metal"), "Logs, Cameroon": ("Timber logs", "US$ per cubic metre", "Timber"),
    "Sawnwood, Cameroon": ("Sawn timber", "US$ per cubic metre", "Timber"), "Plywood": ("Plywood", "US cents per sheet", "Timber"),
}


def parse_construction(content: bytes, area: str) -> pd.DataFrame:
    rows = list(openpyxl.load_workbook(io.BytesIO(content), data_only=True).worksheets[0].iter_rows(values_only=True))
    start = next(i for i, row in enumerate(rows) if str(row[0]).strip().startswith("Names of"))
    month = next(datetime.strptime(str(row[0]).strip(), "%B, %Y") for row in rows[:start]
                 if row[0] and str(row[0]).strip()[-4:].isdigit())
    columns = {}
    for position, heading in enumerate(rows[start]):
        name = " ".join(str(heading or "").split())
        match = next((value for key, value in ITEMS.items() if name.startswith(key)), None)
        if match:
            columns[position] = match
    out = []
    for row in rows[start + 1:]:
        city = str(row[0] or "").strip()
        for position, (item, unit, group) in columns.items():
            price = row[position]
            if city and isinstance(price, (int, float)) and price > 0:  # "-" means not reported
                out.append((f"{month:%Y-%m-%d}", area, city, item, unit, group, round(float(price), 2)))
    return pd.DataFrame(out, columns=["date", "area", "city", "item", "unit", "group", "price"])


def parse_fossils(content: bytes, since: int = 2004, series: dict = FOSSILS) -> pd.DataFrame:
    sheet = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)["Monthly Prices"]
    rows = list(sheet.iter_rows(values_only=True))
    head = next(i for i, row in enumerate(rows) if "Crude oil, Brent" in [str(c).strip() for c in row])
    names = [str(c or "").replace("*", "").strip() for c in rows[head]]
    out = []
    for row in rows[head + 1:]:
        label = str(row[0] or "")  # like 2026M11
        if "M" not in label or int(label[:4]) < since:
            continue
        for source, (name, unit, kind) in series.items():
            if source not in names:
                continue
            price = row[names.index(source)]
            if isinstance(price, (int, float)):
                out.append((f"{label[:4]}-{label[5:]}-01", name, unit, kind, round(float(price), 3)))
    return pd.DataFrame(out, columns=["date", "commodity", "unit", "kind", "price"])


def main(data=Path("data")) -> int:
    session, storage = PoliteSession(), get_storage()
    now = datetime.now()

    def fetch(folder, name, url):
        content = session.get(url).content
        storage.put(f"raw/{folder}/{now:%Y-%m-%d}/{now:%H%M%S}_{name}", content)  # raw first, then parse
        return content

    built = pd.concat([parse_construction(fetch("pbs_construction", f"{area.lower()}.xlsx", url), area)
                       for area, url in FILES.items()])
    path = data / BUILD_FILE
    if path.exists():  # keep earlier months
        earlier = pd.read_csv(path)
        built = pd.concat([earlier[~earlier.date.isin(built.date)], built])
    pink = fetch("worldbank_pink", "monthly.xlsx", PINK)
    for table, target in ((built, path), (parse_fossils(pink), data / FOSSIL_FILE),
                          (parse_fossils(pink, series=WORLD), data / WORLD_FILE)):
        if table.empty:
            raise ValueError(f"nothing parsed for {target.name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(target, index=False)
        print(f"{len(table)} rows -> {target} (latest {table.date.max()[:7]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
