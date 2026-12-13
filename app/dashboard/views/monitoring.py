import pandas as pd
import streamlit as st

from .. import charts, data, ui
from .sources import OFFICIAL


def flow(raw, records, tests, built):
    """The pipeline's stages with the state of each."""
    failed = int((~tests.status.isin(["pass", "success", "warn"])).sum()) if len(tests) else None
    silver = data.ROOT / "data/silver/prices.parquet"
    steps = [("Collect", f"{len(raw):,} raw files", "good" if len(raw) else "bad", f"last {raw.written.max():%d %b, %H:%M}" if len(raw) else "nothing yet"),
             ("Process", f"{records.records.sum():,.0f} records", "good" if len(records) else "bad", f"{records.source.nunique()} sources"),
             ("Clean (Spark)", "Done" if silver.exists() else "Not run", "good" if silver.exists() else "bad",
              f"{pd.Timestamp(silver.stat().st_mtime, unit='s', tz='Asia/Karachi'):%d %b, %H:%M}" if silver.exists() else ""),
             ("Model (dbt)", f"{int((tests.kind == 'model').sum())} tables" if len(tests) else "Not run", "good" if failed == 0 else "bad",
              f"{built:%d %b, %H:%M}" if built is not None else ""),
             ("Test", f"{int((tests.kind == 'test').sum())} checks" if len(tests) else "Not run", "good" if failed == 0 else "bad",
              "all passed" if failed == 0 else f"{failed} failed" if failed else "")]
    words = {"good": "OK", "bad": "Needs attention"}
    st.html('<div class="ppt-flow">' + "".join(
        f'<div class="ppt-step"><div class="name">{ui.text(name)}</div><div class="val">{ui.text(value)}</div>'
        f'<div class="state">{ui.dot(state)} {words[state]}{" · " + ui.text(note) if note else ""}</div></div>'
        for name, value, state, note in steps) + "</div>")


def status(raw, records) -> pd.DataFrame:
    """One row per source: last collection, records and how old the data is."""
    prices = data.prices()
    newest = {**prices.groupby("source").date.max().to_dict(), "worldbank_gem": data.rates().index.max()}
    if len(data.open_market()):
        newest["forex"] = data.open_market().date.max()
    shops = {} if not data.has_shops() else data.products().drop_duplicates("platform").set_index("platform").shop.to_dict()
    last, rows, today = raw.groupby("source").written.max(), [], pd.Timestamp.now().normalize()
    for source, part in records.groupby("source"):
        kept = last.get(source)
        date = newest.get(source, part.date.max())
        usual = OFFICIAL[source][2] if source in OFFICIAL else 7
        days = (today - date).days
        rows.append({"Source": data.SOURCES.get(source, shops.get(source, source)), "Kind": part.kind.iloc[0].title(),
                     "Records": int(part.records.sum()), "Last collected": kept, "Newest price": date, "Days old": days,
                     "State": ui.age(days, usual)[1]})
    return pd.DataFrame(rows).sort_values(["Kind", "Records"], ascending=[True, False])


@st.cache_data(show_spinner=False)
def quality(stamp) -> tuple[pd.DataFrame, int]:
    """Missing fields per shop type, and listings that repeat a name and price in one shop."""
    products = data.products()
    fields = {"brand": "Brand", "category": "Category", "pack_size": "Pack size", "availability": "Stock", "price": "Price"}
    gaps = products[list(fields)].isna().groupby(products.shop_type).mean().mul(100).rename(columns=fields)
    return gaps, int(products.duplicated(["platform", "product_name", "price"]).sum())


