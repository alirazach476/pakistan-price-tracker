with dates as (
    select price_date as date from {{ ref('silver_prices') }}
    union
    select rate_date from {{ ref('stg_fx') }}
)
select cast(strftime(date, '%Y%m%d') as integer) as date_key,
       date,
       week(date) as week,
       month(date) as month,
       quarter(date) as quarter,
       -- Pakistan's fiscal year runs July to June and is named after the year it ends.
       year(date) + case when month(date) >= 7 then 1 else 0 end as fiscal_year
from dates
