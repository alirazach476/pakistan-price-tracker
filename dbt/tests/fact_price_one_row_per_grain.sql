select date_key, source_key, city_key, source_product_name, price_type
from {{ ref('fact_price') }}
group by all
having count(*) > 1
