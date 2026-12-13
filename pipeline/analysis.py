"""Analysis of the warehouse (plan section 8): price changes, fuel and dollar, cities, alerts.

Used by analysis/price_analysis.ipynb. Everything here is correlation, not proof of cause.
Flagged (suspicious) rows are left out.
"""
import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from scipy import stats
from statsmodels.stats.multitest import multipletests

WAREHOUSE = "data/warehouse/prices.duckdb"
BLUE, ORANGE, AQUA, RED = "#257de0", "#f47230", "#00b894", "#ec4647"
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
DIVERGING = LinearSegmentedColormap.from_list("blue_red", [BLUE, "#efefef", RED])
# Too few months in the WFP series to use (salt stops in 2018, daal chana starts in 2026).
SPARSE = ["salt", "daal_chana"]


def load(path: str = WAREHOUSE) -> dict:
    con = duckdb.connect(path, read_only=True)
    q = lambda sql: con.sql(sql).df()
    prices = q("""
        select d.date, f.item_key, c.city, f.source_key, f.price_type, f.source_product_name,
               f.unit_price_per_kg_or_l as price, f.like_for_like
        from gold.fact_price f join gold.dim_date d using (date_key)
        join gold.dim_city c using (city_key) where not f.is_suspicious
        union all
        select d.date, f.fuel_key, c.city, f.source_key, f.price_type, f.fuel_key,
               f.price_per_unit, true
        from gold.fact_fuel_price f join gold.dim_date d using (date_key)
        join gold.dim_city c using (city_key) where not f.is_suspicious""")
    usd = q("""select d.date, f.average_rate as price from gold.fact_fx_rate f
               join gold.dim_date d using (date_key)
               where currency = 'USD' and source = 'worldbank_gem' order by 1""")
    items = q("select item_key, item_name from gold.dim_item")
    con.close()
    prices["date"], usd["date"] = pd.to_datetime(prices.date), pd.to_datetime(usd.date)
    return {"prices": prices, "usd": usd.set_index("date").price,
            "names": dict(zip(items.item_key, items.item_name))}


def weekly_national(prices: pd.DataFrame) -> pd.DataFrame:
    """PBS weekly price per item (rows: date), averaged over the cities."""
    pbs = prices[(prices.source_key == "pbs_spi") & (prices.price_type == "avg")]
    # A city lists two ghee products, so average within the city first.
    city = pbs.groupby(["date", "city", "item_key"]).price.mean()
    return city.groupby(["date", "item_key"]).mean().unstack()


def monthly_national(prices: pd.DataFrame) -> pd.DataFrame:
    """WFP monthly retail price per item (rows: month start), averaged over five cities."""
    wfp = prices[prices.source_key == "wfp_hdx"]
    wide = wfp.groupby(["date", "item_key"]).price.mean().unstack()
    wide.index = wide.index.to_period("M").to_timestamp()
    return wide.asfreq("MS")  # a missing month stays empty instead of joining two others


def log_change(wide):
    """Change from one row to the next; empty if either side is missing."""
    return np.log(wide).diff()


def change_table(weekly: pd.DataFrame) -> pd.DataFrame:
    """Change over the whole period, the latest week and four weeks, and volatility."""
    full = weekly.asfreq("7D")
    last = full.index[-1]
    out = pd.DataFrame({
        "first_price": weekly.apply(lambda s: s.dropna().iloc[0]),
        "latest_price": weekly.apply(lambda s: s.dropna().iloc[-1]),
        "week_pct": full.pct_change(1, fill_method=None).loc[last] * 100,
        "four_week_pct": full.pct_change(4, fill_method=None).loc[last] * 100,
        "volatility_pct": full.pct_change(fill_method=None).std() * 100})
    out["period_pct"] = (out.latest_price / out.first_price - 1) * 100
    return out.sort_values("period_pct", ascending=False)


def food_index(monthly: pd.DataFrame, fuel: list) -> pd.Series:
    """Equal-weight food price index: the average monthly change over the items, chained.

    A missing month is filled in between its neighbours first; leaving it empty would drop the
    change across the gap from the index for good.
    """
    food = np.log(monthly.drop(columns=fuel + SPARSE, errors="ignore")).interpolate(limit_area="inside")
    return np.exp(food.diff().mean(axis=1).fillna(0).cumsum()) * 100


