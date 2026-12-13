import pandas as pd
import streamlit as st

from pipeline import metrics

from .. import charts, data, ui
from .fuel import against_food

NAMES = {"USD": "US dollar", "EUR": "Euro", "GBP": "British pound", "SAR": "Saudi riyal", "AED": "UAE dirham",
         "CNY": "Chinese yuan"}


def render(f):
    ui.head("Currency & exchange rates", "The rupee against six currencies, and whether food prices follow the dollar.")
    rates = data.rates()[list(NAMES)]
    shown = f.crop(rates)
    if len(shown) < 2:
        st.info(f"Official monthly rates end in {rates.index[-1]:%B %Y}, so this period has none. "
                "Showing the last 12 months available.")
        shown = rates.tail(12)
    yearly = metrics.change(rates.asfreq("MS"), 12)
    for column, code in zip(st.columns(4), ("USD", "EUR", "GBP", "SAR")):
        series = shown[code].dropna()
        with column:
            ui.kpi(f"fx_{code}", NAMES[code], f"Rs {series.iloc[-1]:,.2f}", f"{series.index[-1]:%b %Y}",
                   ui.delta(yearly[code].get(series.index[-1]), "in 12 months"), series, ":material/payments:")

    left, right = st.columns([1.6, 1])
    with left, ui.card("fx_trend", "Rupees per unit of currency",
                       "World Bank monthly averages. Rates other than the dollar are calculated from it.", shown):
        picked = st.pills("Currencies", list(NAMES), default=["USD"], selection_mode="multi", format_func=NAMES.get,
                          key="fx_pick", label_visibility="collapsed")
        if picked:
            ui.plot("fx_trend", charts.lines(shown[picked].rename(columns=NAMES), number=",.2f", height=430))
        else:
            ui.nothing("Pick a currency.")
    with right:
        grown = pd.Series({NAMES[c]: (shown[c].dropna().iloc[-1] / shown[c].dropna().iloc[0] - 1) * 100 for c in NAMES})
        grown = grown.sort_values(ascending=False)
        ui.chart("fx_change", "Change over the period", charts.bars(grown, "+.1f", suffix="%", signed=True),
                 f"{shown.index[0]:%b %Y} to {shown.index[-1]:%b %Y}. Orange means the rupee weakened.",
                 grown.rename("change_pct"))
        with ui.card("fx_open", "Open-market dollar"):
            market = data.open_market()
            if market.empty:
                ui.nothing("No open-market rate was collected.")
            else:
                last = market.iloc[-1]
                a, b = st.columns(2)
                a.metric("Buy", f"Rs {last.buy_rate:,.2f}")
                b.metric("Sell", f"Rs {last.sell_rate:,.2f}")
                days = market.date.nunique()
                st.caption(f"Forex.pk, {last.date:%d %b %Y}." + (" Only one day was collected, so there is no trend." if days == 1 else ""))

    daily = data.daily_rates()
    if len(daily):
        code = st.segmented_control("Latest daily rate", list(NAMES), default="USD", required=True, format_func=NAMES.get,
                                    key="fx_daily")
        line = daily[code].dropna()
        ui.chart("fx_daily", f"{NAMES[code]}: Rs {line.iloc[-1]:,.2f} on {line.index[-1]:%d %b %Y}",
                 charts.lines(line.to_frame(NAMES[code]), number=",.2f", height=300),
                 "Daily market mid rate (fawazahmed0 exchange-api). It differs a little from the World Bank's official average above, "
                 "so the two are not joined.", line.rename("rupees"))

    st.subheader("The dollar and food prices", anchor=False)
    against_food(f, "US dollar", data.rates()["USD"].asfreq("MS"), "usd")
