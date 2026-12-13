"""Plain-language observations worked out from the data by fixed rules (no language model)."""
import pandas as pd
import streamlit as st

from pipeline import analysis, catalogue, metrics

from . import data
from .filters import Filters


def movers(table: pd.DataFrame, weeks: int = 4) -> pd.Series:
    return metrics.last_valid_change(table, weeks).dropna().sort_values(ascending=False)


def drivers() -> pd.DataFrame:
    table = metrics.wide(data.monthly())
    out = pd.DataFrame({"Petrol": table.get("petrol"), "Diesel": table.get("diesel")})
    out["US dollar"] = data.rates()["USD"].reindex(out.index)
    return out


@st.cache_data(show_spinner=False)
def _relationships(stamp) -> pd.DataFrame:
    table = metrics.wide(data.monthly()).asfreq("MS")
    food = table.drop(columns=data.FUEL, errors="ignore")
    change = analysis.log_change(food)
    change["All food"] = analysis.log_change(metrics.index(metrics.settled(food)).to_frame("x")).x
    return analysis.lagged_correlations(change, analysis.log_change(drivers().asfreq("MS")), range(4))


def relationships() -> pd.DataFrame:
    """Monthly changes of each food against fuel and the dollar, 0 to 3 months earlier."""
    return _relationships(data.warehouse_stamp())


def held_note(links: pd.DataFrame, driver: str) -> str:
    """Which foods' link with a driver passed both tests, in words."""
    part = links[(links.driver == driver) & links.holds]
    if part.empty:
        return "No pair passed both the ordinary and the rank test."
    foods = sorted({data.names().get(i, i) for i in part["item"]})
    return "Passed both the ordinary and the rank test: " + ", ".join(foods) + "."


def _others(step: pd.Series, names: dict, none: str) -> str:
    if len(step) < 2:
        return none
    return "Next: " + ", ".join(f"{names[i]} {v:+.0f}%" for i, v in step.iloc[1:4].items()) + "."


def build(f: Filters) -> list[dict]:
    """[{kind, title, body, tone}] for the chosen place, items and period."""
    names, out = data.names(), []

    def add(kind, title, body, tone="info"):
        out.append({"kind": kind, "title": title, "body": body, "tone": tone})

    table = metrics.wide(f.official(data.weekly(), food=True))
    if len(table) > 4:
        step = movers(table)
        span = f"in the 4 weeks to {table.index[-1]:%d %b %Y}"
        rises, falls = step[step > 0.5], step[step < -0.5][::-1]
        if len(rises):
            add("rise", f"{names[rises.index[0]]} rose most: {rises.iloc[0]:+.0f}% {span}",
                _others(rises, names, "No other item rose by more than half a percent."), "up")
        if len(falls):
            add("fall", f"{names[falls.index[0]]} fell most: {falls.iloc[0]:+.0f}% {span}",
                _others(falls, names, "No other item fell by more than half a percent."), "down")
        swing = metrics.change(table.asfreq("7D")).std()
        swing = swing.groupby(data.items().category.reindex(swing.index)).mean().dropna().sort_values()
        if len(swing) > 1:
            add("volatile", f"Least steady category: {swing.index[-1]}",
                f"A typical weekly change is about {swing.iloc[-1]:.1f}%, against {swing.iloc[0]:.1f}% for "
                f"{swing.index[0]}.", "watch")
        jumps = analysis.alerts(table)
        if len(jumps):
            last = jumps.sort_values("date").iloc[-1]
            add("jump", f"Latest unusual move: {names[last['item']]} {last.change_pct:+.0f}% in the week of "
                        f"{last.date:%d %b %Y}",
                f"Weekly changes far outside an item's previous 8 weeks: {len(jumps)} in this period.", "watch")

    costs = f.basket(place=False)
    if len(costs) and costs.shape[1] > 1:
        now = costs.iloc[-1].sort_values()
        add("city", f"{now.index[0]} is the cheapest city and {now.index[-1]} the dearest",
            f"The same {len(costs.attrs['items'])} items cost Rs {now.iloc[0]:,.0f} and Rs {now.iloc[-1]:,.0f} in the "
            f"week of {costs.index[-1]:%d %b %Y}, a gap of {(now.iloc[-1] / now.iloc[0] - 1) * 100:.0f}%.")

    if data.has_shops():
        products = data.products()
        same = catalogue.matches(products[products.shop_type == "Grocery"])
        same = same[~same.suspect & ~same.tie]
        if len(same):
            wins = same.cheapest.value_counts()
            add("shop", f"{wins.index[0]} is most often the cheapest grocery shop",
                f"It had the lowest price for {wins.iloc[0]} of the {len(same)} products with one cheapest shop. "
                "Shops that share more products can win more. Shops were read on 8–9 December 2026; Online Cash & Carry's prices may be out of date.")

    links = relationships()
    held = links[links.holds]
    if len(held):
        best = held.sort_values("r", ascending=False).drop_duplicates(["item", "driver"]).head(3)
        told = ", ".join(f"{names.get(r['item'], r['item'])} with {r['driver']} (r = {r['r']:.2f})"
                         for _, r in best.iterrows())
        add("link", "Few foods move with fuel or the dollar, and only weakly",
            f"Of {links.groupby(['item', 'driver']).ngroups} pairs tested, the strongest that passed both tests: {told}. "
            "This is correlation, not proof of cause.")
    else:
        add("link", "No steady link between food and fuel or the dollar",
            "No pair passed both the ordinary and the rank test. This is correlation, not proof of cause.")
    return out
