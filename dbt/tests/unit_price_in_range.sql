-- Rupees per kg, litre, dozen or piece. Catches unit mistakes such as a price per gram.
select item_key, unit_price_per_kg_or_l
from {{ ref('fact_price') }}
where not is_suspicious and unit_price_per_kg_or_l not between 1 and 20000
