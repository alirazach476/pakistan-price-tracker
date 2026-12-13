"""Global filters. They live in the URL, so they survive page changes, reloads and theme changes."""
from dataclasses import dataclass, field

import pandas as pd
import streamlit as st

from pipeline import metrics

from . import data

PERIODS = ["All available", "Last 4 weeks", "Last 12 weeks", "Last 6 months", "Last 12 months",
           "Last 5 years", "Custom dates"]
OFFSETS = {"Last 4 weeks": pd.DateOffset(weeks=4), "Last 12 weeks": pd.DateOffset(weeks=12),
           "Last 6 months": pd.DateOffset(months=6), "Last 12 months": pd.DateOffset(months=12),
           "Last 5 years": pd.DateOffset(years=5)}
ALL_CITIES, ALL_PROVINCES = "All cities", "All provinces"
KEYS = {"city": ALL_CITIES, "period": PERIODS[0], "province": ALL_PROVINCES, "category": [], "item": [],
        "shop_type": [], "shop": [], "brand": [], "min_price": None, "max_price": None, "q": ""}


@dataclass
class Filters:
    q: str = ""
    city: str = ALL_CITIES
    province: str = ALL_PROVINCES
    start: pd.Timestamp | None = None
    end: pd.Timestamp | None = None
    period: str = PERIODS[0]
    category: list = field(default_factory=list)
    item: list = field(default_factory=list)
    shop_type: list = field(default_factory=list)
    shop: list = field(default_factory=list)
    brand: list = field(default_factory=list)
    min_price: float | None = None
    max_price: float | None = None

    @property
    def place(self) -> str:
        if self.city != ALL_CITIES:
            return self.city
        return self.province if self.province != ALL_PROVINCES else "National average"

    @property
    def narrowed(self) -> bool:
        return self.place != "National average"

    def crop(self, table):
        """Rows of a date-indexed table inside the chosen period."""
        if self.start is not None:
            table = table[table.index >= self.start]
        if self.end is not None:
            table = table[table.index <= self.end]
        return table

    def official(self, table: pd.DataFrame, place=True, period=True, what=True, food=False) -> pd.DataFrame:
        """Apply the filters that mean something for official prices."""
        if food:
            table = table[~table.item_key.isin(data.FUEL)]
        if what and self.category:
            table = table[table.category.isin(self.category)]
        if what and self.item:
            table = table[table.item_key.isin(self.item)]
        if place and self.city != ALL_CITIES:
            table = table[table.city == self.city]
        elif place and self.province != ALL_PROVINCES:
            table = table[table.province == self.province]
        if period and self.start is not None:
            table = table[table.date >= self.start]
        if period and self.end is not None:
            table = table[table.date <= self.end]
        return table

    def basket(self, place=True) -> pd.DataFrame:
        """Weekly basket cost per city. The items are those every city reports, whatever place is
        chosen, so a city's basket costs the same on every page."""
        everywhere = self.official(data.weekly(), place=False, food=True)
        table = metrics.basket(everywhere)
        if place and self.narrowed and len(table):
            items = table.attrs["items"]
            here = self.official(everywhere, period=False, what=False).city.unique()
            table = table[[c for c in table if c in set(here)]]
            table.attrs["items"] = items
        return table

    def monthly(self, **options) -> tuple[pd.DataFrame, str]:
        """WFP prices for the chosen place, or its five-city average when it has none there."""
        table = self.official(data.monthly(), **options)
        if len(table) or not self.narrowed:
            return table, self.place if self.narrowed else "five-city average"
        return (self.official(data.monthly(), **{**options, "place": False}),
                f"five-city average (no long history for {self.place})")

    def products(self, table: pd.DataFrame, search=True) -> pd.DataFrame:
        """Apply the filters that mean something for shop products."""
        if table.empty:
            return table
        keep = pd.Series(True, table.index)
        for column, chosen in (("shop_type", self.shop_type), ("shop", self.shop), ("brand", self.brand)):
            if chosen:
                keep &= table[column].isin(chosen)
        if self.city != ALL_CITIES:  # online shops deliver to every city
            keep &= table.city.isin([self.city, "Online"])
        if self.min_price:
            keep &= table.price >= self.min_price
        if self.max_price:
            keep &= table.price <= self.max_price
        if search and self.q.strip():
            for word in self.q.lower().split():
                keep &= (table.product_name.str.contains(word, case=False, regex=False)
                         | table.brand.fillna("").str.contains(word, case=False, regex=False))
        return table[keep]

    def active(self) -> list[str]:
        out = []
        if self.narrowed:
            out.append(self.place)
        if self.period != PERIODS[0]:
            out.append(self.period)
        out += self.category + [data.names().get(i, i) for i in self.item] + self.shop_type + self.shop + self.brand
        if self.min_price:
            out.append(f"from Rs {self.min_price:,.0f}")
        if self.max_price:
            out.append(f"up to Rs {self.max_price:,.0f}")
        if self.q.strip():
            out.append(f"“{self.q.strip()}”")
        return out


