"""Made-up values for what was never collected: shop price history and product pictures.

Nothing here is a real price or a real product photo. It is for showing how the dashboard
would look with daily collection, and is always labelled "simulated" where it appears.
It is never written into data/, the warehouse, the totals or the assistant.
"""
import base64
import html
import zlib

import numpy as np
import pandas as pd

DAYS = 180
# (word looked for in the category, symbol, colour)
PICTURES = [("frozen", "❄️", "#2f5fc4"), ("dairy", "🥛", "#1f9bb8"), ("bever", "🥤", "#c2406b"), ("cooking", "🫙", "#e08a1e"),
            ("fresh", "🥬", "#0b8f68"), ("snack", "🍪", "#e08a1e"), ("bakery", "🍞", "#b7791f"), ("baby", "🍼", "#8a5bd1"),
            ("house", "🧽", "#1f9bb8"), ("home", "🏠", "#5a6b82"), ("health", "🧴", "#8a5bd1"), ("medic", "💊", "#c2406b"),
            ("makeup", "💄", "#c2406b"), ("lip", "💄", "#c2406b"), ("skin", "🧴", "#c2406b"), ("perfume", "🌸", "#8a5bd1"),
            ("mobile", "📱", "#2f5fc4"), ("electr", "🔌", "#2f5fc4"), ("robot", "🤖", "#5a6b82"), ("tool", "🔧", "#5a6b82"),
            ("paint", "🎨", "#c2406b"), ("sanitary", "🚿", "#1f9bb8"), ("fragrance", "🌸", "#8a5bd1"), ("cosmetic", "💄", "#c2406b"), ("pharmacy", "💊", "#c2406b"),
            ("grocery", "🛒", "#0b8f68")]


def seed(key: str) -> int:
    return zlib.crc32(key.encode("utf-8"))


def history(price: float, key: str, end, days: int = DAYS, follow: pd.Series | None = None) -> pd.Series:
    """Daily prices ending at the real `price` on `end`; the same key always gives the same line.

    Shop prices move in occasional steps, with a few short offers. `follow` (an official price
    series) gives the product the same broad rises and falls.
    """
    rng = np.random.default_rng(seed(key))
    dates = pd.date_range(end=pd.Timestamp(end).normalize(), periods=days)
    steps = np.where(rng.random(days) < 1 / 21, rng.normal(0.006, 0.035, days), 0.0)
    line = pd.Series(np.exp(steps.cumsum()), dates)
    if follow is not None and len(follow.dropna()) > 1:
        official = follow.dropna().sort_index()
        official = official.reindex(official.index.union(dates)).ffill().bfill().reindex(dates)
        line *= official
    for start in rng.integers(0, max(days - 14, 1), rng.integers(1, 4)):
        line.iloc[start:start + rng.integers(4, 10)] *= 1 - rng.uniform(0.05, 0.15)
    return (line / line.iloc[-1] * price).round(2)


def picture(name: str, category: str | None, label: str = "") -> str:
    """A drawn stand-in for a product photo, as a data address an image column can show."""
    text = f"{category or ''}".lower()
    symbol, colour = next(((s, c) for word, s, c in PICTURES if word in text), ("📦", "#5a6b82"))
    words = str(label or name)[:16]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="0 0 160 160">'
           f'<rect width="160" height="160" rx="18" fill="{colour}" fill-opacity=".16"/>'
           f'<text x="80" y="92" font-size="68" text-anchor="middle">{symbol}</text>'
           f'<text x="80" y="134" font-family="sans-serif" font-size="15" font-weight="600" fill="{colour}" '
           f'text-anchor="middle">{html.escape(words)}</text>'
           f'<text x="80" y="152" font-family="sans-serif" font-size="11" fill="{colour}" text-anchor="middle">illustration</text></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
