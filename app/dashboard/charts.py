"""Reusable Plotly charts in the dashboard's own style, for light and dark themes.

The colours were checked for colour-blind readers in both themes. Orange always means a price
rise and green a fall; the order of SERIES is fixed so a colour keeps its meaning.
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

LIGHT = {"series": ["#0b8f68", "#2f5fc4", "#e08a1e", "#8a5bd1", "#c2406b", "#1f9bb8"], "up": "#d55e00",
         "down": "#0b8f68", "mid": "#eef1f4", "ink": "#0f1b2d", "muted": "#5d6b7e", "grid": "#e8ecf1",
         "axis": "#c5cdd7", "surface": "#ffffff", "quiet": "#b9c3cf", "bar": ["#3fae86", "#064e36"], "ramp": ["#e3f4ee", "#7cc7ad", "#0b8f68", "#06513c"]}
DARK = {"series": ["#17a87d", "#5b8def", "#cf8420", "#9a78e0", "#d65c86", "#2a9fbd"], "up": "#e8743b",
        "down": "#17a87d", "mid": "#24324b", "ink": "#e6ecf4", "muted": "#94a3b8", "grid": "#1e2b43",
        "axis": "#3a4a66", "surface": "#111b2e", "quiet": "#4a5a75", "bar": ["#17805f", "#63dcb4"], "ramp": ["#16352f", "#14705a", "#17a87d", "#8be0c4"]}
FONT = "Inter, system-ui, Segoe UI, sans-serif"


def tokens() -> dict:
    return DARK if st.context.theme.type == "dark" else LIGHT


def diverging() -> list:
    t = tokens()
    return [[0, t["down"]], [0.5, t["mid"]], [1, t["up"]]]


def ramp() -> list:
    colors = tokens()["ramp"]
    return [[i / (len(colors) - 1), c] for i, c in enumerate(colors)]


def style(fig: go.Figure, height: int = 320, legend: bool | None = None, unit: str = "") -> go.Figure:
    t = tokens()
    named = sum(1 for trace in fig.data if getattr(trace, "showlegend", False) is not False and trace.name)
    fig.update_layout(
        height=height, font=dict(family=FONT, size=12, color=t["muted"]),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=12, t=10, b=8), bargap=0.28,
        showlegend=named > 1 if legend is None else legend,
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(color=t["ink"])),
        hoverlabel=dict(bgcolor=t["surface"], bordercolor=t["axis"], font=dict(family=FONT, color=t["ink"])))
    axis = dict(automargin=True, gridcolor=t["grid"], linecolor=t["axis"], zerolinecolor=t["axis"],
                title_font=dict(color=t["muted"], size=11), title_standoff=8)
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    if unit:
        fig.update_yaxes(title_text=unit)
    return fig


def tint(color: str, alpha: float) -> str:
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


def fill_under(fig: go.Figure, color: str, strength: float = 0.34):
    """Shade between a lone line and its lowest value (not zero, which would flatten it)."""
    line = fig.data[0]
    values = pd.Series(line.y, dtype=float)
    if values.notna().sum() < 3:
        return
    low = values.min() - (values.max() - values.min()) * 0.08
    fig.add_scatter(x=line.x, y=[low] * len(values), mode="lines", line=dict(width=0), hoverinfo="skip", showlegend=False)
    under = fig.data[-1]
    fig.data = (under, line)
    # Strong just under the line, fading out towards the bottom.
    fig.data[1].update(fill="tonexty", fillgradient=dict(type="vertical", colorscale=[[0, tint(color, 0.02)], [1, tint(color, strength)]]))


def lines(table: pd.DataFrame, unit: str = "Rs", height: int = 320, number: str = ",.1f",
          highlight: str | None = None, base: float | None = None) -> go.Figure:
    """One line per column on a single axis, with a shared crosshair."""
    t, fig = tokens(), go.Figure()
    for i, name in enumerate(table.columns):
        line = table[name].dropna()
        color = t["series"][i % len(t["series"])]
        if highlight and name != highlight:
            color = t["quiet"]
        fig.add_scatter(x=line.index, y=line, name=str(name), mode="lines+markers" if len(line) < 3 else "lines",
                        line=dict(color=color, width=2.6), hovertemplate=f"%{{y:{number}}}")
        if len(line) > 2 and not (highlight and name != highlight):  # a dot marks where each line stands now
            fig.add_scatter(x=line.index[-1:], y=line.iloc[-1:], mode="markers", showlegend=False, hoverinfo="skip",
                            marker=dict(color=color, size=9, line=dict(color=t["surface"], width=2)))
    if len(table.columns) == 1 and base is None and len(fig.data) == 1:
        fill_under(fig, t["series"][0])
    if base is not None:
        fig.add_hline(y=base, line=dict(color=t["axis"], width=1, dash="dot"))
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(showgrid=False, showspikes=True, spikemode="across", spikethickness=1,
                     spikecolor=t["axis"], spikedash="solid")
    return style(fig, height, unit=unit)


def simulated(fig: go.Figure) -> go.Figure:
    """Stamp a chart of made-up values, so a screenshot of it cannot pass for real data."""
    fig.add_annotation(text="SIMULATED", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False, opacity=0.16,
                       font=dict(family=FONT, size=34, color=tokens()["ink"]))
    return fig


def bars(values: pd.Series, number: str = ",.0f", prefix: str = "", suffix: str = "", signed: bool = False,
         height: int | None = None, highlight=None, hover: list | None = None) -> go.Figure:
    """Horizontal bars in the order given, first at the top, each with its value."""
    t = tokens()
    if signed:
        colors = [t["up"] if v > 0 else t["down"] for v in values]
    else:
        colors = [t["series"][0] if highlight is None or name in np.atleast_1d(highlight) else t["quiet"]
                  for name in values.index]
    if not signed and highlight is None and len(values) > 1 and values.max() > values.min():
        import plotly.colors as pc
        share = (values - values.min()) / (values.max() - values.min())
        colors = pc.sample_colorscale([[0, t["bar"][0]], [1, t["bar"][1]]], [float(np.clip(s, 0, 1)) for s in share.fillna(0)])
    text = [f"{prefix}{v:{number}}{suffix}" for v in values]
    # Long product names are cut on the axis; the tooltip has the whole name.
    names = [str(n) for n in values.index]
    fig = go.Figure(go.Bar(
        x=values.to_numpy(), y=list(range(len(values))), orientation="h", marker=dict(color=colors, cornerradius=8),
        text=text, textposition="outside", cliponaxis=False, textfont=dict(color=t["ink"], size=11),
        customdata=np.array([names, hover or [""] * len(names)]).T,
        hovertemplate="<b>%{customdata[0]}</b><br>%{text}<br>%{customdata[1]}<extra></extra>"))
    low, high = min(0, values.min()), max(0, values.max())
    # Room for the value labels is kept in pixels, so they fit on a phone as well.
    room = 7 * max(map(len, text), default=0) + 8
    fig.update_xaxes(showticklabels=False, showgrid=False, zeroline=signed, showline=False,
                     range=[low, high if high > low else low + 1])
    fig.update_yaxes(tickvals=list(range(len(values))), autorange="reversed", showgrid=False, zeroline=False,
                     showline=not signed, ticklabelstandoff=room if low < 0 else 0,
                     ticktext=[n if len(n) <= 38 else n[:36] + "…" for n in names], tickfont=dict(color=tokens()["ink"]))
    fig = style(fig, height or max(150, 27 * len(values) + 30))
    return fig.update_layout(margin_r=room if high > 0 else 12)


def heatmap(table: pd.DataFrame, number: str = "+.0f", suffix: str = "%", limit: float | None = None,
            signed: bool = True, height: int | None = None, text: bool = True, label: str = "") -> go.Figure:
    """Signed values run green to orange around zero; plain ones light to dark green."""
    t = tokens()
    values = table.to_numpy(dtype=float)
    top = limit or (np.nanpercentile(np.abs(values), 95) if np.isfinite(values).any() else 1) or 1
    shown = [["" if not np.isfinite(v) else f"{v + 0.0:{number}}{suffix}" for v in row] for row in values]
    fig = go.Figure(go.Heatmap(
        z=values, x=[str(c) for c in table.columns], y=[str(i) for i in table.index], text=shown,
        texttemplate="%{text}" if text else None, textfont=dict(size=10), xgap=2, ygap=2,
        colorscale=diverging() if signed else ramp(), zmin=-top if signed else None, zmax=top if signed else None,
        hovertemplate="<b>%{y}</b> · %{x}<br>%{text}<extra></extra>", hoverongaps=False,
        colorbar=dict(thickness=8, len=0.7, outlinewidth=0, title=dict(text=label, side="right"))))
    fig.update_xaxes(showgrid=False, side="top", tickfont=dict(color=t["ink"]), type="category")
    fig.update_yaxes(showgrid=False, autorange="reversed", tickfont=dict(color=t["ink"]), type="category")
    return style(fig, height or max(200, 27 * len(table) + 70))


def scatter_fit(fit: dict, x_label: str, y_label: str, dates=None, height: int = 340) -> go.Figure:
    """Points with the straight line that fits them best."""
    t, x, y = tokens(), fit["x"], fit["y"]
    when = [d.strftime("%d %b %Y") for d in x.index] if dates is None else dates
    fig = go.Figure(go.Scatter(
        x=x, y=y, mode="markers", name="One period", customdata=when, showlegend=False,
        marker=dict(size=8, color=t["series"][1], opacity=0.7, line=dict(color=t["surface"], width=1)),
        hovertemplate=f"<b>%{{customdata}}</b><br>{x_label}: %{{x:+.1f}}<br>{y_label}: %{{y:+.1f}}<extra></extra>"))
    ends = np.array([x.min(), x.max()])
    fig.add_scatter(x=ends, y=fit["intercept"] + fit["slope"] * ends, mode="lines", showlegend=False,
                    line=dict(color=t["up"], width=2), hoverinfo="skip")
    fig.update_xaxes(title_text=x_label)
    return style(fig, height, unit=y_label)


def histogram(values: pd.Series, label: str, bins: int = 40, height: int = 300) -> go.Figure:
    t = tokens()
    fig = go.Figure(go.Histogram(x=values, nbinsx=bins, marker=dict(color=t["series"][0], cornerradius=2),
                                 hovertemplate="%{x}<br>%{y} cases<extra></extra>"))
    fig.add_vline(x=values.median(), line=dict(color=t["up"], width=2),
                  annotation=dict(text=f"median {values.median():,.1f}", font=dict(color=t["ink"]), yanchor="bottom"))
    fig.update_layout(bargap=0.06)
    fig.update_xaxes(title_text=label, showgrid=False)
    fig = style(fig, height, unit="Number")
    fig.update_layout(margin_t=26)
    return fig


def spread(table: pd.DataFrame, group: str, value: str, label: str, violin: bool = False,
           height: int | None = None) -> go.Figure:
    """Box or violin per group, widest median first."""
    t, fig = tokens(), go.Figure()
    order = table.groupby(group)[value].median().sort_values(ascending=False).index
    for name in order:
        part = table.loc[table[group] == name, value]
        shared = dict(x=part, name=str(name), orientation="h", marker=dict(color=t["series"][0], size=4),
                      line=dict(color=t["series"][0], width=1.5), showlegend=False)
        if violin:
            fig.add_violin(**shared, box_visible=True, points=False, spanmode="hard", hoveron="violins")
        else:
            fig.add_box(**shared, boxpoints="outliers")
    fig.update_xaxes(title_text=label)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=t["ink"]))
    return style(fig, height or max(220, 38 * len(order) + 60))


def treemap(table: pd.DataFrame, parent: str, child: str, size: str, color: str | None = None,
            height: int = 420, unit: str = "products") -> go.Figure:
    """Two levels; tile size is `size`, and colour is `color` when it is given."""
    t = tokens()
    tops = table.groupby(parent)[size].sum()
    labels = list(tops.index) + list(table[child])
    ids = [f"p/{p}" for p in tops.index] + [f"c/{p}/{c}" for p, c in zip(table[parent], table[child])]
    parents = [""] * len(tops) + [f"p/{p}" for p in table[parent]]
    values = list(tops) + list(table[size])
    marker = dict(line=dict(width=1, color=t["surface"]), cornerradius=4)
    if color:
        means = table.assign(w=table[size] * table[color]).groupby(parent).w.sum() / tops
        marker.update(colors=list(means) + list(table[color]), colorscale=diverging(), cmid=0)
    else:
        low, high = table[size].min(), table[size].max()
        share = (np.log(table[size]) - np.log(low)) / ((np.log(high) - np.log(low)) or 1)  # sizes differ a hundredfold
        import plotly.colors as pc
        shades = pc.sample_colorscale([[0, t["bar"][0]], [1, t["bar"][1]]], [float(s) for s in share])
        marker.update(colors=[t["surface"]] * len(tops) + shades)
    on_tile = "#07101d" if t is DARK else "#ffffff"
    fig = go.Figure(go.Treemap(labels=labels, ids=ids, parents=parents, values=values, branchvalues="total",
                               marker=marker, tiling=dict(pad=2), textfont=dict(family=FONT, color=[t["ink"]] * len(tops) + [on_tile] * len(table)),
                               texttemplate="%{label}<br>%{value:,}",
                               hovertemplate=f"<b>%{{label}}</b><br>%{{value:,}} {unit}<extra></extra>"))
    fig = style(fig, height)
    fig.update_layout(margin=dict(l=0, r=0, t=6, b=0))
    return fig


def waterfall(steps: pd.Series, total: str, unit: str = "pp", height: int = 340) -> go.Figure:
    t = tokens()
    values = list(steps) + [steps.sum()]
    fig = go.Figure(go.Waterfall(
        x=[str(s) for s in steps.index] + [total], y=list(steps) + [0], measure=["relative"] * len(steps) + ["total"],
        text=[f"{v:+.1f}" for v in values], textposition="outside", cliponaxis=False, textfont=dict(color=t["ink"]),
        connector=dict(line=dict(color=t["axis"], width=1)), increasing=dict(marker=dict(color=t["up"])),
        decreasing=dict(marker=dict(color=t["down"])), totals=dict(marker=dict(color=t["series"][1])),
        hovertemplate="<b>%{x}</b><br>%{text} " + unit + "<extra></extra>"))
    fig.update_xaxes(showgrid=False, tickfont=dict(color=t["ink"]))
    fig = style(fig, height, unit=unit, legend=False)
    fig.update_layout(margin_t=24)
    return fig


def calendar(days: pd.Series, label: str, height: int = 190) -> go.Figure:
    """A day grid (weeks across, weekdays down) for counts by date."""
    start = days.index.min() - pd.Timedelta(days=days.index.min().weekday() + 14)
    end = days.index.max() + pd.Timedelta(days=6 - days.index.max().weekday())
    every = days.reindex(pd.date_range(start, end))
    grid = pd.DataFrame({"v": every, "week": every.index - pd.to_timedelta(every.index.weekday, unit="D"),
                         "day": every.index.weekday})
    table = grid.pivot(index="day", columns="week", values="v")
    dates = grid.assign(d=grid.index.strftime("%a %d %b %Y")).pivot(index="day", columns="week", values="d")
    t = tokens()
    blank = go.Heatmap(z=np.zeros(table.shape), x=list(table.columns), y=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                       colorscale=[[0, t["mid"]], [1, t["mid"]]], showscale=False, xgap=3, ygap=3, text=dates,
                       hovertemplate="%{text}<br>nothing collected<extra></extra>")
    fig = go.Figure([blank, go.Heatmap(
        z=np.log10(table.to_numpy(dtype=float)), x=list(table.columns), y=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        customdata=table, text=dates, colorscale=ramp(), showscale=False, xgap=3, ygap=3, hoverongaps=False,
        hovertemplate="<b>%{text}</b><br>%{customdata:,} " + label + "<extra></extra>")])
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, tickformat="%d %b", tickvals=list(table.columns))
    return style(fig, height, legend=False)


def pakistan_map(shapes: dict, cities: pd.Series, regions: pd.Series, number: str, prefix: str = "",
                 suffix: str = "", height: int = 560, chosen=None) -> go.Figure:
    """Provinces coloured by their average and a marker per city. Drawn locally, with no map tiles."""
    t = tokens()
    scale = ramp()
    low, high = cities.min(), cities.max()
    fig = go.Figure()

    def shade(value):
        import plotly.colors as pc
        share = 0.5 if high == low else (value - low) / (high - low)
        return pc.sample_colorscale(scale, [float(np.clip(share, 0, 1))])[0]

    for name, polygons in shapes["regions"].items():
        known = name in regions.index and pd.notna(regions[name])
        note = f"{prefix}{regions[name]:{number}}{suffix} (average of tracked cities)" if known else "no price data"
        for ring in polygons:
            x, y = zip(*ring)
            fig.add_scatter(x=x, y=y, mode="lines", fill="toself", hoveron="fills", showlegend=False,
                            fillcolor=shade(regions[name]) if known else t["mid"], opacity=0.75,
                            line=dict(color=t["surface"], width=1.5), text=f"<b>{name}</b><br>{note}", hoverinfo="text")
    spots = [c for c in cities.index if c in shapes["cities"]]
    xs, ys = zip(*(shapes["cities"][c] for c in spots))
    fig.add_scatter(
        x=xs, y=ys, mode="markers+text", text=spots, showlegend=False,
        textposition=["bottom center" if c in ("Rawalpindi", "Sukkur", "Lahore") else "top center" for c in spots],
        textfont=dict(color=t["ink"], size=11),
        marker=dict(size=[20 if c == chosen else 14 for c in spots], color=[cities[c] for c in spots], colorscale=scale,
                    cmin=low, cmax=high, line=dict(color=t["ink"], width=1.5),
                    colorbar=dict(orientation="h", y=-0.04, thickness=8, len=0.6, outlinewidth=0, nticks=5, tickprefix=prefix, ticksuffix=suffix)),
        customdata=[f"{prefix}{cities[c]:{number}}{suffix}" for c in spots],
        hovertemplate="<b>%{text}</b><br>%{customdata}<extra></extra>")
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, scaleanchor="x", scaleratio=1.15)  # degrees are narrower at 30°N
    return style(fig, height, legend=False)


def sparkline(values: pd.Series, color: str | None = None) -> go.Figure:
    t = tokens()
    color = color or t["series"][0]
    values = values.dropna()
    fig = go.Figure(go.Scatter(x=values.index, y=values, mode="lines", line=dict(color=color, width=2.2, shape="spline", smoothing=0.5),
                               hovertemplate="%{x|%d %b %Y}: %{y:,.1f}<extra></extra>"))
    if len(values):
        fill_under(fig, color, 0.45)
        fig.add_scatter(x=values.index[-1:], y=values[-1:], mode="markers", hoverinfo="skip",
                        marker=dict(color=color, size=7))
    fig.update_layout(height=52, margin=dict(l=0, r=4, t=4, b=4), showlegend=False, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)",
                      hoverlabel=dict(bgcolor=t["surface"], font=dict(family=FONT, color=t["ink"], size=11)))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def board(values: pd.Series, height: int = 300) -> go.Figure:
    """The headline line on the overview's dark panel: fixed light-on-dark colours in both themes."""
    values = values.dropna()
    fig = go.Figure(go.Scatter(x=values.index, y=values, mode="lines", line=dict(color="#5eead4", width=3.2),
                               hovertemplate="%{x|%d %b %Y}<br><b>Rs %{y:,.0f}</b><extra></extra>"))
    fill_under(fig, "#2dd4bf", 0.5)
    fig.add_scatter(x=values.index[-1:], y=values[-1:], mode="markers", hoverinfo="skip",
                    marker=dict(color="#ffbf00", size=13, line=dict(color="rgba(255,191,0,.35)", width=9)))
    fig.update_layout(height=height, margin=dict(l=4, r=16, t=16, b=4), showlegend=False, hovermode="x",
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(family=FONT, size=11, color="#9cc3b2"),
                      hoverlabel=dict(bgcolor="#06271a", bordercolor="#2dd4bf", font=dict(family=FONT, color="#ffffff")))
    fig.update_xaxes(showgrid=False, zeroline=False, showline=False, automargin=True)
    fig.update_yaxes(gridcolor="rgba(255,255,255,.09)", zeroline=False, showline=False, tickprefix="Rs ", tickformat=",.0f", nticks=5,
                     automargin=True)
    return fig


