-- A warning only: collection is run by hand.
{{ config(severity = 'warn') }}
select max(price_date) as latest
from {{ ref('silver_prices') }}
where source = 'pbs_spi'
having max(price_date) < current_date - interval 21 day
