select cast(strftime(price_date, '%Y%m%d') as integer) as date_key,
       item_key,
       md5(city) as city_key,
       source as source_key,
       source_product_name,
       price_type,
       price,
       unit_price as unit_price_per_kg_or_l,
       like_for_like,
       is_suspicious,
       suspicious_reason
from {{ ref('silver_prices') }}
where item_key not in (select item_key from {{ ref('stg_items') }} where category = 'fuel')