def donut(values: pd.Series, center: str = "", number: str = ",.0f", prefix: str = "", height: int = 300) -> go.Figure:
    """Shares of a whole. Past five slices the rest are added together as "Other"."""
    t = tokens()
    values = values[values > 0].sort_values(ascending=False)
    if len(values) > 6:
        values = pd.concat([values.head(5), pd.Series({"Other": values.iloc[5:].sum()})])
    colors = [t["quiet"] if str(n) == "Other" else t["series"][i] for i, n in enumerate(values.index)]
    shown = [f"{prefix}{v:{number}}" for v in values]
    fig = go.Figure(go.Pie(
        labels=[str(n) for n in values.index], values=values.to_numpy(), hole=0.68, sort=False, direction="clockwise",
        pull=[0.05] + [0] * (len(values) - 1),
        marker=dict(colors=colors, line=dict(color=t["surface"], width=3)), textinfo="percent", textposition="inside",
        insidetextorientation="horizontal", textfont=dict(color="#ffffff", size=11), customdata=shown,
        hovertemplate="<b>%{label}</b><br>%{customdata} · %{percent}<extra></extra>"))
    if center:
        fig.add_annotation(text=f"<b>{center}</b><br><span style='font-size:11px;color:{t['muted']}'>total</span>",
                           x=0.5, y=0.5, showarrow=False, font=dict(size=20, color=t["ink"], family=FONT))
    fig = style(fig, height, legend=True)
    return fig.update_layout(legend=dict(orientation="h", y=-0.04, yanchor="top", x=0.5, xanchor="center"),
                             margin=dict(l=4, r=4, t=8, b=8))


