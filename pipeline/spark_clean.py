"""Silver layer: clean and combine official and store prices with PySpark.

    python -m pipeline.build_dataset   # first: Parquet in data/processed from the raw files
    python -m pipeline.spark_clean

Writes data/silver/prices.parquet (mapped items, price per standard unit), fx.parquet
(exchange rates) and unmatched.csv (names with no entry in mapping/map_product.csv).
Suspicious values are flagged, never deleted.

Only Spark SQL functions are used (no Python UDFs, which crash easily on Windows), and
results are written with pyarrow, so Windows needs no Hadoop winutils.
"""
import csv
import os
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pyspark
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

PROCESSED = Path("data/processed")
SILVER = Path("data/silver")
FOREX = Path("data/parsed/forex")
CURRENCIES = ("usd", "gbp", "eur", "cny", "sar", "aed")
# A unit price this many times above or below the month's median for the item is suspicious.
FAR = 3.0


def session() -> SparkSession:
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    # Spark's own search for itself breaks on folder names with spaces.
    os.environ.setdefault("SPARK_HOME", os.path.dirname(pyspark.__file__))
    spark = (SparkSession.builder.master("local[*]").appName("price-clean")
             .config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "8")
             .config("spark.driver.host", "127.0.0.1")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def read_csv(spark, path) -> DataFrame:
    return spark.read.csv(str(path), header=True, quote='"', escape='"', encoding="UTF-8")


def mapping_table(mapping: DataFrame) -> DataFrame:
    return (mapping.select(
        F.col("source").alias("map_source"), F.col("source_product_name").alias("map_name"),
        F.col("item_key").alias("map_item"), F.col("pack_size").cast("double").alias("pack_size"),
        F.col("unit").alias("pack_unit"), (F.col("like_for_like") == "yes").alias("like_for_like"))
        .dropDuplicates(["map_source", "map_name"]))


def common_rows(official: DataFrame, stores: DataFrame) -> DataFrame:
    """Both kinds of source in one shape."""
    a = official.where(~F.col("source").isin("worldbank_gem", "forex")).select(
        F.col("date").cast("string").alias("date"), "source", F.lit("official").alias("source_type"),
        "city", F.col("commodity").alias("source_product_name"),
        F.col("price").cast("double").alias("price"), "price_type")
    b = stores.select(
        F.col("collection_date").cast("string").alias("date"), F.col("platform").alias("source"),
        F.lit("store").alias("source_type"), "city",
        F.col("product_name").alias("source_product_name"),
        F.col("selling_price").cast("double").alias("price"), F.lit("shelf").alias("price_type"))
    return a.unionByName(b)


def clean(rows: DataFrame, mapping: DataFrame, items: DataFrame) -> tuple[DataFrame, DataFrame]:
    """(mapped rows with unit price and flags, unmatched names with their row counts)."""
    rows = rows.withColumn("source_product_name", F.trim("source_product_name")).dropDuplicates()
    joined = rows.join(mapping_table(mapping), (rows.source == F.col("map_source"))
                       & (rows.source_product_name == F.col("map_name")), "left")
    unmatched = (joined.where(F.col("map_item").isNull())
                 .groupBy("source", "source_product_name").count())
    matched = (joined.where(F.col("map_item").isNotNull())
               .drop("map_source", "map_name")
               .withColumnRenamed("map_item", "item_key")
               .join(items.select("item_key", "standard_unit"), "item_key", "left")
               .withColumn("unit_price", F.round(F.col("price") / F.col("pack_size"), 2))
               .withColumn("month", F.substring("date", 1, 7)))
    typical = (matched.groupBy("item_key", "month")
               .agg(F.percentile_approx("unit_price", 0.5).alias("typical")))
    reason = (F.when(F.col("unit_price").isNull() | (F.col("unit_price") <= 0), "no price")
              .when(F.col("pack_unit") != F.col("standard_unit"), "unit differs")
              .when((F.col("unit_price") > F.col("typical") * FAR)
                    | (F.col("unit_price") < F.col("typical") / FAR), "far from median"))
    flagged = (matched.join(typical, ["item_key", "month"], "left")
               .withColumn("suspicious_reason", reason)
               .withColumn("is_suspicious", F.col("suspicious_reason").isNotNull())
               .select("date", "source", "source_type", "city", "item_key", "source_product_name",
                       "price", "pack_size", "standard_unit", "unit_price", "price_type",
                       "like_for_like", "is_suspicious", "suspicious_reason"))
    return flagged, unmatched


def fx_rows(spark, official: DataFrame) -> DataFrame:
    """Monthly official averages, plus the daily open-market buy and sell rates."""
    monthly = official.where((F.col("source") == "worldbank_gem")
                             & F.col("item_key").isin(*CURRENCIES)).select(
        F.col("date").cast("string").alias("date"), F.upper("item_key").alias("currency"),
        "source", F.col("price").cast("double").alias("average_rate"),
        F.lit(None).cast("double").alias("buy_rate"), F.lit(None).cast("double").alias("sell_rate"))
    files = sorted(str(p) for p in FOREX.glob("*/*.csv"))
    if not files:
        return monthly
    daily = (spark.read.csv(files, header=True)
             .dropDuplicates(["observed_date", "product_name", "price_type"])
             .groupBy(F.col("observed_date").alias("date"), F.col("product_name").alias("currency"))
             .agg(F.max(F.when(F.col("price_type") == "buy", F.col("price").cast("double"))).alias("buy_rate"),
                  F.max(F.when(F.col("price_type") == "sell", F.col("price").cast("double"))).alias("sell_rate"))
             .withColumn("source", F.lit("forex"))
             .withColumn("average_rate", (F.col("buy_rate") + F.col("sell_rate")) / 2))
    return monthly.unionByName(daily)


def write(frame: DataFrame, path: Path, order: list) -> int:
    rows = [r.asDict() for r in frame.orderBy(*order).collect()]
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)
    return len(rows)


def main() -> int:
    spark = session()
    official = spark.read.parquet(str(PROCESSED / "official_prices.parquet"))
    stores = spark.read.parquet(str(PROCESSED / "store_products.parquet"))
    prices, unmatched = clean(common_rows(official, stores),
                              read_csv(spark, "mapping/map_product.csv"),
                              read_csv(spark, "mapping/dim_item.csv"))
    prices.cache()
    n = write(prices, SILVER / "prices.parquet", ["date", "source", "city", "item_key"])
    flagged = prices.where("is_suspicious").count()
    print(f"prices: {n} rows, {flagged} flagged suspicious")
    print(f"fx: {write(fx_rows(spark, official), SILVER / 'fx.parquet', ['date', 'currency', 'source'])} rows")
    names = [r.asDict() for r in unmatched.orderBy("source", "source_product_name").collect()]
    with open(SILVER / "unmatched.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["source", "source_product_name", "count"])
        writer.writeheader()
        writer.writerows(names)
    print(f"unmatched: {len(names)} product names -> {SILVER / 'unmatched.csv'}")
    spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
