select source as source_key, source_product_name, item_key,
       cast(pack_size as double) as pack_size, unit, like_for_like = 'yes' as like_for_like
from read_csv('{{ var("mapping_dir") }}/map_product.csv', header = true, all_varchar = true)
