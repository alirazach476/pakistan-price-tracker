-- Petrol and diesel are per litre; LPG is per kg.
select cast(strftime(price_date, '%Y%m%d') as integer) as date_key,
       item_key as fuel_key,
       md5(city) as city_key,
       source as source_key,
       price_type,
       unit_price as price_per_unit,
       standard_unit as unit,
       is_suspicious
from {{ ref('silver_prices') }}
where item_key in (select item_key from {{ ref('stg_items') }} where category = 'fuel')