def gauge(value: float, top: float, suffix: str = "%", reference: float | None = None, height: int = 260,
          zones: bool = True) -> go.Figure:
    """One figure on a half circle; the small change below compares it with `reference`."""
    t = tokens()
    fig = go.Figure(go.Indicator(
        mode="gauge+number" + ("+delta" if reference is not None else ""), value=value,
        number=dict(suffix=suffix, font=dict(size=34, color=t["ink"], family=FONT), valueformat=".1f"),
        delta=None if reference is None else dict(reference=reference, valueformat="+.1f",
                                                  increasing=dict(color=t["up"]), decreasing=dict(color=t["down"])),
        gauge=dict(axis=dict(range=[0, top], tickfont=dict(color=t["muted"], size=10), tickwidth=0), borderwidth=0,
                   bgcolor=t["mid"], bar=dict(color=t["ink"] if zones else t["series"][0], thickness=0.28 if zones else 1),
                   steps=[dict(range=[top * a, top * b], color=tint(c, 0.75)) for a, b, c in
                          ((0, 1 / 3, t["series"][0]), (1 / 3, 2 / 3, "#ffbf00"), (2 / 3, 1, t["up"])) if zones])))
    return style(fig, height, legend=False).update_layout(margin=dict(l=24, r=24, t=20, b=8))


