"""Cached access to the warehouse, the shop catalogue and the pipeline's own records."""
import json
import os
import re
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

from pipeline import analysis, assistant, catalogue, recent
from pipeline import agents, photos
from pipeline import construction as build

ROOT = Path(__file__).resolve().parents[2]
WAREHOUSE = ROOT / analysis.WAREHOUSE
ASSETS = ROOT / "app" / "assets"
FUEL = ["petrol", "diesel", "lpg"]
CATEGORIES = {"staple": "Staples", "oil_fat": "Oil & ghee", "dairy_egg": "Dairy & eggs", "meat": "Meat",
              "vegetable": "Vegetables", "pulse": "Pulses", "beverage": "Tea", "fuel": "Fuel"}
SOURCES = {"pbs_spi": "Pakistan Bureau of Statistics", "wfp_hdx": "World Food Programme",
           "worldbank_gem": "World Bank", "forex": "Forex.pk"}
# Set PRICE_TRACKER_PUBLIC=1 wherever anyone else can open the app: shop prices are then left out,
# because several shops' terms, and the pages saved by hand, allow private use only.
PUBLIC = os.environ.get("PRICE_TRACKER_PUBLIC", "") not in ("", "0")


def ready() -> bool:
    return WAREHOUSE.exists()


def _stamp(*paths) -> tuple:
    return tuple(p.stat().st_mtime if p.exists() else 0 for p in paths)


@st.cache_data(show_spinner=False)
def _official(stamp):
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    prices = con.sql("""
        with every as (
            select date_key, item_key, city_key, source_key, price_type, unit_price_per_kg_or_l as price
            from gold.fact_price where not is_suspicious and source_key in ('pbs_spi', 'wfp_hdx')
            union all
            select date_key, fuel_key, city_key, source_key, price_type, price_per_unit
            from gold.fact_fuel_price where not is_suspicious)
        select d.date, e.item_key, i.item_name as item, i.category, i.standard_unit as unit,
               c.city, c.province, e.source_key as source, e.price_type, e.price
        from every e join gold.dim_date d using (date_key) join gold.dim_city c using (city_key)
        join gold.dim_item i using (item_key)""").df()
    fx = con.sql("""select d.date, f.currency, f.source, f.buy_rate, f.sell_rate, f.average_rate as rate
                    from gold.fact_fx_rate f join gold.dim_date d using (date_key) order by 1""").df()
    con.close()
    prices["date"], fx["date"] = pd.to_datetime(prices.date), pd.to_datetime(fx.date)
    prices["category"] = prices.category.map(CATEGORIES)
    return prices, fx


def warehouse_stamp() -> tuple:
    """Changes after a new dbt build, so cached results are worked out again."""
    return _stamp(WAREHOUSE)


def prices() -> pd.DataFrame:
    """Official prices per kg, litre, dozen or loaf; flagged values are left out."""
    return _official(_stamp(WAREHOUSE))[0]


def weekly() -> pd.DataFrame:
    p = prices()
    return p[(p.source == "pbs_spi") & (p.price_type == "avg")]


def monthly() -> pd.DataFrame:
    p = prices()
    out = p[(p.source == "wfp_hdx") & ~p.item_key.isin(analysis.SPARSE)]
    return out.assign(date=out.date.dt.to_period("M").dt.to_timestamp())


def rates() -> pd.DataFrame:
    """Monthly official rupee rates (rows: month start, columns: currency)."""
    fx = _official(_stamp(WAREHOUSE))[1]
    fx = fx[fx.source == "worldbank_gem"]
    table = fx.pivot_table(index="date", columns="currency", values="rate")
    table.index = table.index.to_period("M").to_timestamp()
    return table


def open_market() -> pd.DataFrame:
    fx = _official(_stamp(WAREHOUSE))[1]
    return fx[fx.source == "forex"]


@st.cache_data(show_spinner=False)
def _dated(path: str, stamp) -> pd.DataFrame:
    if not Path(path).exists():
        return pd.DataFrame()
    return pd.read_csv(path, parse_dates=["date"]).set_index("date")


def cpi() -> pd.DataFrame:
    """Official inflation, all items: change over 12 months (python -m pipeline.recent)."""
    path = ROOT / "data" / recent.CPI_FILE
    return _dated(str(path), _stamp(path))


def daily_rates() -> pd.DataFrame:
    """Daily market mid rates in rupees (rows: days, columns: currency)."""
    path = ROOT / "data" / recent.DAILY_FILE
    return _dated(str(path), _stamp(path))


