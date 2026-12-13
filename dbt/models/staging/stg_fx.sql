select cast(date as date) as rate_date, currency, source, buy_rate, sell_rate, average_rate
from read_parquet('{{ var("silver_dir") }}/fx.parquet')
