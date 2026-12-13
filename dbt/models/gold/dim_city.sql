with cities as (select distinct city from {{ ref('silver_prices') }})
select md5(city) as city_key, city, coalesce(province, 'Unknown') as province
from cities
left join {{ ref('city_province') }} using (city)
