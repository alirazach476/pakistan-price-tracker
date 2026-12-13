"""Read the pack size out of a product name. Returns None rather than guessing."""
import re

SIZE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(kgs?|grams?|gms?|g|ml|ltrs?|litres?|liters?|lt|l)(?![a-wyz])", re.I)
PER_UNIT = re.compile(r"\bper\s+(kg|litre|liter|ltr)\b", re.I)
MULTIPLIERS = [
    re.compile(r"pack\s+of\s+(\d{1,3})", re.I),
    re.compile(r"(?<![a-fh-km-wyz])[x×]\s*(\d{1,3})(?![\d.]|\s*(?:kg|gm|g|ml|ltr|l)(?![a-z]))", re.I),
    re.compile(r"\b(\d{1,3})\s*[x×]\s*(?=\d)", re.I),
]
PIECES = re.compile(r"(\d{1,4})\s*(?:pcs|pc|pieces|tea\s?bags?|sachets)(?![a-z])", re.I)
EGG_COUNT = re.compile(r"\b(6|10|12|15|24|30|90)\b")


def parse_pack(name: str):
    """Return (pack_size, unit) with unit in {"kg", "l", "piece"}, or None."""
    if re.search(r"\b(?:carton|case)\b", name, re.I) and not any(
            pattern.search(name) for pattern in MULTIPLIERS):
        return None
    size = SIZE.search(name)
    if size:
        value, unit = float(size.group(1)), size.group(2).lower()
        if unit.startswith("k"):
            base, quantity = "kg", value
        elif unit.startswith("g"):
            base, quantity = "kg", value / 1000
        elif unit == "ml":
            base, quantity = "l", value / 1000
        else:
            base, quantity = "l", value
        for pattern in MULTIPLIERS:
            match = pattern.search(name)
            if match:
                quantity *= int(match.group(1))
                break
        return (round(quantity, 4), base) if quantity > 0 else None
    per = PER_UNIT.search(name)
    if per:
        return 1.0, "kg" if per.group(1).lower() == "kg" else "l"
    pieces = PIECES.search(name)
    if not pieces and re.search(r"\beggs?\b", name, re.I):
        pieces = EGG_COUNT.search(name)
    return (float(pieces.group(1)), "piece") if pieces else None