def ranges(table: pd.DataFrame, height: int | None = None) -> go.Figure:
    """One row per item: a line from its cheapest to its dearest city, both against the average (%).

    `table` needs the columns low, high, low_city and high_city, indexed by item.
    """
    t, names = tokens(), [str(n) for n in table.index]
    fig = go.Figure()
    xs, ys = [], []
    for name, row in zip(names, table.itertuples()):
        xs += [row.low, row.high, None]
        ys += [name, name, None]
    fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=t["quiet"], width=3), hoverinfo="skip", showlegend=False)
    for column, city, label, color in (("low", "low_city", "Cheapest city", t["down"]), ("high", "high_city", "Dearest city", t["up"])):
        fig.add_scatter(x=table[column], y=names, mode="markers", name=label, customdata=table[city],
                        marker=dict(color=color, size=11, line=dict(color=t["surface"], width=2)),
                        hovertemplate="<b>%{y}</b><br>%{customdata}: %{x:+.0f}%<extra>" + label + "</extra>")
    fig.add_vline(x=0, line=dict(color=t["axis"], width=1, dash="dot"))
    fig.update_xaxes(title_text="Against the average of all cities, %", showgrid=True)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=t["ink"]), type="category")
    return style(fig, height or max(260, 24 * len(table) + 90), legend=True)


