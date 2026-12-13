select item_key, item_name, category, standard_unit
from read_csv('{{ var("mapping_dir") }}/dim_item.csv', header = true, all_varchar = true)
