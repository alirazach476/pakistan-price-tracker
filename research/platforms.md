# Pakistani grocery price sources: access and data assessment

Checked 8 December 2026 with a self-identified bot User-Agent. A refusal was recorded and not
worked around. Terms were searched by keyword, so this is not a legal review.

"Not verified" means no evidence was gathered. It does not mean "no".

## Summary

| Status | Sources |
|---|---|
| Collected | Metro Online, Pakistan Bureau of Statistics, WFP/HDX, Forex.pk |
| Collected, but looks stale | Online Cash and Carry |
| Ask permission first | Al-Fatah, Esajee's, Naheed |
| Do not scrape (terms or refusal) | Daraz, Green Valley, JKS Cash & Carry |
| App or API only, not collected | Imtiaz, Jalal Sons, Chase Up, Rainbow, Bazaar, Krave Mart, GrocerApp |
| Not assessed or unreachable | foodpanda pandamart, Carrefour, Springs, Punjab Cash & Carry, Modern Cash & Carry |

## Platforms

| Platform | Cities (basis) | Catalogue size verified | Access found | Terms and robots | Verdict |
|---|---|---|---|---|---|
| [Metro Online](https://www.metro-online.pk) | Lahore collected; site names Karachi and Islamabad | Whole catalogue not counted; 446 listings in 14 grocery categories | Browser pages, no login | No scraping clause found; non-commercial use; no republishing text or graphics | Collecting |
| [Online Cash and Carry](https://occ.com.pk) | Islamabad (site title) | 1,402 (API total) | Public WooCommerce Store API, no login | robots allows; no terms page found | Opt-in: prices look old |
| [Al-Fatah](https://alfatah.pk) | Lahore, Faisalabad, Sialkot, Islamabad, Rawalpindi, Gujranwala, Mandi Bahauddin (search result) | At least 250 | Shopify `products.json`, no login | Content "only as a shopping resource" | Ask permission |
| [Esajee's](https://esajee.com) | Not verified | At least 250 | Shopify `products.json`, no login | Terms silent; [agents.md](https://esajee.com/agents.md) wants Web Bot Auth for server requests | Ask permission |
| [Naheed](https://www.naheed.pk) | Karachi | Not verified | HTTP 403 to the bot | Refused | Ask permission |
| [Green Valley](https://greenvalley.pk) | Rawalpindi (site title) | At least 250 | Shopify `products.json` | Terms bar robotic data extraction | Do not scrape |
| [Daraz](https://www.daraz.pk) | Not verified | Not verified | Web | Terms bar data mining, robots and collecting prices | Do not scrape |
| [JKS Cash & Carry](https://jkscashandcarry.com.pk) | Lahore (search result) | Not verified | HTTP 403 | Refused | Do not scrape |
| [Imtiaz](https://shop.imtiaz.com.pk) | Not verified | Not verified | No prices in home page HTML | robots disallows `/api/*` | Ask for a feed |
| [Jalal Sons](https://www.jalalsons.com.pk) | Not verified | Not verified | Same storefront software as Imtiaz | robots disallows `/api/*` | Ask for a feed |
| [Chase Up](https://www.chaseupgrocery.com) | Not verified | Not verified | Same | robots disallows `/api/*` | Ask for a feed |
| [Rainbow Cash & Carry](https://rainbowcc.com.pk) | Not verified | 8,953 product pages (sitemap) | Product pages | robots disallows `/api/*` | See second check below |
| [Bazaar](https://www.bazaartech.com) | Karachi, Lahore, Islamabad (search result) | Not verified | Company site; shopping is in the app | Not verified | Not collected |
| [Krave Mart](https://www.kravemart.com) (inDrive) | Karachi, Lahore, Rawalpindi (app listing) | Not verified | Marketing site; shopping is in the app | Not verified | Not collected |
| [GrocerApp](https://grocerapp.pk) | Lahore (site) | Not verified | Page showed no products or terms to a logged-out browser | Not readable | Not collected |
| [foodpanda pandamart](https://www.foodpanda.pk) | Not verified | Not verified | Home page loads; store pages not tested | Not assessed fully | Not collected |
| Carrefour (carrefour.pk) | Not verified | Not verified | Timed out twice | Not verified | Retry later |
| [Springs](https://springs.com.pk) | Not verified | Not verified | Branch selection page; feed returned no JSON | robots blocks named AI crawlers | Not collected |
| [Punjab Cash & Carry](https://www.punjabcashandcarry.com.pk) | Rawalpindi, Islamabad, Taxila, Lahore (search result) | Not verified | JavaScript app | Not verified | Not collected |
| [Modern Cash & Carry](https://moderncashandcarry.com.pk) | Hasilpur (site title) | Not verified | No product API | Not verified | Not collected |
| [Imtiaz corporate site](https://imtiaz.com.pk) | n/a | n/a | No product API | n/a | Use the shop site |

Mobile apps seen: Bazaar, Krave Mart and Daraz (Android and iOS), Al-Fatah (Android and iOS),
GrocerApp (Android). Others were not checked.

Foran, Mehboobz Mart, Quick Delivery, PakistanGrocery.com and First Cash and Carry came up in
search, but the addresses tried did not resolve from this computer.

## Second check: 18 further links (8 December 2026)

| Site | Result | Basis |
|---|---|---|
| [Rainbow Cash & Carry](https://rainbowcc.com.pk) | Collecting, 300 of 8,953 products | Product pages allowed by robots and state a price; `/api/*` not used |
| [Vegas](https://www.vegas.pk) | Collected 5,517 products | Category pages allowed; no scraping ban in terms. Sitemap lists 28,167 addresses, difference not explained |
| [Callista](https://www.callistabeauty.pk) | Left out of the dataset | All 39 of its products are on Vegas |
| [Cosmetic Store](https://cosmeticstore.com.pk) | Collected 4,141 products | WooCommerce Store API; no terms page found; robots bars AI training and named AI crawlers |
| [Tayyab Store](https://tayyabstorepk.com) | Collected 54 products | WooCommerce Store API; no terms page found |
| skinstorepakistan.com, highstreetpakistan.co, kikocosmetics.pk, masarratmakeup.com, beautycharms.pk | Not collected | Terms ban scraping |
| lhr.greenvalley.pk | Not collected | Terms bar automated data extraction |
| theshop.pk | Not collected | Terms ban automated data collection |
| rios.pk, allurebeauty.pk, dubuypk.com | Not collected | Shopify `agents.md` requires Web Bot Auth for server requests |
| pakistanstore.pk | Not collected | Terms bar third-party use on a user's behalf without notice |
| grocerapp.pk | Not collected | Listed sitemaps return the empty app page |
| carrefour.pk | Not collected | Timed out |

The check requested one feed page from each Shopify store before its terms were read. Those
copies were deleted and nothing from them is in the dataset.

Run these with `python -m pipeline.shops`. Cosmetics and general shops are written to
`data/processed/other_products.parquet`; Rainbow goes into `store_products.parquet`. Rainbow's
city is not verified: the chain has branches in more than one city and the site does not say
which one its online prices are from. Rows from the first 300 pages have no category.
Vegas listing pages leave out many products, so `vegas_pages` reads the rest one at a time.

Metro full catalogue (`python -m pipeline.scrape --source metro --full`): 4,206 products,
3,792 in stock, from 154 of 169 sitemap category pages. This supersedes the 446 listings above.

## Third check: bakeries, food brands and general sites (8 December 2026)

| Site | Result | Basis |
|---|---|---|
| [K&N's shop](https://shop-kandns.pk) | Collected 58 products, Lahore (Allama Iqbal Town) | Terms allow non-commercial domestic use; city and area chosen as a visitor |
| [Malmo](https://malmogroup.com) | Collected 75 products, Lahore | WooCommerce Store API; no terms page found |
| [Tehzeeb](https://tehzeeb.com) | Collected 388 products | Terms bar commercial exploitation; stock not stated |
| [Chashni](https://chashni.pk) | Collected 113 products, 186 priced sizes | Product pages; no scraping clause found |
| [Shezan](https://shezanbakers.pk) | Collected 232 of 238 products, Lahore | Product pages; no scraping clause found |
| [Baba Bakers](https://baba.pk) | 174 priced products; rest pending | Product pages; robots bars AI training |
| [Layers](https://layers.pk) | Collected 101 products | Product pages; `/api/*` not used |
| [Bundu Khan](https://bundukhansweets.pk) | 90 of 284 products; rest pending | Product pages; no terms page found |
| [PriceOye](https://priceoye.pk) | Collected 6,822 electronics products | Category pages, `?page=` only; only warranty terms found |
| temu.com, pakwheels.com | Not collected | Terms ban automated access |
| cakesandbakes.com | Not collected | Terms bar copying without permission |
| baked.pk, kitchencuisine.com.pk, telex.pk | Not collected | Shopify `agents.md` requires Web Bot Auth |
| olx.com.pk | Not collected | Home page returned HTTP 503; private sellers' listings |
| layersbakery.pk | Not collected | Unofficial price-listing site |
| breadbeyond.com | Not collected | All feed prices are zero |
| menu.com.pk, gourmetpakistan.com, kandns.pk | No prices | Company sites |
| gourmetfoods.pk | Not collected | No product prices seen as a guest; shop page asks for login |
| simplysufi.com | Ask permission | Loaded on a second try; terms 2.2 bar copying or storing site material without written permission |
| foodpanda.pk | Not collected | No prices on the home page; store pages not tested |

Bakery menus are written to `data/processed/bakery_products.parquet`, PriceOye to
`other_products.parquet`, and K&N's to `store_products.parquet`. None is in the daily run.

## Downloadable datasets

| Dataset | Type | Coverage | Link |
|---|---|---|---|
| PBS weekly SPI annex | Official (XLSX) | 51 items, 17 cities, weekly | [Index](https://www.pbs.gov.pk/price-statistics/), [03-12-2026](https://www.pbs.gov.pk/wp-content/uploads/2020/07/Annex_03.12.2026.xlsx) |
| WFP food prices (HDX) | Third-party compilation, CC BY-IGO | 2004-01 to 2026-10, monthly, 5 cities | [prices CSV](https://data.humdata.org/dataset/125455ff-c8a8-4f4b-9190-bf0e84559dc7/resource/8cf7a8a2-58a1-4c3f-bafe-f38af68d971b/download/wfp_food_prices_pak.csv), [markets CSV](https://data.humdata.org/dataset/125455ff-c8a8-4f4b-9190-bf0e84559dc7/resource/dfe6237b-7534-4610-af7d-0b7165726193/download/wfp_markets_pak.csv) |
| FAOSTAT via HDX | Official statistics, CC BY-IGO | 1991 to 2025 | [consumer price indices](https://data.humdata.org/dataset/75843def-7892-4ff4-857d-bedd6035e22c/resource/e855de3d-a26f-4445-8dde-8e82842f3937/download/pak_faostat_consumer_price_indices.csv), [producer prices](https://data.humdata.org/dataset/75843def-7892-4ff4-857d-bedd6035e22c/resource/237c57c8-841e-4cf5-836a-15babf1dfe95/download/pak_faostat_producer_prices.csv), [exchange rates](https://data.humdata.org/dataset/75843def-7892-4ff4-857d-bedd6035e22c/resource/a1a6fae8-277a-441e-be21-81f275165f5e/download/pak_faostat_exchange_rates.csv) |
| Open Data Pakistan | Old copy of WFP, CC BY | Last changed 2021-04 | [CSV](https://opendata.com.pk/dataset/ec1f8db6-4f93-4d11-b062-c38ac2a5d603/resource/9b42d48c-b689-44ca-a1df-8cf919c5e1d4/download/wfp_food_prices_pakistan.csv) |
| BazaarLens-PK (GitHub) | Third-party, provenance not verified | Reported as 350 rows, one date | [Repository](https://github.com/MohsinSaleem-SE/BazaarLens-PK) |
| Kaggle copies of WFP | Third-party, login needed | Duplicates of the above | [hussainaliarif](https://www.kaggle.com/datasets/hussainaliarif/pakistan-food-prices), [amaanfaheem](https://www.kaggle.com/datasets/amaanfaheem/pakistan-food-prices-2022) |

HDX names PBS as a source of the WFP series, so do not treat WFP and PBS as independent checks.
No downloadable supermarket product dataset with history was found.

## Unified schema

`data/processed/store_products.parquet`: `collection_date`, `platform`, `city`, `product_id`,
`product_name`, `brand`, `category`, `subcategory`, `pack_size`, `unit` (kg, l, piece),
`original_price`, `selling_price`, `discount_percentage`, `price_per_kg`, `price_per_litre`,
`availability`, `product_url`, `item_key`. One row per platform, product and day.

`data/processed/official_prices.parquet`: `date`, `source`, `city`, `commodity`, `unit`,
`price`, `price_type`, `item_key`. The price is per `unit` as the source states it, so divide by
`pack_size` in `mapping/map_product.csv` before comparing PBS with other sources.

Limits: Metro `product_url` is the category page. `brand` and `subcategory` can be empty.
`pack_size` is empty when the name does not state it clearly.

## Product matching and units

1. Map by exact source name in `mapping/map_product.csv`. Renamed products stop matching, so
   list unmatched names after each run and review them.
2. Mark `like_for_like`. Compare official with store prices only where it is `yes`.
3. Read pack size from the name (`pipeline/units.py`), including multipacks. Return nothing
   when unclear, such as a carton with no count.
4. Convert to price per kg or litre. Eggs stay per piece or dozen; bread stays per loaf.
5. Match across stores on brand, variant and pack size. Use fuzzy matching only to suggest
   candidates for a person to approve.
6. Flag, do not delete, a price that moves more than 50% in a day.

## Daily pipeline

| Step | Tool | State |
|---|---|---|
| Collect and save raw responses | Python, Requests, Playwright | Built |
| Raw storage | Cloudflare R2 | Code written, not tested against a bucket |
| Schedule | GitHub Actions, 06:00 PKT | Workflow file written, never run |
| Initial processing to Parquet | Pandas | Built; reads local files only |
| Cleaning at scale | PySpark | Not built; needs a newer Java |
| Warehouse and models | MotherDuck, dbt | Not built |
| Local orchestration | Airflow | Not built |

## Coverage against the target

- Official prices include Lahore, Karachi, Islamabad, Rawalpindi and Faisalabad.
- Current store prices cover Lahore only. Islamabad (Online Cash and Carry) needs verification.
- No store source yet for Karachi, Rawalpindi or Faisalabad.
- Store history starts on 8 December 2026. It grows only when the collector runs.

## Bikes (checked 2026-12-08)

| Site | Result | Why |
|---|---|---|
| autodeals.pk | Collected | General robots rule allows; content signal says no AI training; terms are a disclaimer with no scraping or copying ban seen |

## Pharmacy (checked 2026-12-09)

| Site | Result | Why |
|---|---|---|
| [D. Watson](https://dwatson.pk) | Collected (top-level category pages, `?p=` pages) | robots allows; `/catalog/` and filter parameters avoided; terms have no scraping clause |
| [Dawaai](https://dawaai.pk) | Collected (A-Z medicine lists only) | robots allows; terms allow non-commercial personal use of the information (keep private). Category lists load through `/category/getmore`, which robots disallows, so OTC categories are not read |
| [Servaid](https://www.servaid.com.pk) | Not collected | Terms 11 bar "harvesting of data"; section 12 bars copying without permission |
| [Meri Pharmacy](https://meripharmacy.pk) | Not collected | Terms bar spidering, crawling and scraping; `agents.md` asks for UCP, no scripted workarounds |
| [Healthwire](https://healthwire.pk/pharmacy) | Not collected | Terms 7 bar copying or exploiting content without written permission |
| [Nova Health](https://novahealth.pk) | Not collected | robots disallows `/api/` and `?page=`, so listings cannot be paged |
| [Bashir Son's](https://bashirsonspharmacy.com) | Not collected | No robots.txt and no terms page found (both return the app's 404 page), so permission is not verified |
| [Ecolux](https://ecolux.com.pk) | Collected 533 priced products (656 listed) | WooCommerce Store API; robots allows `*`; no terms page (only a privacy policy); robots bars AI training crawlers, which this is not |
| clopal.com, alfatah.com.pk, powerhouseexpress.com.pk, zamzamstore.com.pk, alladin.pk, digilog.pk | Not collected | Shopify `agents.md` requires Web Bot Auth for server requests |
| [Electrobes](https://electrobes.com) | Not scraped | Terms 7 bar attempts to "scrape" the site |
| Al-Fatah, Clopal, Digilog, Electrobes, Zam Zam Store: saved pages | 8,981 products read from pages the user saved | Private use only; must not be published or shared |
| houseoftools.com.pk, thetoolsstore.com.pk, ingcotool.pk | Collected (tool shops, 2026-12-10) | WooCommerce Store API; robots allows; no scraping or copying ban found (House of Tools has no terms page, The Tools Store only a privacy policy) |
| totaltool.pk | Not collected | Terms bar republishing, reproducing or copying material |
| toolsmart.pk, ktools.pk, pakistanpowertools.com | Not collected | Shopify `agents.md` requires Web Bot Auth for server requests |
| porta.pk, iqbalsanitary.com, subrangpaintpalace.com, pakcommunications.com | Collected (2026-12-13) | WooCommerce Store API; no scraping ban found |
| sanitary.pk, mbcommunication.com.pk, pakpaintstore.com | Collected from listing pages (2026-12-13) | No scraping ban found; sanitary.pk has no robots.txt and an empty terms page |
| tkmtradingshop, sanitariopk, burhanisanitary, reliancesanitary, shop.berger.com.pk, diamondpaints, blackcopper.pk, zzmarts | Not collected | Shopify `agents.md` requires Web Bot Auth |
| microtech.net.pk, w11stop.com | Not collected | Terms bar copying or reproducing without written permission |
| tejar.pk | Not collected | Listings load through `/tejar_ajax/`, which robots disallows |
| masterpaints.com | Not collected | No prices seen on catalogue pages |
| cementbaba.com | Collected (17 cement and tile bond listings, 2026-12-13) | WooCommerce Store API; robots.txt allows all; terms reserve rights but do not ban automated reading; private use, pictures linked not copied |
| esupplier.pk, toolstation.com.pk, asiantoolscenter.com, myperfume.pk | Collected (tools and perfume, 2026-12-13) | WooCommerce Store API; no scraping ban found (Asian Tools Center and MyPerfume have no real terms page) |
| scentnblush.com | Collected from product pages (2026-12-13) | Robots allows; terms page carries no scraping ban |
| purchaser.com.pk | Not collected | Terms claim the listings and bar use without written consent |
| automaxtools.pk | Not collected | Returns 403 to automated requests |
| perfumehut.pk | Not collected | Robots bars AI crawlers |
| precisefumes, theperfumepalette, junaidjamshed, edenrobe, malak, autohub, asgharali, misky, althaqafah, perfumedaddy | Not collected | Shopify `agents.md` requires Web Bot Auth |
| munawer.pk, qudratullah.com.pk | Not collected | Not mainly perfume shops; Munawer's robots also disallows `/wp-json/` |
| [Dvago](https://www.dvago.pk) | Not scraped. 3,497 products read from pages the user saved, private use only | Terms 12.1 ban spidering, crawling and scraping; section 2 bars copying without written permission. The user chose to use their own saved pages for private research, so the data must not be published or shared |
