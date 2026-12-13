"""Navigation, top bar and error handling around every page."""
import json
import logging

import pandas as pd
import streamlit as st

from . import charts, data, filters, ui
from .views import (agents, cities, construction, currency, explorer, food, fuel, grocery, history, inflation, market, monitoring, overview,
                    product, sources)

log = logging.getLogger(__name__)
# section -> [(address, title, icon, page)]
MENU = {
    "": [("overview", "Overview", "dashboard", overview)],
    "Prices": [("food", "Food Price Intelligence", "nutrition", food),
               ("grocery", "Grocery Price Comparison", "storefront", grocery),
               ("products", "Product Explorer", "search", explorer),
               ("product", "Product", "sell", product),
               ("cities", "City Comparison", "map", cities),
               ("construction", "Construction Materials", "construction", construction)],
    "Economy": [("inflation", "Inflation Analytics", "trending_up", inflation),
                ("fuel", "Fuel & Energy", "local_gas_station", fuel),
                ("currency", "Currency & Exchange Rates", "currency_exchange", currency),
                ("history", "Historical Trends", "timeline", history)],
    "Insight": [("agents", "AI Agents", "smart_toy", agents),
                ("insights", "Market Insights", "lightbulb", market)],
    "Data": [("sources", "Data Sources", "database", sources),
             ("monitoring", "Pipeline Monitoring", "monitor_heart", monitoring)],
}
VIEWS = {address: view for group in MENU.values() for address, _, _, view in group}


def switch_theme(to: str):
    """Streamlit keeps each visitor's theme in the browser; set it for every page, then reload."""
    paths = ["/", *(f"/{address}" for address in VIEWS)]
    st.html(f"""<script>
      for (const p of {json.dumps(paths)}) localStorage.setItem("stActiveTheme-" + p + "-v2", JSON.stringify("{to}"));
      localStorage.setItem("stActiveTheme-" + location.pathname + "-v2", JSON.stringify("{to}"));
      location.reload();
    </script>""", unsafe_allow_javascript=True)


def status_line(chosen):
    """When the data was last updated, how fresh it is, and which filters are on."""
    raw, latest = data.raw_files(), data.weekly().date.max()
    days = (pd.Timestamp.now().normalize() - latest).days
    state, word = ui.age(days, 7)
    pills = "".join(f'<span class="ppt-pill">{ui.text(a)}</span>' for a in chosen.active())
    updated = f'<span class="muted">Last updated {raw.written.max():%d %b %Y, %H:%M}</span>' if len(raw) else ""
    st.html(f'<div class="ppt-status"><span class="ppt-pill">{ui.dot(state)} {word}: official prices are {days} days old</span>'
            f'{updated}{pills}</div>')


def show(view, chosen):
    try:
        view.render(chosen)
    except Exception as error:
        log.exception("page failed")
        with ui.card("failed", "This page could not be drawn"):
            ui.nothing("The other pages still work. Try resetting the filters; if it stays, the details below say what broke.", "Something went wrong")
            with st.expander("Details"):
                st.exception(error)


def missing_warehouse():
    st.title("Pakistan Price Tracker")
    st.info("There is no warehouse yet. Run these in the project folder, then reload:")
    st.code("python -m pipeline.build_dataset\npython -m pipeline.spark_clean\ndbt build --project-dir dbt --profiles-dir dbt", language="powershell")


def run(only: str | None = None):
    """Draw the app. `only` draws one page without navigation, for the tests."""
    ui.inject()
    if not data.ready():
        missing_warehouse()
        return
    if only:
        show(VIEWS[only], filters.controls(lambda: None))
        return
    pages = {}
    menu = {}
    for section, entries in MENU.items():
        menu[section] = []
        for address, title, icon, view in entries:
            page = st.Page(lambda: None, title=title, icon=f":material/{icon}:", url_path=address, default=address == "overview",
                           visibility="hidden" if address == "product" else "visible")
            pages[address] = page
            menu[section].append(page)
    ui.PAGES.clear()
    ui.PAGES.update(pages)
    st.logo(str(data.ASSETS / "logo.png"), size="large", icon_image=str(data.ASSETS / "icon.png"))
    current = st.navigation(menu, position="sidebar", expanded=True)

    with st.container(key="topbar", horizontal=True, vertical_alignment="center"):
        status = st.container()
        dark = charts.tokens() is charts.DARK
        if st.button("Light" if dark else "Dark", icon=":material/light_mode:" if dark else ":material/dark_mode:", key="theme",
                     type="tertiary", help="Switch between light and dark"):
            switch_theme("Light" if dark else "Dark")
    chosen = filters.controls(lambda: st.session_state.update(searched=True))
    with status:
        status_line(chosen)
    if st.session_state.pop("searched", False) and chosen.q.strip() and data.has_shops() and current is not pages["products"]:
        st.switch_page(pages["products"])
    address = next(a for a, page in pages.items() if page is current)
    current.run()
    show(VIEWS[address], chosen)
