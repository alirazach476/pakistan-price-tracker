"""Official data for Tableau Public: python -m pipeline.tableau_export

Tableau Public shows its data to everyone, so only official sources go in: the Pakistan
Bureau of Statistics, WFP and the World Bank. No shop prices. Run the warehouse steps first.
"""
from pathlib import Path

import duckdb

WAREHOUSE = Path("data/warehouse/prices.duckdb")
OUT = Path("data/tableau")
QUERIES = {
    "prices": """
        select d.date, i.item_name, i.category, c.city, c.province, f.source_key as source,
               f.unit_price_per_kg_or_l as price, i.standard_unit as unit
        from gold.fact_price f
        join gold.dim_date d using (date_key)
        join gold.dim_item i using (item_key)
        join gold.dim_city c using (city_key)
        where f.source_key in ('pbs_spi', 'wfp_hdx') and not f.is_suspicious
        union all
        select d.date, i.item_name, i.category, c.city, c.province, f.source_key,
               f.price_per_unit, f.unit
        from gold.fact_fuel_price f
        join gold.dim_date d using (date_key)
        join gold.dim_item i on i.item_key = f.fuel_key
        join gold.dim_city c using (city_key)
        where f.source_key in ('pbs_spi', 'wfp_hdx') and not f.is_suspicious
        order by 1, 2, 4""",
    "exchange_rates": """
        select d.date, f.currency, f.average_rate as rupees
        from gold.fact_fx_rate f
        join gold.dim_date d using (date_key)
        where f.source = 'worldbank_gem'
        order by 1, 2""",
}


def export(warehouse=WAREHOUSE, out=OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    rows = {}
    with duckdb.connect(str(warehouse), read_only=True) as db:
        for name, query in QUERIES.items():
            table = db.sql(query).df()
            table.to_csv(out / f"{name}.csv", index=False)
            rows[name] = len(table)
    return rows


if __name__ == "__main__":
    for name, count in export().items():
        print(f"{name}: {count} rows -> {OUT / name}.csv")
