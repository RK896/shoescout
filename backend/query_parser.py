"""
Turn a free-text search into structured filters plus a semantic remainder.

"wide trail shoes under $100 for women" ->
    filters {width: wide, category: trail, max_price: 100, gender: womens}
    text    "shoes"

Pure regex, no LLM call: instant and free. Constraints like price are applied
as hard filters; whatever is left is ranked by embedding similarity.
"""
import re
from dataclasses import dataclass, field

_MAX_PRICE = re.compile(r"\b(?:under|below|less than|max|cheaper than|<)\s*\$?\s*(\d{2,4})\b", re.I)
_MIN_PRICE = re.compile(r"\b(?:over|above|more than|min|at least|>)\s*\$?\s*(\d{2,4})\b", re.I)
_RANGE = re.compile(r"\$?\s*(\d{2,4})\s*(?:-|to)\s*\$?\s*(\d{2,4})\b", re.I)
_SIZE = re.compile(r"\bsize\s*(\d{1,2}(?:\.5)?)\b", re.I)
_DISCOUNT = re.compile(r"\b(?:on sale|discount(?:ed)?|deals?|sale)\b", re.I)

_KEYWORDS = {
    "width": {"wide": r"\b(?:wide|2e|4e|extra wide)\b", "narrow": r"\bnarrow\b"},
    "category": {"trail": r"\btrail\b", "road": r"\broad\b"},
    "gender": {"womens": r"\b(?:women'?s?|womens|ladies|female)\b", "mens": r"\b(?:men'?s?|mens|male)\b"},
}

DEAL_MIN_DISCOUNT = 10.0


@dataclass(frozen=True)
class ParsedQuery:
    text: str
    filters: dict = field(default_factory=dict)


def _strip(pattern, text: str) -> str:
    return re.sub(pattern, " ", text, flags=re.I)


def parse_query(raw: str, known_brands=()) -> ParsedQuery:
    text = f" {raw or ''} "
    filters: dict = {}

    range_match = _RANGE.search(text)
    if range_match:
        low, high = sorted(float(v) for v in range_match.groups())
        filters.update(min_price=low, max_price=high)
        text = text.replace(range_match.group(0), " ")
    for key, pattern in (("max_price", _MAX_PRICE), ("min_price", _MIN_PRICE)):
        match = pattern.search(text)
        if match and key not in filters:
            filters[key] = float(match.group(1))
            text = text.replace(match.group(0), " ")

    size_match = _SIZE.search(text)
    if size_match:
        filters["size"] = size_match.group(1)
        text = text.replace(size_match.group(0), " ")

    if _DISCOUNT.search(text):
        filters["min_discount"] = DEAL_MIN_DISCOUNT
        text = _strip(_DISCOUNT.pattern, text)

    for key, options in _KEYWORDS.items():
        for value, pattern in options.items():
            if re.search(pattern, text, re.I):
                filters[key] = value
                text = _strip(pattern, text)
                break

    for brand in sorted(known_brands, key=len, reverse=True):
        pattern = rf"\b{re.escape(brand)}\b"
        if brand and re.search(pattern, text, re.I):
            filters["brand"] = brand
            break

    remainder = re.sub(r"\b(?:running\s+)?shoes?\b|\bfor\b|\bwith\b|\ba\b|\bthe\b", " ", text, flags=re.I)
    remainder = re.sub(r"\s+", " ", remainder).strip(" ,.$")
    # Empty when the whole query became filters ("trail shoes under $150"): filter-only search.
    return ParsedQuery(text=remainder, filters=filters)