def radar(table: pd.DataFrame, height: int = 420) -> go.Figure:
    """A shape per column (up to three) over the rows; 100 is the average."""
    t, fig = tokens(), go.Figure()
    around = [str(i) for i in table.index]
    for i, name in enumerate(table.columns[:3]):
        values = list(table[name]) + [table[name].iloc[0]]
        fig.add_scatterpolar(r=values, theta=around + around[:1], name=str(name), fill="toself",
                             line=dict(color=t["series"][i], width=2), fillcolor=tint(t["series"][i], 0.1),
                             hovertemplate="%{theta}: %{r:.0f}<extra>" + str(name) + "</extra>")
    low, high = float(np.nanmin(table.iloc[:, :3])), float(np.nanmax(table.iloc[:, :3]))
    fig.update_layout(polar=dict(bgcolor="rgba(0,0,0,0)",
                                 radialaxis=dict(range=[low - 8, high + 4], gridcolor=t["grid"], linecolor=t["grid"],
                                                 tickfont=dict(size=10, color=t["muted"]), angle=90, tickangle=90),
                                 angularaxis=dict(gridcolor=t["grid"], linecolor=t["axis"], tickfont=dict(color=t["ink"]))))
    fig = style(fig, height, legend=True)
    return fig.update_layout(margin=dict(l=60, r=60, t=44, b=30))