def reset():
    for key, default in KEYS.items():
        st.session_state[key] = list(default) if isinstance(default, list) else default


def controls(on_search) -> Filters:
    """Draw the filter bar and return what is chosen."""
    weekly = data.weekly()
    provinces = weekly.drop_duplicates("city").set_index("city").province
    latest = weekly.date.max()
    with st.container(horizontal=True, vertical_alignment="bottom", key="filterbar"):
        q = st.text_input("Search products", key="q", bind="query-params", placeholder="Search products, e.g. atta 10kg",
                          icon=":material/search:", label_visibility="collapsed", on_change=on_search, width=300)
        city = st.selectbox("City", [ALL_CITIES, *sorted(provinces.index)], key="city", bind="query-params",
                            label_visibility="collapsed", width=170)
        period = st.selectbox("Period", PERIODS, key="period", bind="query-params",
                              label_visibility="collapsed", width=165)
        start = end = None
        if period in OFFSETS:
            start = latest - OFFSETS[period]
        elif period == "Custom dates":
            chosen = st.date_input("Dates", (pd.Timestamp(latest.year, 1, 1), latest), min_value=data.prices().date.min(),
                                   max_value=latest, key="dates", persist_state="session",
                                   label_visibility="collapsed", width=230)
            start, end = pd.Timestamp(chosen[0]), pd.Timestamp(chosen[-1])
        with st.popover("More filters", icon=":material/tune:"):
            st.caption("Official prices")
            province = st.selectbox("Province", [ALL_PROVINCES, *sorted(provinces.unique())], key="province",
                                    bind="query-params", disabled=city != ALL_CITIES,
                                    help="Not used while a city is chosen.")
            category = st.multiselect("Category", list(data.CATEGORIES.values()), key="category", bind="query-params")
            known = data.items()
            item = st.multiselect("Item", list(known.index), format_func=known.item.to_dict().get, key="item",
                                  bind="query-params")
            shop_type = shop = brand = []
            low = high = None
            if data.has_shops():
                st.caption("Shop products")
                products = data.products()
                shop_type = st.multiselect("Shop type", sorted(products.shop_type.unique()), key="shop_type", bind="query-params")
                inside = products[products.shop_type.isin(shop_type)] if shop_type else products
                shop = st.multiselect("Shop", sorted(products.shop.unique()), key="shop", bind="query-params")
                counts = inside.brand.value_counts()
                brand = st.multiselect("Brand", sorted(set(counts[counts >= 5].index) | set(st.session_state.get("brand") or [])),
                                       key="brand", bind="query-params")
                a, b = st.columns(2)
                low = a.number_input("Lowest price (Rs)", min_value=0.0, value=None, step=100.0, format="%.0f", key="min_price", bind="query-params")
                high = b.number_input("Highest price (Rs)", min_value=0.0, value=None, step=100.0, format="%.0f", key="max_price", bind="query-params")
        chosen = Filters(q or "", city, province if city == ALL_CITIES else ALL_PROVINCES, start, end, period, category, item,
                         shop_type, shop, brand, low, high)
        if chosen.active():
            st.button("Reset", icon=":material/close:", type="tertiary", on_click=reset, key="reset_filters")
    return chosen
