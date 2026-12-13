select cast(strftime(rate_date, '%Y%m%d') as integer) as date_key,
       currency, source, buy_rate, sell_rate, average_rate
from {{ ref('stg_fx') }}
