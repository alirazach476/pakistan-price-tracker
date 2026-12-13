"""Every shop's products in one table, and the same product matched across shops.

Shop prices are snapshots from December 2026, not a history. Estimated prices are left out.
"""
import re
from pathlib import Path

import pandas as pd

from .build_dataset import latest_products

FILES = ("store_products", "other_products", "bakery_products")
SIZE = re.compile(r"\d+(?:\.\d+)?\s*(?:kgs?|grams?|gms?|g|ml|ltrs?|litres?|liters?|lt|l|mg|mcg)\b", re.I)
# Two shops' prices this far apart for "the same" product usually mean a wrong match.
SUSPECT_RATIO = 2.5
# Goods sold by weight or volume. Elsewhere "11G" is a model number, not 11 grams.
WEIGHED = ["Grocery", "Bakery", "Pharmacy", "Cosmetics", "Perfume"]


def match_key(name: str) -> str:
    """The words of a product name in any order, without its pack size (compared separately).

    Medicine strengths (mg, mcg) stay in, because they are different products.
    """
    text = SIZE.sub(lambda m: f" {m[0].replace(' ', '')} " if m[0].lower().endswith(("mg", "mcg")) else " ",
                    name.lower().replace("'", "").replace("’", ""))
    return " ".join(sorted({w.strip(".") for w in re.findall(r"[a-z0-9.]+", text)} - {""}))


def fill_brands(table: pd.DataFrame) -> pd.Series:
    """The shop's own brand, else a brand listed by another grocery shop that starts the name."""
    grocery = table.shop_type == "Grocery"
    counts = table[grocery & (table.platform == "metro")].brand.value_counts()
    known = {b.lower(): b for b in counts[counts >= 3].index if len(b) >= 3}
    longest = max((len(b.split()) for b in known), default=0)

    def guess(name):
        tokens = name.lower().replace("'", "").split()
        for n in range(min(longest, len(tokens)), 0, -1):
            if (found := known.get(" ".join(tokens[:n]))):
                return found
        return None

    brand = table.brand.copy()
    empty = grocery & brand.isna()
    brand[empty] = table[empty].product_name.map(guess)
    return brand


def packed(table: pd.DataFrame) -> pd.Series:
    """Whether the size read from the name is how much is in the pack.

    On nappies "7-15 kg" is the baby's weight, and "stick ky920l" is a model number.
    """
    nappies = table.product_name.str.contains(r"\b(?:diapers?|napp(?:y|ies))\b(?!.*\bcream\b)", case=False)
    return ~nappies & (table.pack_size <= 50)


def build(root="data", mapping="mapping") -> pd.DataFrame:
    root, mapping = Path(root), Path(mapping)
    table = latest_products([pd.read_parquet(root / "processed" / f"{n}.parquet") for n in FILES])
    # Some shops show Rs 1 where they have no price.
    table = table[(table.product_name.fillna("").str.strip() != "") & ~(table.selling_price <= 1)]
    table = table.merge(pd.read_csv(mapping / "shops.csv"), on="platform", how="left")
    table["shop"] = table["shop"].fillna(table.platform)
    table["shop_type"] = table.shop_type.fillna("Other")
    groups = pd.read_csv(mapping / "grocery_groups.csv")
    table = table.merge(groups, on=["platform", "category"], how="left")
    table["category_group"] = table.category_group.fillna(
        table.category.where(table.shop_type != "Grocery")).fillna("Uncategorised")
    table.loc[table.platform == "kandns", "category_group"] = "Frozen food"  # all it sells
    table["brand"] = fill_brands(table)
    table["city"] = table.city.replace({"Dream Garden, Lahore": "Lahore"})
    weighed = table.shop_type.isin(WEIGHED) & (table.category_group != "Home, kitchen & appliances")
    table["unit_price"] = table.price_per_kg.fillna(table.price_per_litre).where(weighed & packed(table))
    table["unit_label"] = pd.Series("kg", table.index).where(table.price_per_kg.notna(), "litre").where(
        table.unit_price.notna())
    sized = table.pack_size.notna() & weighed
    table["match_id"] = None
    table.loc[sized, "match_id"] = (table[sized].product_name.map(match_key) + " | "
                                    + table[sized].pack_size.astype(str) + " " + table[sized].unit)
    table = table.rename(columns={"selling_price": "price", "collection_date": "collected"})
    return table[["platform", "shop", "shop_type", "access", "city", "product_id", "product_name", "brand",
                  "category", "category_group", "pack_size", "unit", "original_price", "price",
                  "discount_percentage", "unit_price", "unit_label", "availability", "product_url",
                  "item_key", "collected", "match_id"]].reset_index(drop=True)


def matches(table: pd.DataFrame) -> pd.DataFrame:
    """One row per product sold by two or more shops: lowest, highest and the gap between them.

    Pass only the shops to compare: the cheapest of every shop is not the cheapest of the grocers.
    """
    sized = table[table.match_id.notna() & (table.price > 0)]
    per_shop = (sized.sort_values("price").drop_duplicates(["match_id", "shop"]))
    grouped = per_shop.groupby("match_id")
    out = grouped.agg(product=("product_name", "first"), category=("category_group", "first"),
                      shops=("shop", "size"), low=("price", "first"),
                      high=("price", "last"), cheapest=("shop", "first"), dearest=("shop", "last"))
    out = out[out.shops > 1]
    out["gap_pct"] = (out.high / out.low - 1) * 100
    second = per_shop[per_shop.groupby("match_id").cumcount() == 1].set_index("match_id").price
    out["tie"] = out.low == second.reindex(out.index)  # no single cheapest shop
    out["suspect"] = out.high > out.low * SUSPECT_RATIO
    return out.sort_values("gap_pct", ascending=False).reset_index()