def lagged_correlations(changes: pd.DataFrame, drivers: pd.DataFrame, lags: range,
                        least: int = 24) -> pd.DataFrame:
    """Correlation of each item's change with each driver's change `lag` steps earlier.

    p_adjusted is corrected (Benjamini-Hochberg) for testing all the combinations. A few crisis
    months can create a correlation on their own, so `holds` also asks the rank correlation,
    which such months cannot dominate, to pass the same test.
    """
    rows = []
    for item in changes.columns:
        for driver in drivers.columns:
            for lag in lags:
                pair = pd.concat([changes[item], drivers[driver].shift(lag)], axis=1).dropna()
                if len(pair) < least:
                    continue
                r, p = stats.pearsonr(pair.iloc[:, 0], pair.iloc[:, 1])
                rank = stats.spearmanr(pair.iloc[:, 0], pair.iloc[:, 1])
                rows.append({"item": item, "driver": driver, "lag": lag, "r": r,
                             "rank_r": rank.statistic, "p": p, "rank_p": rank.pvalue,
                             "n": len(pair)})
    out = pd.DataFrame(rows)
    out["p_adjusted"] = multipletests(out.p, method="fdr_bh")[1]
    out["rank_p_adjusted"] = multipletests(out.rank_p, method="fdr_bh")[1]
    out["holds"] = (out.p_adjusted < 0.05) & (out.rank_p_adjusted < 0.05)
    return out


def city_differences(prices: pd.DataFrame) -> pd.DataFrame:
    """Friedman test per item: do cities differ, comparing them within the same week?"""
    pbs = prices[(prices.source_key == "pbs_spi") & (prices.price_type == "avg")]
    rows = []
    for item, group in pbs.groupby("item_key"):
        wide = group.pivot_table(index="date", columns="city", values="price").dropna()
        mean = wide.mean().sort_values()
        rows.append({"item": item, "cheapest": mean.index[0], "dearest": mean.index[-1],
                     "spread_pct": (mean.iloc[-1] / mean.iloc[0] - 1) * 100, "weeks": len(wide),
                     "p": stats.friedmanchisquare(*wide.T.values).pvalue
                     if (wide.nunique(axis=1) > 1).any() else 1.0})
    out = pd.DataFrame(rows)
    out["p_adjusted"] = multipletests(out.p, method="holm")[1]
    return out.sort_values("spread_pct", ascending=False).reset_index(drop=True)


def basket_by_city(prices: pd.DataFrame, fuel: list) -> pd.Series:
    """Latest week: one kg, litre, dozen or loaf of each food item priced in every city."""
    pbs = prices[(prices.source_key == "pbs_spi") & (prices.price_type == "avg")
                 & ~prices.item_key.isin(fuel)]
    latest = pbs[pbs.date == pbs.date.max()]
    wide = latest.pivot_table(index="city", columns="item_key", values="price")
    # Drop an item some city lacks, rather than dropping the city.
    basket = wide.dropna(axis=1).sum(axis=1).sort_values()
    basket.attrs["items"] = int(wide.dropna(axis=1).shape[1])
    return basket


def alerts(weekly: pd.DataFrame, window: int = 8, limit: float = 3.0) -> pd.DataFrame:
    """Weekly jumps far outside the item's own previous `window` weeks."""
    change = weekly.asfreq("7D").pct_change(fill_method=None) * 100
    before = change.shift(1).rolling(window, min_periods=5)
    # The floor stops a price that never moved from turning a tiny step into an alert.
    z = (change - before.mean()) / before.std().clip(lower=1.0)
    found = z[z.abs() > limit].stack().dropna()
    return pd.DataFrame([{"date": d.date(), "item": i, "change_pct": change.at[d, i], "z": v}
                         for (d, i), v in found.items()],
                        columns=["date", "item", "change_pct", "z"])


def official_vs_store(prices: pd.DataFrame, fuel: list) -> pd.DataFrame:
    """Like-for-like shop prices beside the latest PBS price in Lahore."""
    pbs = prices[(prices.source_key == "pbs_spi") & (prices.price_type == "avg")
                 & (prices.city == "Lahore")]
    official = pbs[pbs.date == pbs.date.max()].groupby("item_key").price.mean()
    store = prices[prices.source_key.isin(["metro", "rainbow"]) & prices.like_for_like
                   & ~prices.item_key.isin(fuel)]
    out = store.groupby(["source_key", "item_key"]).price.median().rename("store").reset_index()
    out["official"] = out.item_key.map(official)
    out["gap_pct"] = (out.store / out.official - 1) * 100
    return out.dropna()


