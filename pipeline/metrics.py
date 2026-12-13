"""Calculations behind the dashboard, on wide price tables (rows: dates, columns: items).

"Inflation" here is the change in an equal-weight index of essential foods. It is not the
official consumer price index, which weights items by household spending.
"""
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.seasonal import STL


def wide(prices: pd.DataFrame, columns="item_key") -> pd.DataFrame:
    """Average over cities, after averaging products within a city (two ghee packs, for one)."""
    if prices.empty:
        return pd.DataFrame()
    city = prices.groupby(["date", "city", "item_key", columns] if columns != "item_key"
                          else ["date", "city", "item_key"]).price.mean()
    return city.groupby(["date", columns]).mean().unstack()


def filled(table: pd.DataFrame) -> pd.DataFrame:
    """Gaps inside a series filled between their neighbours; ends stay empty."""
    return np.exp(np.log(table).interpolate(limit_area="inside"))


def index(table: pd.DataFrame) -> pd.Series:
    """Equal-weight index of the columns, 100 at the first date."""
    if table.empty:
        return pd.Series(dtype=float)
    return np.exp(np.log(filled(table)).diff().mean(axis=1).fillna(0).cumsum()) * 100


def settled(table: pd.DataFrame, share: float = 2 / 3) -> pd.DataFrame:
    """The table from the first date on which enough of its items have a price.

    WFP followed only rice and flour here before 2013, so an index of "food" must not start in 2004.
    """
    if table.empty:
        return table
    enough = filled(table).notna().mean(axis=1) >= share
    return table.loc[enough.idxmax():] if enough.any() else table.iloc[:0]


def basket(prices: pd.DataFrame) -> pd.DataFrame:
    """Cost per date and city of one unit of each item that every city reports on every date.

    Holding the items fixed stops the cost moving just because an item is missing somewhere.
    """
    if prices.empty:
        return pd.DataFrame()
    cube = prices.groupby(["date", "city", "item_key"]).price.mean().unstack()
    cube = cube.dropna(axis=1)
    out = cube.sum(axis=1).unstack("city")
    out.attrs["items"] = list(cube.columns)
    return out


def month_means(table: pd.DataFrame, least: int = 2) -> pd.DataFrame:
    """Monthly averages of weekly prices, leaving out months with fewer than `least` weeks."""
    month = table.index.to_period("M")
    weeks = pd.Series(1, table.index).groupby(month).sum()
    out = table.groupby(month).mean()
    out = out[weeks >= least]
    out.index = out.index.to_timestamp()
    return out


def change(table, periods: int = 1):
    """Percent change over `periods` rows; the rows must be evenly spaced."""
    return table.pct_change(periods, fill_method=None) * 100


def contributions(prices: pd.DataFrame, category: dict, start, end) -> pd.Series:
    """Percentage points each category adds to the basket's change between two dates."""
    cube = prices[prices.date.isin([start, end])].groupby(["date", "city", "item_key"]).price.mean().unstack()
    cube = cube.dropna(axis=1).groupby("date").mean()
    if len(cube) < 2:
        return pd.Series(dtype=float)
    step = (cube.loc[end] - cube.loc[start]) / cube.loc[start].sum() * 100
    return step.groupby(step.index.map(category)).sum().sort_values(ascending=False)


def regression(x: pd.Series, y: pd.Series) -> dict | None:
    """Straight-line fit with r and the share of variation explained."""
    both = pd.concat([x, y], axis=1).dropna()
    if len(both) < 8 or both.iloc[:, 0].nunique() < 3:
        return None
    fit = stats.linregress(both.iloc[:, 0], both.iloc[:, 1])
    return {"slope": fit.slope, "intercept": fit.intercept, "r": fit.rvalue, "r2": fit.rvalue ** 2,
            "p": fit.pvalue, "n": len(both), "x": both.iloc[:, 0], "y": both.iloc[:, 1]}


def decompose(series: pd.Series) -> pd.DataFrame | None:
    """Trend, repeating seasonal pattern (percent) and what is left, for a monthly price."""
    monthly = np.log(series.dropna().asfreq("MS")).interpolate()
    if len(monthly) < 36:
        return None
    fit = STL(monthly, period=12, robust=True).fit()
    return pd.DataFrame({"price": np.exp(monthly), "trend": np.exp(fit.trend),
                         "seasonal": (np.exp(fit.seasonal) - 1) * 100,
                         "unexplained": (np.exp(fit.resid) - 1) * 100})


def last_valid_change(table: pd.DataFrame, weeks: int) -> pd.Series:
    """Percent change from the date `weeks` before the latest one, if that week was reported."""
    if table.empty:
        return pd.Series(dtype=float)
    before = table.index[-1] - pd.Timedelta(weeks=weeks)
    if before not in table.index:
        earlier = table.index[table.index <= before]
        if earlier.empty:
            return pd.Series(np.nan, table.columns)
        before = earlier[-1]
    return (table.iloc[-1] / table.loc[before] - 1) * 100