def render(f):
    ui.head("Pipeline monitoring", "What was collected, when, and whether the checks passed. Not changed by the filters.")
    raw, records, (tests, built), logs = data.raw_files(), data.records(), data.quality_tests(), data.collection_logs()
    flow(raw, records, tests, built)
    table = status(raw, records)
    checks = tests[tests.kind == "test"] if len(tests) else tests
    passed = int((checks.status == "pass").sum()) if len(checks) else 0
    for column, args in zip(st.columns(4), (
            ("mon_records", "Records processed", f"{records.records.sum():,.0f}", "", f"from {records.source.nunique()} sources", ":material/database:"),
            ("mon_files", "Raw files kept", f"{len(raw):,}", f"{raw.bytes.sum() / 1e6:,.0f} MB", f"last on {raw.written.max():%d %b %Y, %H:%M}" if len(raw) else "", ":material/folder:"),
            ("mon_tests", "Data checks passed", f"{passed} of {len(checks)}", "", f"run {built:%d %b %Y, %H:%M}" if built is not None else "never run", ":material/verified:"),
            ("mon_fail", "Failed jobs in kept logs", f"{int(logs.failures.sum()) if len(logs) else 0}", "", f"{int(logs.retries.sum()) if len(logs) else 0} requests retried", ":material/error:"))):
        with column:
            key, label, value, unit, foot, icon = args
            ui.kpi(key, label, value, unit, ui.delta(None, foot), icon=icon)

    activity, health, checked = st.tabs(["Collection", "Sources", "Data quality"])
    with activity:
        by_day = records.groupby("date").records.sum()
        files = raw.groupby("date").size()
        left, right = st.columns(2)
        with left:
            ui.chart("cal_files", "Collection calendar", charts.calendar(files, "raw files", 240) if len(files) else None,
                     "Darker days kept more raw files. Collection is run by hand, so quiet days are expected.", files.rename("raw_files"))
        with right:
            shown = by_day.rename(lambda d: f"{d:%d %b %Y}")
            ui.chart("volume", "Records by collection day", charts.bars(shown, ",.0f", height=240), "Processed records. The first day includes the official history.", by_day)
        with ui.card("logs", "Job logs", "Only the runs of 8 December kept log files here, so later failures are not listed. "
                     "Most failed jobs were run again: a shop with products on the Sources tab has data.", logs):
            if len(logs):
                st.dataframe(logs.sort_values(["failures", "finished"], ascending=False), hide_index=True, height=300, column_config={
                    "log": "Log", "finished": st.column_config.DatetimeColumn("Finished", format="D MMM YYYY, HH:mm"), "failed jobs": "Failed jobs",
                    "failures": "Failures", "retries": "Retried requests"})
            else:
                ui.nothing("No log files were kept.")
    with health, ui.card("status", "Source status", "“Old” compares the newest price with how often the source normally releases. Shops are judged by a week.", table):
        st.dataframe(table, hide_index=True, height=560, column_config={
            "Records": st.column_config.NumberColumn(format="%,d"), "Newest price": st.column_config.DateColumn(),
            "Last collected": st.column_config.DatetimeColumn(format="D MMM YYYY, HH:mm")})
    with checked:
        if len(checks):
            ui.chart("pass_gauge", "Share of warehouse checks passing", charts.gauge(passed / len(checks) * 100, 100, zones=False),
                     f"{passed} of {len(checks)} checks in the last dbt build.")
        left, right = st.columns([1.2, 1])
        with left, ui.card("checks", "Warehouse checks", "From the last dbt build: keys, links between tables, price ranges and freshness.", checks):
            if len(checks):
                st.dataframe(checks.assign(status=checks.status.str.title())[["name", "status", "seconds"]].sort_values("status"), hide_index=True, height=430,
                             column_config={"name": st.column_config.TextColumn("Check", width="large"), "status": "Result", "seconds": st.column_config.NumberColumn("Seconds", format="%.2f")})
            else:
                ui.nothing("Run dbt build to create results.")
        with right:
            if data.has_shops():
                gaps, repeats = quality(data.shop_stamp())
                ui.chart("gaps", "Missing fields in shop data", charts.heatmap(gaps, ",.0f", signed=False, label="% missing"),
                         "Share of products where the shop did not give the field.", gaps)
                unmatched = data.unmatched()
                a, b = st.columns(2)
                a.metric("Repeated listings", f"{repeats:,}", border=True, help="Same shop, name and price listed more than once, often colours or sizes the name leaves out.")
                if unmatched is not None:
                    b.metric("Names not mapped to an essential", f"{unmatched:,}", border=True, help="Most are products the essentials list does not cover.")
