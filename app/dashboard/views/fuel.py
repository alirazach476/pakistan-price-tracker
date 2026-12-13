import pandas as pd
import streamlit as st

from pipeline import metrics

from .. import charts, data, insights, ui

ENERGY = (("electricity", "Electricity", "Electricity Charges for Q1*", "Rs per unit"),
          ("gas", "Gas", "Gas Charges for Q1", "Rs per MMBTU"),
          ("firewood", "Firewood", "Firewood Whole", "Rs per 40 kg"))


def lag_grid(table: pd.DataFrame, driver: str) -> pd.DataFrame:
    """Correlations of one driver with each food: delays across, foods down."""
    grid = table[table.driver == driver].pivot_table(index="item", columns="lag", values="r")
    grid.index = [data.names().get(i, i) for i in grid.index]
    grid.columns = ["same month" if n == 0 else f"{n} mo. later" for n in grid.columns]
    return grid


def against_food(f, driver: str, line: pd.Series, key: str):
    """Index lines, a scatter with its fitted line, and correlations by delay, for one driver."""
    food = metrics.index(metrics.settled(metrics.wide(data.monthly()).asfreq("MS").drop(columns=data.FUEL, errors="ignore")))
    both = f.crop(pd.DataFrame({driver: line, "Food": food})).dropna()
    left, right = st.columns(2)
    with left:
        ui.chart(f"{key}_food", f"{driver} and food prices",
                 charts.lines(both / both.iloc[0] * 100, unit=f"{both.index[0]:%b %Y} = 100", base=100) if len(both) > 1 else None,
                 "Monthly, both starting at 100. Food is the WFP five-city average, from the month when "
                 "two-thirds of its items are priced.", both,
                 "The monthly data ends before this period.")
    with right:
        yearly = f.crop(metrics.change(pd.DataFrame({driver: line, "Food": food}), 12).dropna())
        ui.chart(f"{key}_yoy", f"Yearly change: {driver.lower() if driver != 'US dollar' else driver} and food",
                 charts.lines(yearly, unit="%", base=0) if len(yearly) > 1 else None,
                 "Each month against the same month a year earlier.", yearly, "Choose a longer period.")
    left, right = st.columns([1, 1.2])
    with left, ui.card(f"{key}_scatter", "Do monthly changes line up?", "Each dot is one month; the line is the best straight fit."):
        lag = st.segmented_control("Food change", [0, 1, 2, 3], default=0, required=True, key=f"{key}_lag",
                                   format_func=lambda n: "same month" if n == 0 else f"{n} mo. later")
        step = f.crop(metrics.change(pd.DataFrame({driver: line, "Food": food})))
        fit = metrics.regression(step[driver].shift(lag), step.Food)
        if fit:
            ui.plot(f"{key}_scatter", charts.scatter_fit(fit, f"{driver}, %", "Food, %"))
            st.caption(f"r = {fit['r']:.2f}. {driver} accounts for {fit['r2']:.0%} of the variation in food ({fit['n']} months).")
        else:
            ui.nothing("Needs at least 8 months of data.")
    with right:
        links = insights.relationships()
        grid = lag_grid(links, driver)
        ui.chart(f"{key}_lags", f"{driver} and each food, by delay", charts.heatmap(grid, "+.2f", "", limit=0.6, label="r"),
                 "Correlation of monthly changes, whole history. " + insights.held_note(links, driver), grid)
    ui.causation()


def fossil_fuels(f):
    """International prices in dollars, one chart for each kind so units never share an axis."""
    table = data.fossils()
    if table.empty:
        ui.nothing("Run `python -m pipeline.construction` to download them.", "No world fuel prices yet")
        return
    st.caption("World Bank monthly averages in US dollars. International market prices, not what is paid at a pump or "
               "depot in Pakistan.")
    wide = table.reset_index().pivot_table(index="date", columns="commodity", values="price")
    latest = wide.iloc[-1]
    for start in range(0, len(wide.columns), 4):
        for column, name in zip(st.columns(4), list(wide.columns)[start:start + 4]):
            line = wide[name].dropna()
            unit = table[table.commodity == name].unit.iloc[0]
            step = (line.iloc[-1] / line.iloc[-13] - 1) * 100 if len(line) > 12 else None
            with column:
                ui.kpi(f"fossil_{start}_{list(wide.columns).index(name)}", name, f"${latest[name]:,.2f}", unit.split(" per ")[1],
                       ui.delta(step, "in 12 months"), line.tail(60))
    shown = f.crop(wide)
    for kind in ("Coal", "Crude oil", "Natural gas"):
        columns = list(table[table.kind == kind].commodity.unique())
        unit = table[table.kind == kind].unit.iloc[0]
        lines = shown[columns].dropna(how="all")
        ui.chart(f"fossil_{kind.split()[0].lower()}", kind,
                 charts.lines(lines, unit=unit, number=",.2f") if len(lines) > 1 else None,
                 f"{unit}, monthly.", lines, "Choose a longer period.")


