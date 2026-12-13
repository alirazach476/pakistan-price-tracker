select source as source_key, source as source_name, any_value(source_type) as source_type
from {{ ref('silver_prices') }}
group by source
