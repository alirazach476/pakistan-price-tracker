"""One module per source. Each exposes run(session, save_raw, today) -> list[Row]."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Row:
    source: str
    observed_date: str  # ISO date the price applies to
    city: str  # empty when the price is not city-specific
    product_name: str  # exactly as the source writes it
    price: float  # PKR
    unit: str  # as the source writes it; empty if only in the name
    price_type: str  # avg / min / max, shelf, buy / sell
    url: str
