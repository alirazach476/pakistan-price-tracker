select cast(date as date) as price_date, source, source_type, city, item_key, source_product_name,
       price, pack_size, standard_unit, unit_price, price_type, like_for_like,
       is_suspicious, suspicious_reason
from read_parquet('{{ var("silver_dir") }}/prices.parquet')