def _style(ax, title: str, note: str = ""):
    ax.set_title(title, loc="left", color=INK, fontsize=12, pad=22 if note else 8)
    if note:
        ax.text(0, 1.015, note, transform=ax.transAxes, color=MUTED, fontsize=9)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#c2c2c2")
    ax.tick_params(colors=MUTED, length=0, labelsize=9)


def plot_changes(table: pd.DataFrame, names: dict, note: str):
    data = table.period_pct.sort_values()
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.barh([names[i] for i in data.index], data, height=0.7,
            color=[RED if v > 0 else BLUE for v in data])
    ax.axvline(0, color="#c2c2c2", linewidth=1)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for y, v in enumerate(data):
        ax.annotate(f"{v:+.0f}%", (v, y), xytext=(3 if v >= 0 else -3, 0),
                    textcoords="offset points", va="center", ha="left" if v >= 0 else "right",
                    fontsize=8, color=INK)
    ax.margins(x=0.12)
    _style(ax, "Price change in 2026 (red up, blue down)", note)
    fig.tight_layout()
    return fig


def plot_index(series: dict, note: str):
    """Several monthly series on one scale, each set to 100 in the first shared month."""
    wide = pd.concat(series, axis=1).dropna()
    wide = wide / wide.iloc[0] * 100
    fig, ax = plt.subplots(figsize=(9, 4.8))
    # Push end labels apart when two lines finish close together.
    gap = (wide.max().max() - wide.min().min()) * 0.04
    ends, previous = {}, -np.inf
    for name, value in wide.iloc[-1].sort_values().items():
        previous = ends[name] = max(value, previous + gap)
    for name, color in zip(wide.columns, (BLUE, ORANGE, AQUA)):
        ax.plot(wide.index, wide[name], color=color, linewidth=2, label=name)
        ax.annotate(f"{wide[name].iloc[-1]:.0f}", (wide.index[-1], ends[name]),
                    xytext=(5, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9, labelcolor=INK)
    _style(ax, f"Food, diesel and the dollar ({wide.index[0]:%b %Y} = 100)", note)
    fig.tight_layout()
    return fig


def plot_correlations(table: pd.DataFrame, names: dict, step: str, title: str):
    wide = table.pivot_table(index="item", columns=["driver", "lag"], values="r")
    marked = table.pivot_table(index="item", columns=["driver", "lag"], values="holds")
    fig, ax = plt.subplots(figsize=(9, 0.36 * len(wide) + 2))
    image = ax.imshow(wide, cmap=DIVERGING, vmin=-0.6, vmax=0.6, aspect="auto")
    ax.set_xticks(range(wide.shape[1]), [f"{d}\n{lag} {step}" for d, lag in wide.columns])
    ax.set_yticks(range(len(wide)), [names.get(i, i) for i in wide.index])
    for y in range(wide.shape[0]):
        for x in range(wide.shape[1]):
            value, holds = wide.iat[y, x], marked.iat[y, x]
            if pd.notna(value):
                ax.text(x, y, f"{value:.2f}" + ("*" if holds == 1 else ""), ha="center",
                        va="center", fontsize=8, color="#ffffff" if abs(value) > 0.45 else INK)
    _style(ax, title, "Correlation of price changes; * holds in both the ordinary and the rank test")
    ax.spines["bottom"].set_visible(False)
    fig.colorbar(image, ax=ax, shrink=0.5, label="correlation")
    fig.tight_layout()
    return fig


def plot_basket(basket: pd.Series, note: str):
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh(basket.index, basket, color=BLUE, height=0.7)
    for y, v in enumerate(basket):
        ax.annotate(f"Rs {v:,.0f}", (v, y), xytext=(3, 0), textcoords="offset points",
                    va="center", fontsize=8, color=INK)
    ax.margins(x=0.12)
    ax.set_xticks([])
    _style(ax, "Cost of the same food basket by city", note)
    ax.spines["bottom"].set_visible(False)
    fig.tight_layout()
    return fig