def render(f):
    ui.head("Fuel & energy", "Petrol, diesel, LPG and household energy, and whether food prices follow them.")
    names = data.names()
    fuel = data.weekly()[lambda p: p.item_key.isin(data.FUEL)]
    table = metrics.wide(f.official(fuel, what=False))
    if table.empty:
        ui.nothing("No fuel prices in this period.")
        return
    month, half = metrics.last_valid_change(table, 4), metrics.last_valid_change(table, 26)
    for column, key, unit in zip(st.columns(3), data.FUEL, ("per litre", "per litre", "per kg")):
        with column:
            after = "in 4 weeks" + (f"; {half[key]:+.0f}% in 26 weeks" if pd.notna(half.get(key)) else "")
            ui.kpi(f"fuel_{key}", names[key], f"Rs {table[key].iloc[-1]:,.1f}", unit, ui.delta(month.get(key), after),
                   table[key], ":material/local_gas_station:")
            if st.button("Details", key=f"open_fuel_{key}", type="tertiary", icon=":material/open_in_new:"):
                ui.open_product(f"o:{key}")
    prices, food, home, world = st.tabs(["Prices", "Fuel and food", "Household energy", "World coal, oil and gas"])

    with prices:
        left, right = st.columns(2)
        with left:
            ui.chart("fuel_week", "Petrol and diesel, weekly",
                     charts.lines(table[["petrol", "diesel"]].rename(columns=names), unit="Rs per litre"),
                     f"{f.place}. Pakistan Bureau of Statistics.", table.rename(columns=names))
        with right:
            source, where = f.monthly(what=False)
            long = metrics.wide(source[source.item_key.isin(["petrol", "diesel"])])
            long = long.rename(columns=names)[[names["petrol"], names["diesel"]]] if len(long) else long
            ui.chart("fuel_long", "Petrol and diesel, long history",
                     charts.lines(long, unit="Rs per litre") if len(long) > 1 else None,
                     f"WFP monthly, {where}.", long, "The monthly data ends before this period.")
        left, right = st.columns(2)
        with left:
            ui.chart("lpg", "LPG, weekly", charts.lines(table[["lpg"]].rename(columns=names), unit="Rs per kg", height=400),
                     f.place, table["lpg"])
        with right:
            last = fuel[(fuel.item_key == "lpg") & (fuel.date == table.index[-1])]
            city = last.groupby("city").price.mean().sort_values(ascending=False)
            ui.chart("lpg_city", "LPG by city",
                     charts.bars(city, prefix="Rs ", highlight=f.city if f.city in city else None, height=400),
                     "Per kg, latest week.", city.rename("rs_per_kg"))
    with food:
        driver = st.segmented_control("Fuel", ["Diesel", "Petrol"], default="Diesel", required=True, key="fuel_driver")
        against_food(f, driver, insights.drivers()[driver].asfreq("MS"), "fuel")
    with home:
        energy = data.energy()
        local = f.city in set(energy.city)
        shown = f.crop((energy[energy.city == f.city] if local else energy)
                       .groupby(["date", "commodity"]).price.mean().unstack())
        st.caption("Charges as published by the Pakistan Bureau of Statistics. Gas and electricity are for the lowest use "
                   "band, so they are not a typical bill.")
        for column, (key, title, name, unit) in zip(st.columns(3), ENERGY):
            with column:
                has = name in shown and shown[name].notna().sum() > 1
                line = shown[[name]].rename(columns={name: title}).dropna() if has else None
                ui.chart(f"energy_{key}", title, charts.lines(line, unit=unit, height=260, number=",.2f") if has else None,
                         f.city if local else "Average of all cities", line)
    with world:
        fossil_fuels(f)
