-- One row per day, source, city, product and price type.
select *
from {{ ref('stg_prices') }}
qualify row_number() over (
    partition by price_date, source, city, source_product_name, price_type
    order by price
) = 1
