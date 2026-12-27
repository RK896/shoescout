"""
Pure catalog logic: size/width normalization, deal math, and response shaping.

Nothing here touches the database. The heavy derivations (best price, deal
quality, sparkline, buy signal) run once per scrape in ``derive_fields`` and are
stored on each shoe, so API reads never need price_history.
"""
import re
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Optional

from ingest import parse_price

# Deal-quality tuning
TYPICAL_PRICE_WINDOW_DAYS = 90
LOW_WINDOW_DAYS = 90
SPARKLINE_DAYS = 30
DROP_LOOKBACK_DAYS = 180
DROP_THRESHOLD_PCT = 5.0
MIN_HISTORY_DAYS_FOR_LOW_BADGE = 14
GOOD_DEAL_PCT = 15.0
DISPLAY_DISCOUNT_PCT = 5.0
STALE_RETAILER_DAYS = 7

# Fields the browser never needs.
HEAVY_FIELDS = ("price_history", "embeddings", "size_variants", "variants", "colorways", "aliases", "merged_from")
LIST_PROJECTION = {"_id": 0, **{field: 0 for field in HEAVY_FIELDS}}


# ---------------------------------------------------------------------------
# Size / width normalization
# ---------------------------------------------------------------------------

def normalize_text(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip().lower()


def normalize_size(value) -> str:
    """'10 1/2', '10½' and '10.5' all become '10.5'."""
    text = normalize_text(value)
    if not text:
        return ""
    text = text.replace("½", ".5").replace("¼", ".25").replace("¾", ".75")
    text = re.sub(r"(\d+)\s*1/2\b", r"\1.5", text)
    text = re.sub(r"(\d+)\s*1/4\b", r"\1.25", text)
    text = re.sub(r"(\d+)\s*3/4\b", r"\1.75", text)
    return text.replace(" ", "")


def normalize_width(value) -> str:
    """Bucket width labels into standard / wide / narrow (or the raw label)."""
    text = normalize_text(value).replace(" ", "").replace("-", "")
    if not text or text in {"d", "m", "regular", "medium", "std", "standard"}:
        return "standard"
    if text in {"wide", "w", "2e", "ee", "4e"} or "wide" in text or re.fullmatch(r"\d+e+", text):
        return "wide"
    if text in {"narrow", "b", "c", "aa"} or "narrow" in text:
        return "narrow"
    return text


_WIDTH_LABELS = {"standard": "Standard", "wide": "Wide", "narrow": "Narrow"}


def _coerce_dict(variant) -> Optional[dict]:
    if isinstance(variant, dict):
        return dict(variant)
    if hasattr(variant, "__dict__"):
        return dict(vars(variant))
    return None


def iter_variants(shoe: dict) -> list:
    """All variant records from top-level and retailer-level storage, de-duplicated."""
    sources = [(v, "") for v in (shoe.get("size_variants") or [])]
    sources += [(v, "") for v in (shoe.get("variants") or [])]
    for retailer in shoe.get("retailers") or []:
        sources += [(v, retailer.get("retailer", "")) for v in (retailer.get("variants") or [])]

    variants, seen = [], set()
    for raw, retailer_name in sources:
        variant = _coerce_dict(raw)
        if not variant:
            continue
        if retailer_name and not variant.get("retailer"):
            variant = {**variant, "retailer": retailer_name}
        signature = (
            normalize_size(variant.get("size")),
            normalize_width(variant.get("width")),
            normalize_text(variant.get("link")),
            normalize_text(variant.get("variant_id")),
            normalize_text(variant.get("retailer")),
        )
        if signature not in seen:
            seen.add(signature)
            variants.append(variant)
    return variants


def matches_variant_filters(shoe: dict, size: Optional[str] = None, width: Optional[str] = None) -> bool:
    """True when any stored variant satisfies the requested size/width."""
    if not size and not width:
        return True
    variants = iter_variants(shoe)
    if variants:
        return any(
            (not size or normalize_size(size) == normalize_size(v.get("size")))
            and (not width or normalize_width(width) == normalize_width(v.get("width")))
            for v in variants
        )
    sizes = {normalize_size(s) for s in shoe.get("available_sizes") or []}
    widths = {normalize_width(w) for w in shoe.get("available_widths") or []}
    return (not size or normalize_size(size) in sizes) and (not width or normalize_width(width) in widths)


def variant_metadata(shoe: dict) -> tuple:
    """(display sizes, display widths) for a shoe."""
    sizes, widths, seen_sizes, seen_widths = [], [], set(), set()
    for variant in iter_variants(shoe):
        size = variant.get("size")
        size_key = normalize_size(size)
        if size and size_key and size_key not in seen_sizes:
            seen_sizes.add(size_key)
            sizes.append(str(size).strip())
        width = variant.get("width")
        width_key = normalize_width(width)
        if width_key not in seen_widths:
            seen_widths.add(width_key)
            widths.append(_WIDTH_LABELS.get(width_key, str(width or "Standard").strip()))

    if not sizes:
        sizes = [str(s).strip() for s in shoe.get("available_sizes") or [] if str(s).strip()]
    if not widths:
        widths = [str(w).strip() for w in shoe.get("available_widths") or [] if str(w).strip()]
    return sizes, widths


# ---------------------------------------------------------------------------
# Price history analytics
# ---------------------------------------------------------------------------

def _as_utc(value) -> Optional[datetime]:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _history_value(entry: dict) -> Optional[float]:
    value = entry.get("price_value")
    if value is None:
        value = parse_price(entry.get("price"))
    if value is None or value == float("inf") or value <= 0:
        return None
    return float(value)


def daily_best_prices(price_history: list) -> list:
    """[(date, lowest price that day across retailers)] sorted oldest first."""
    by_day: dict = {}
    for entry in price_history or []:
        timestamp, value = _as_utc(entry.get("timestamp")), _history_value(entry)
        if timestamp is None or value is None:
            continue
        day = timestamp.date()
        by_day[day] = min(value, by_day.get(day, value))
    return sorted(by_day.items())


def per_retailer_averages(price_history: list) -> dict:
    totals: dict = {}
    for entry in price_history or []:
        value = _history_value(entry)
        if value is not None and entry.get("retailer"):
            total, count = totals.get(entry["retailer"], (0.0, 0))
            totals[entry["retailer"]] = (total + value, count + 1)
    return {name: total / count for name, (total, count) in totals.items()}


def current_best(retailers: list) -> tuple:
    """(best price, retailer name, link) among current retailer listings."""
    best = (None, None, None)
    for retailer in retailers or []:
        value = parse_price(retailer.get("price"))
        if value == float("inf") or value <= 0:
            continue
        if best[0] is None or value < best[0]:
            best = (value, retailer.get("retailer"), retailer.get("link"))
    return best


def calculate_discount(shoe: dict, minimum_discount: float = 0.0) -> Optional[dict]:
    """Best % below a retailer's own historical average (legacy /deals contract)."""
    averages = per_retailer_averages(shoe.get("price_history"))
    best = None
    for retailer in shoe.get("retailers") or []:
        name, current = retailer.get("retailer"), parse_price(retailer.get("price"))
        average = averages.get(name)
        if not average or current == float("inf"):
            continue
        discount = (average - current) / average * 100
        if discount > 0 and (best is None or discount > best["discount_percent"]):
            best = {
                "retailer": name,
                "current_price": current,
                "average_price": round(average, 2),
                "discount_percent": round(discount, 1),
            }
    if best and best["discount_percent"] >= minimum_discount:
        return best
    return None


def _count_drops(daily: list, since) -> tuple:
    """(number of >=DROP_THRESHOLD_PCT day-over-day drops since `since`, date of the last one)."""
    drops, last_drop = 0, None
    for (_, previous), (day, value) in zip(daily, daily[1:]):
        if day >= since and previous > 0 and (previous - value) / previous * 100 >= DROP_THRESHOLD_PCT:
            drops, last_drop = drops + 1, day
    return drops, last_drop


def buy_signal(best_price, typical_price, is_all_time_low, drops_180d, days_since_drop) -> Optional[dict]:
    """Rules-based "buy now or wait?" verdict, always with its reason."""
    if best_price is None or typical_price is None:
        return None
    discount = (typical_price - best_price) / typical_price * 100
    if is_all_time_low:
        return {"verdict": "buy", "reason": "Lowest price we've ever tracked."}
    if discount >= GOOD_DEAL_PCT:
        return {"verdict": "buy", "reason": f"{round(discount)}% below its typical ${typical_price:.0f}."}
    if discount < 0 and drops_180d >= 2:
        reason = f"Above its typical ${typical_price:.0f}; it dropped {drops_180d} times in 6 months"
        if days_since_drop is not None:
            reason += f", last {days_since_drop} days ago"
        return {"verdict": "wait", "reason": reason + "."}
    return {"verdict": "fair", "reason": f"Close to its typical ${typical_price:.0f}."}


_GENDER_PREFIX = {"Men": "m", "Women": "w", "Unisex": "u"}


def gendered_size_keys(shoe: dict) -> list:
    """'m:10', 'w:8.5', 'u:9', '?:11' (gender unknown) for in-stock variants."""
    keys = set()
    for variant in iter_variants(shoe):
        if variant.get("available") is False:
            continue
        size = normalize_size(variant.get("size"))
        if size:
            keys.add(f"{_GENDER_PREFIX.get(variant.get('gender'), '?')}:{size}")
    return sorted(keys)


def _color_keys(colorways) -> list:
    from colorways import color_keys
    return color_keys(colorways)


def derive_fields(shoe: dict, now: Optional[datetime] = None) -> dict:
    """Everything the catalog shows about price, computed from stored history."""
    now = now or datetime.now(timezone.utc)
    today = now.date()
    best_price, best_retailer, best_link = current_best(shoe.get("retailers"))
    daily = daily_best_prices(shoe.get("price_history"))

    recent = [value for day, value in daily if day >= today - timedelta(days=TYPICAL_PRICE_WINDOW_DAYS)]
    typical = round(median(recent), 2) if recent else None
    all_time_low = min((value for _, value in daily), default=None)
    low_90d = min((value for day, value in daily if day >= today - timedelta(days=LOW_WINDOW_DAYS)), default=None)
    history_days = (daily[-1][0] - daily[0][0]).days if daily else 0
    had_higher_price = any(value > (best_price or 0) for _, value in daily)
    is_all_time_low = bool(
        best_price is not None and all_time_low is not None
        and best_price <= all_time_low and history_days >= MIN_HISTORY_DAYS_FOR_LOW_BADGE and had_higher_price
    )
    drops, last_drop = _count_drops(daily, today - timedelta(days=DROP_LOOKBACK_DAYS))
    days_since_drop = (today - last_drop).days if last_drop else None

    discount_pct = None
    if best_price is not None and typical:
        discount_pct = round(max(0.0, (typical - best_price) / typical * 100), 1)

    sizes, widths = variant_metadata(shoe)
    return {
        "best_price": best_price,
        "best_retailer": best_retailer,
        "best_link": best_link,
        "typical_price": typical,
        "discount_pct": discount_pct,
        "all_time_low": all_time_low,
        "low_90d": low_90d,
        "is_all_time_low": is_all_time_low,
        "price_drops_180d": drops,
        "days_since_drop": days_since_drop,
        "buy_signal": buy_signal(best_price, typical, is_all_time_low, drops, days_since_drop),
        "sparkline": [round(value, 2) for day, value in daily if day >= today - timedelta(days=SPARKLINE_DAYS)],
        "retailer_count": len(shoe.get("retailers") or []),
        "available_sizes": sizes,
        "available_widths": widths,
        "size_keys": sorted({normalize_size(s) for s in sizes if normalize_size(s)} | set(gendered_size_keys(shoe))),
        "color_keys": _color_keys(shoe.get("colorways")),
        "colorway_count": len(shoe.get("colorways") or []),
        "width_keys": sorted({normalize_width(w) for w in widths}),
        "derived_at": now,
    }


# ---------------------------------------------------------------------------
# Response shaping
# ---------------------------------------------------------------------------

_INTERNAL_FIELDS = ("size_keys", "width_keys", "derived_at", "_id")


def prepare_shoe_response(shoe: dict) -> dict:
    """Shape one shoe for the browser: derived fields present, heavy/internal fields gone."""
    shaped = dict(shoe)
    if "derived_at" not in shaped:
        shaped = {**shaped, **derive_fields(shaped)}
    if not shaped.get("discount_pct") or shaped["discount_pct"] < DISPLAY_DISCOUNT_PCT:
        shaped.pop("discount_pct", None)
    else:
        shaped["average_price"] = shaped.get("typical_price")
    shaped["retailers"] = [
        {key: value for key, value in retailer.items() if key != "variants"}
        for retailer in shaped.get("retailers") or []
    ]
    for field in HEAVY_FIELDS + _INTERNAL_FIELDS:
        shaped.pop(field, None)
    return shaped


def prepare_shoe_list(shoes) -> list:
    return [prepare_shoe_response(shoe) for shoe in shoes]
