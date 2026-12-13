<p align="center"><img src="app/assets/logo.png" alt="Pakistan Price Tracker logo" width="240"></p>

<h1 align="center">Pakistan Price Tracker</h1>

<p align="center"><b>Food, fuel, currency and construction prices across Pakistan, in one dashboard with AI agents.</b><br>
How do fuel prices and the dollar rate relate to food prices?</p>

<p align="center">
![Python-3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge) ![Streamlit-dashboard](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?style=for-the-badge) ![PySpark-cleaning](https://img.shields.io/badge/PySpark-cleaning-E25A1C?style=for-the-badge)
![dbt + DuckDB-warehouse](https://img.shields.io/badge/dbt_+_DuckDB-warehouse-FF694B?style=for-the-badge) ![LangChain + Groq-AI agents](https://img.shields.io/badge/LangChain_+_Groq-AI_agents-0B8F68?style=for-the-badge)
</p>

![Overview page](docs/screenshots/overview.jpg)

## What it does

| | |
|---|---|
| **Collects** | Official weekly prices by city (PBS), monthly history from 2004 (WFP), exchange rates, inflation, construction and world fuel prices |
| **Cleans and models** | PySpark to price per kg or litre, then a tested dbt star schema in DuckDB |
| **Analyses** | How food prices move with diesel and the dollar, and how cities differ |
| **Shows** | A light and dark Streamlit dashboard with maps, charts, filters and CSV downloads |
| **Answers** | Three AI agents that plan their steps, query the data and show their work |

## Screenshots

The screenshots show official data only.

| AI agents | Construction materials |
|---|---|
| ![AI agents answering a building cost question](docs/screenshots/ai-agents.jpg) | ![Construction material prices by city](docs/screenshots/construction.jpg) |
| **City comparison** | **Food price intelligence** |
| ![Map and ranking of food basket cost by city](docs/screenshots/cities.jpg) | ![Price cards for essential foods](docs/screenshots/food.jpg) |
| **Fuel and energy, dark mode** | **Inflation analytics** |
| ![Fuel prices in dark mode](docs/screenshots/fuel.jpg) | ![Monthly food inflation and what moved the basket](docs/screenshots/inflation.jpg) |
| **Overview, dark mode** | |
| ![Overview page in dark mode](docs/screenshots/overview-dark.jpg) | |

**Status:** collection, PySpark cleaning, a tested dbt star schema, analysis, the dashboard and the assistant work on this computer. R2, MotherDuck and the daily schedule are not set up.

## Run

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
python -m pipeline.scrape                      # PBS, Metro and forex
python -m pipeline.scrape --backfill-weeks 48  # plus older PBS weeks
python -m pipeline.exchange                    # monthly exchange rate history in rupees
python -m pipeline.recent                      # official inflation and daily exchange rates
python -m pipeline.build_dataset               # Parquet files in data/processed
python -m pytest
```

Files go to `data/`, or to Cloudflare R2 when the variables in `.env.example` are set
(set them in the shell; `.env` is not loaded automatically).

## Warehouse (silver and gold layers)

```powershell
python -m pipeline.build_dataset   # raw files to Parquet
python -m pipeline.spark_clean     # PySpark: price per kg or litre, flags, unmatched names (needs Java)
dbt build --project-dir dbt --profiles-dir dbt   # star schema and tests in data/warehouse/prices.duckdb
```

The gold schema holds `fact_price`, `fact_fuel_price`, `fact_fx_rate`, their dimensions and
`map_product`. Only products listed in `mapping/map_product.csv` are in it; the rest are named in
`data/silver/unmatched.csv`. Store prices cover only a day or two, so trends over time come from
PBS (weekly, 2026), WFP (monthly, from 2004) and the exchange rates.

## Analysis

```powershell
python -m nbconvert --to notebook --execute --inplace analysis/price_analysis.ipynb
```

Run it after the warehouse steps. Results in short: [analysis/findings.md](analysis/findings.md).
Month to month, food prices follow diesel only weakly (cooking oil and ghee), and no dollar link
holds up once extreme months are discounted.

## Dashboard

```powershell
streamlit run app/streamlit_app.py   # opens http://localhost:8501, this computer only
```

Fourteen pages: overview, AI agents, food prices, grocery shops, product explorer, cities, construction, inflation, fuel,
currency, history, insights (with the assistant), data sources and pipeline monitoring. Filters
stay in the address bar, so a view can be bookmarked. Light and dark follow the system or the
button at the top right.

Some things were never collected, so the dashboard makes them up and says so: shop price history
and daily shop prices (charts stamped SIMULATED, from `pipeline/synthetic.py`) and product pictures
(drawn illustrations). Simulated values are never written to `data/` or used in totals, insights
or the assistant.

Shop prices are for private use. Before showing the dashboard to anyone else, hide them:

```powershell
$env:PRICE_TRACKER_PUBLIC = "1"; streamlit run app/streamlit_app.py   # official data only
```

Code: `app/dashboard/views` has one file per page; `charts.py`, `ui.py`, `filters.py` and `data.py`
beside it are shared. Calculations are in `pipeline/metrics.py`, and the shop catalogue and
product matching in `pipeline/catalogue.py`. `mapping/shops.csv` names each shop and its type;
`mapping/grocery_groups.csv` puts the shops' own categories into shared groups.

Map boundaries are from Natural Earth (public domain) and are indicative only. The Inter font is
under the SIL Open Font License.

## Ask your data

Put `GROQ_API_KEY=...` in `.env` (ignored by git), then use the dashboard tab or:

```powershell
python -m pipeline.assistant "How much has sugar risen in Lahore since October?"
python -m pipeline.evaluate_assistant   # accuracy on the questions in eval/questions.json
```

The model writes SQL against an in-memory copy of the official data. Only a single SELECT runs,
with no file or network access and at most 200 rows. The question and result go to Groq.

Accuracy on 13 December 2026: 40 of 40 questions in `eval/questions.json` (`openai/gpt-oss-120b`).
The instructions were improved after a wrong answer, using these same questions, so expect lower
accuracy on new ones. Check the SQL and table shown with each answer.

## Product pages and pictures

Press View details on any product to open its page: picture, price details, the same product in
other shops and history. `python -m pipeline.photos` collects picture links from the saved shop
files and the lead photo of a Wikipedia article for each fuel, material and essential
(`mapping/photos.csv`). Shop pictures are linked from the shop's own site, never downloaded or
committed, and are not shown when `PRICE_TRACKER_PUBLIC=1`. Shops saved by hand are not contacted.
`python -m pipeline.photos --pages 300` fills in more pictures from shop product pages, and a
product's page has a box for adding your own picture link.

## Construction materials and fossil fuels

`python -m pipeline.construction` downloads the Pakistan Bureau of Statistics construction prices
by city (cement, bricks, iron bars, sand, gravel, blocks, paint, daily wages) and the World Bank
monthly coal, crude oil and natural gas prices. PBS keeps only the latest month online, so run it
monthly if you want a history. World prices are in US dollars and are not Pakistani retail prices.

## Airflow

`airflow/dags/price_pipeline.py` runs collect, build, PySpark and dbt in order, with no schedule.
It needs Docker Desktop, which on Windows needs WSL. Not yet run inside Airflow.

```powershell
docker compose -f airflow/docker-compose.yml up --build   # http://localhost:8080
```

## Tableau Public

`python -m pipeline.tableau_export` writes `data/tableau/prices.csv` and `exchange_rates.csv`
from official sources only; Tableau Public shows its data to everyone. Credit PBS, WFP and the
World Bank on the dashboard.

In Tableau Public, connect to `prices.csv` and build:

1. Price trend: `date` on Columns, average `price` on Rows, filters for `item_name`, `city` and `source`.
2. Price index: a calculated field for each item's first date, `{FIXED [item_name] : MIN([date])}`,
   one for its price then, `{FIXED [item_name] : AVG(IF [date] = [First date] THEN [price] END)}`,
   and `100 * AVG([price]) / ATTR([First price])`.
3. Fuel and food: the index with `category` on Colour.

PBS and WFP are separate series, so keep `source` as a filter rather than averaging them.

## AI agents

The "AI Agents" page, or `python -m pipeline.agents "your question"`, routes a question to one of
three agents: price analyst, building cost agent or economy agent. Each plans its own steps (at
most 6), runs checked read-only queries on an in-memory copy of the official data, and shows every
step. Cost estimates are calculated in code, not by the model. Questions and query results go to
Groq. No shop data is included. Their accuracy has not been measured on a question set.

## Sources

| Source | Data | Status |
|---|---|---|
| [Pakistan Bureau of Statistics](https://www.pbs.gov.pk/price-statistics/) | Weekly food and fuel prices by city | Working |
| [Forex.pk](https://www.forex.pk/open_market_rates.asp) | Daily open-market USD buy and sell | Working; terms forbid commercial use without consent |
| [World Bank Global Economic Monitor](https://api.worldbank.org/v2/country/PAK/indicator/DPANUSLCU?source=15) | Monthly average official rates from 2004: USD, and GBP, EUR, CNY, SAR, AED calculated from it | Working; credit the World Bank |
| [World Bank Global Economic Monitor, CPI](https://api.worldbank.org/v2/country/PAK/indicator/CPTOTSAXNZGY?source=15) | Monthly official inflation, all items | Working; credit the World Bank |
| [exchange-api](https://github.com/fawazahmed0/exchange-api) | Daily market mid rates | Working; CC0 |
| [Metro Online](https://www.metro-online.pk) | Daily Lahore shelf prices (Canal store) | Working; terms bar republishing its text and graphics |
| [Online Cash and Carry](https://occ.com.pk) | Daily Islamabad catalogue (public store API) | Opt-in (`--source occ`): prices look old |
| [Cement Baba](https://cementbaba.com) | Listed cement and tile bond prices in Lahore, delivered, bulk orders (one-off, `--shop cementbaba`) | Private use only |
| [Naheed.pk](https://www.naheed.pk) | Karachi shelf prices | Off: returns 403 to automated clients. Needs permission |

PSO is not used: its copyright page bars incorporating site content into other works,
and PBS already reports petrol, diesel and LPG.

`mapping/map_product.csv` links source product names to items. Use only rows with
`like_for_like = yes` for official-versus-store tests. Metro had no onions or potatoes on
2026-12-08, and no IRRI rice is mapped.

Source assessment and dataset links: [research/platforms.md](research/platforms.md).
WFP files in `data/external/wfp/` are from HDX under CC BY-IGO; credit WFP when used.

Keep raw files private and publish no store images or descriptions.

Prices are for non-commercial research. Short series show patterns, not cause and effect.

## Simple price list

`python -m pipeline.build_dataset` also writes `data/processed/item_prices.csv`: shop, item
name and latest price for every product from every shop.

## Wider collection

```
python -m pipeline.scrape --source metro --full   # every Metro category in its sitemap
python -m pipeline.shops                          # other shops, at most 300 pages each per run
python -m pipeline.build_dataset
```

## One complete pass

```
python -m pipeline.finish       # all of Rainbow, product by product; many hours; safe to resume
python -m pipeline.vegas_lists  # Vegas cosmetics from category and brand lists
```

## Daily run on this computer

The scheduled task was disabled on 8 December 2026: collection is run by hand.

```
python -m pipeline.daily                                            # one full daily run
powershell -ExecutionPolicy Bypass -File scripts\schedule_daily.ps1  # optional: every day at 11:00
```

Nothing is scheduled until you run the second command. The schedule works only while you are
signed in. Logs: `data/logs/daily_<date>.log`.

Rainbow staples (`mapping/rainbow_watchlist.txt`) are read every day. Callista is not collected
by default because its products are all on Vegas. The full Metro run stays manual.
`pipeline.shops` keeps its progress in `data/state/` on this computer. The Daraz files in `data/external/daraz_github_neloy/` (MIT,
Neloy-Barman on GitHub) are Daraz Bangladesh listings, not Pakistani prices, and are not used.

## Bikes and cars

`python -m pipeline.bikes` writes `data/processed/bike_prices.csv`: brand, model and new list
price from [AutoDeals](https://autodeals.pk/new-bikes/pricelist/), rounded by the site to the
nearest Rs 1,000. `python -m pipeline.bikes --cars` does the same for new cars (every
variant, ex-factory price) into `car_prices.csv`. Its robots.txt asks that content not be used for AI training.

`data/external/pakwheels_files/` holds used-car files added by hand. Their licence and
collection method are not known, so keep them private. PakWheels' terms ban scraping.
`Pakwheels.xlsx` and `pakwheels.csv` look like the same data; the two largest files share most
ads; the `year` column in `pakwheels_used_cars.csv` is broken (1905 or empty).

## Pages saved by hand

Save a Rainbow category page from the browser (Ctrl+S, Webpage Complete) into `rainbowcc/`, then
run `python -m pipeline.saved_pages`. Nothing is requested from the site.

Rows with `estimated` = `yes` in `item_prices.csv` are guesses for products shown without a price
(median of similarly named products, `data/external/estimated_prices.csv`). Leave them out of any
price analysis. The saved page folders were deleted on 2026-12-10 after their data was checked
into `data/raw`. `python -m pipeline.estimates` also estimates for the shops in `API_SHOPS`, and
keeps the earlier saved-page estimates.

Saved pages from Al-Fatah, Clopal, Digilog, Electrobes and Zam Zam Store are read from their
folders with `python -m pipeline.shop_pages`, and Servaid's from `servaid/` with
`python -m pipeline.servaid_pages`. These shops ban scraping or restrict automated access, so this
data is also for private research only. Do not publish or share it.

Dvago pages saved the same way go in `dvago/`; run `python -m pipeline.dvago_pages`. Dvago's terms
bar copying its content without written permission, so this data is for private research only.
Do not publish or share it (leave `data/raw/dvago` and `data/processed/dvago_pages.csv` out of any
public repository).