def construction() -> pd.DataFrame:
    """PBS building materials and wages by city (python -m pipeline.construction)."""
    path = ROOT / "data" / build.BUILD_FILE
    return _dated(str(path), _stamp(path)).reset_index()


def fossils() -> pd.DataFrame:
    """World Bank monthly coal, crude oil and natural gas prices, in US dollars."""
    path = ROOT / "data" / build.FOSSIL_FILE
    return _dated(str(path), _stamp(path))


def world_materials() -> pd.DataFrame:
    """World Bank monthly metal and timber prices, in US dollars."""
    path = ROOT / "data" / build.WORLD_FILE
    return _dated(str(path), _stamp(path))


@st.cache_data(show_spinner=False)
def _topic_photos(stamp):
    if not photos.TOPIC_FILE.exists():
        return pd.DataFrame(columns=["image", "page"])
    return pd.read_csv(photos.TOPIC_FILE).set_index("key")


def topic_photos() -> pd.DataFrame:
    return _topic_photos(_stamp(photos.TOPIC_FILE))


@st.cache_data(show_spinner=False)
def _saved_images(stamp) -> dict:
    if PUBLIC or not photos.SAVED_FILE.exists():
        return {}
    table = pd.read_csv(photos.SAVED_FILE).fillna("")
    by_name = dict(zip(zip(table.platform, table["name"]), table.image))
    by_name.update({(p, u): i for p, u, i in zip(table.platform, table.url, table.image) if u})
    return by_name


def saved_images() -> dict:
    """(shop, product name or page address) -> the shop's own picture link."""
    return _saved_images(_stamp(photos.SAVED_FILE))


def page_images() -> dict:
    """Pictures found by opening a product before; page address -> picture link or None."""
    if PUBLIC or not photos.PAGE_FILE.exists():
        return {}
    return json.loads(photos.PAGE_FILE.read_text(encoding="utf-8"))


