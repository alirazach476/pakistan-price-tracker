import pytest

pytest.importorskip("pyspark")
from pipeline.spark_clean import clean, session  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    spark = session()
    yield spark
    spark.stop()


def test_unit_price_and_flags(spark):
    # Built with SQL: making rows from Python objects needs Python workers, which are fragile.
    rows = spark.sql("""
        select * from values
        ('2026-01-01','pbs','official','Lahore','Flour Bag', 2000.0,'avg'),
        ('2026-01-01','pbs','official','Lahore','Flour Bag', 2000.0,'avg'),
        ('2026-01-01','shop','store','Lahore','Atta 1kg', 110.0,'shelf'),
        ('2026-01-01','shop','store','Lahore','Atta gold', 900.0,'shelf'),
        ('2026-01-01','shop','store','Lahore','Soap', 50.0,'shelf')
        as t(date, source, source_type, city, source_product_name, price, price_type)""")
    mapping = spark.sql("""
        select * from values
        ('pbs','Flour Bag','flour','20','kg','yes'),
        ('shop','Atta 1kg','flour','1','kg','no'),
        ('shop','Atta gold','flour','1','kg','no')
        as t(source, source_product_name, item_key, pack_size, unit, like_for_like)""")
    items = spark.sql("select 'flour' as item_key, 'kg' as standard_unit")
    prices, unmatched = clean(rows, mapping, items)
    found = {r["source_product_name"]: r for r in prices.collect()}
    assert prices.count() == 3  # the exact duplicate is dropped
    assert found["Flour Bag"]["unit_price"] == 100.0
    assert not found["Atta 1kg"]["is_suspicious"]
    assert found["Atta gold"]["suspicious_reason"] == "far from median"  # kept, flagged
    assert [r["source_product_name"] for r in unmatched.collect()] == ["Soap"]