def own_images() -> dict:
    """Picture links pasted by hand; product id -> link."""
    if PUBLIC or not photos.OWN_FILE.exists():
        return {}
    return json.loads(photos.OWN_FILE.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def _brand_photos(stamp):
    if not photos.BRAND_FILE.exists():
        return pd.DataFrame(columns=["item", "brand", "maker", "image", "page"])
    return pd.read_csv(photos.BRAND_FILE)


def brand_photos() -> pd.DataFrame:
    return _brand_photos(_stamp(photos.BRAND_FILE))


def items() -> pd.DataFrame:
    """item_key -> item, category, unit for everything in the weekly data."""
    return weekly()[["item_key", "item", "category", "unit"]].drop_duplicates().set_index("item_key").sort_values("item")


def names() -> dict:
    return items()["item"].to_dict()


@st.cache_data(show_spinner=False)
def _energy(stamp):
    """PBS electricity, gas and firewood charges, which are not mapped to a fuel item."""
    table = pd.read_parquet(ROOT / "data/processed/official_prices.parquet")
    table = table[(table.source == "pbs_spi") & (table.price_type == "avg")
                  & table.commodity.str.contains("Electricity|Gas Charges|Firewood")]
    return table.assign(date=pd.to_datetime(table.date))[["date", "city", "commodity", "unit", "price"]]


def energy() -> pd.DataFrame:
    return _energy(_stamp(ROOT / "data/processed/official_prices.parquet"))


_SHOP_FILES = [ROOT / "data/processed" / f"{n}.parquet" for n in catalogue.FILES]


@st.cache_data(show_spinner=False)
def _products(stamp):
    return catalogue.build(ROOT / "data", ROOT / "mapping")


def shop_stamp() -> tuple:
    return _stamp(*_SHOP_FILES)


def has_shops() -> bool:
    return not PUBLIC and all(p.exists() for p in _SHOP_FILES)


def products() -> pd.DataFrame:
    if not has_shops():
        return pd.DataFrame()
    return _products(_stamp(*_SHOP_FILES))


@st.cache_data(show_spinner=False)
def _matches(stamp):
    return catalogue.matches(_products(stamp))


def matches() -> pd.DataFrame:
    return _matches(_stamp(*_SHOP_FILES)) if has_shops() else pd.DataFrame()


@st.cache_data
def shapes() -> dict:
    return json.loads((ASSETS / "pakistan.json").read_text(encoding="utf-8"))


@st.cache_resource(show_spinner=False)
def _agents(stamp):
    return agents.database(WAREHOUSE, ROOT / "data")


def agent_database():
    """The agents' in-memory copy of the official data, rebuilt when any of its files change."""
    files = [ROOT / "data" / f for f in (build.BUILD_FILE, build.FOSSIL_FILE, recent.CPI_FILE)]
    return _agents(warehouse_stamp() + _stamp(*files))


@st.cache_resource(show_spinner=False)
def _assistant(stamp):
    return assistant.database(WAREHOUSE)


def assistant_database():
    return _assistant(_stamp(WAREHOUSE))


# --- the pipeline's own records -------------------------------------------------------------

@st.cache_data(ttl=300, show_spinner=False)
def raw_files() -> pd.DataFrame:
    """Every raw file kept: source, collection date, size and time written."""
    rows = []
    raw = ROOT / "data" / "raw"
    for path in raw.glob("*/*/*") if raw.exists() else []:
        info = path.stat()
        rows.append((path.parts[-3], path.parts[-2], info.st_size, info.st_mtime))
    for folder, name in (("wfp", "wfp_hdx"), ("worldbank", "worldbank_gem")):
        for path in (ROOT / "data/external" / folder).glob("*"):
            info = path.stat()
            rows.append((name, pd.Timestamp(info.st_mtime, unit="s", tz="Asia/Karachi").strftime("%Y-%m-%d"),
                         info.st_size, info.st_mtime))
    out = pd.DataFrame(rows, columns=["source", "date", "bytes", "written"])
    out["date"] = pd.to_datetime(out.date, errors="coerce")
    out["written"] = pd.to_datetime(out.written, unit="s", utc=True).dt.tz_convert("Asia/Karachi").dt.tz_localize(None)
    if PUBLIC:
        out = out[out.source.isin(SOURCES)]
    return out.dropna(subset=["date"])


@st.cache_data(show_spinner=False)
def _records(stamp) -> pd.DataFrame:
    """Processed records per source and the day they were collected."""
    files = raw_files().groupby("source").date.max()
    official = pd.read_parquet(ROOT / "data/processed/official_prices.parquet", columns=["source"])
    rows = [(s, files.get(s, pd.NaT), n, "official") for s, n in official.source.value_counts().items()]
    if len(open_market()):
        rows.append(("forex", files.get("forex", pd.NaT), len(open_market()), "official"))
    if has_shops():
        for path in _SHOP_FILES:
            table = pd.read_parquet(path, columns=["platform", "collection_date"])
            rows += [(p, pd.Timestamp(d), n, "shop") for (p, d), n in
                     table.groupby(["platform", "collection_date"]).size().items()]
    return pd.DataFrame(rows, columns=["source", "date", "records", "kind"])


def records() -> pd.DataFrame:
    return _records(_stamp(ROOT / "data/processed/official_prices.parquet", *_SHOP_FILES) + (PUBLIC,))


@st.cache_data(ttl=300, show_spinner=False)
def quality_tests() -> tuple[pd.DataFrame, pd.Timestamp | None]:
    """Results of the last dbt build."""
    path = ROOT / "dbt/target/run_results.json"
    if not path.exists():
        return pd.DataFrame(), None
    run = json.loads(path.read_text(encoding="utf-8"))
    rows = [(r["unique_id"].split(".")[0], r["unique_id"].split(".")[2], r["status"], r["execution_time"])
            for r in run["results"]]
    return (pd.DataFrame(rows, columns=["kind", "name", "status", "seconds"]),
            pd.Timestamp(run["metadata"]["generated_at"]).tz_convert("Asia/Karachi").tz_localize(None))


@st.cache_data(ttl=300, show_spinner=False)
def collection_logs() -> pd.DataFrame:
    """Errors and retries in the log files that were kept. Later runs did not all keep a log."""
    rows = []
    for path in sorted((ROOT / "data/logs").glob("*.log")):
        text = path.read_text(encoding="utf-8", errors="replace")
        failed = re.findall(r"ERROR \w+: (\w+) failed", text)
        rows.append({"log": path.name, "finished": pd.Timestamp(path.stat().st_mtime, unit="s", tz="Asia/Karachi").tz_localize(None),
                     "failed jobs": ", ".join(dict.fromkeys(failed)), "failures": len(failed),
                     "retries": len(re.findall(r"attempt \d/\d failed", text))})
    return pd.DataFrame(rows)


def unmatched() -> int | None:
    path = ROOT / "data/silver/unmatched.csv"
    return len(pd.read_csv(path)) if path.exists() else None
