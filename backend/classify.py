"""
Infer gender and road/trail for scraped listings that don't say.

Only 4 of 17 scrapers emit these fields, which leaves the Men's/Women's and
Road/Trail filters mostly empty. Product names, URLs and retailer category
strings carry the signal ("Women's", "/womens-", "W" suffix, "Trail", well-known
trail lines), so ingest normalizes or infers them here in one place.
"""
import re
from typing import Optional

_WOMEN = re.compile(r"\bwomen'?s?\b|\bwomens\b|\bwmns?\b|\bladies\b|[/_-]womens?[/_.-]|[/_-]w[/_-]|\(w\)|\bw\s*$", re.I)
_MEN = re.compile(r"\bmen'?s?\b|\bmens\b|[/_-]mens?[/_.-]|[/_-]m[/_-]|\(m\)|\bm\s*$", re.I)
_UNISEX = re.compile(r"\bunisex\b", re.I)
_TRAIL = re.compile(
    r"\btrail\b|speedgoat|peregrine|lone peak|mafate|tecton|cascadia|caldera|catamount|"
    r"hierro|xodus|torrent|mazama|challenger atr|terrex|trabuco|fuji|cloudultra|cloudventure|"
    r"wildhorse|zegama|olympus|timp|superior|stinson|evo speedgoat|agravic|sense ride|speedcross|"
    r"ultra glide|tecton x|\bgtx\b|gore-?tex",
    re.I,
)
_ROAD = re.compile(r"\broad\b|running shoe|\brunning\b", re.I)


_NOT_A_SHOE = re.compile(
    r"\b(?:spray|deodori[sz]er|socks?|insoles?|laces?|shoelaces|gift ?card|cleaner|cleaning kit|bag|backpack|"
    r"hat|cap|visor|beanie|gloves?|shirt|tee|singlet|tank|shorts?|tights|leggings|jacket|vest|hoodie|bra|"
    r"bottle|hydration|belt|headlamp|watch|sunglasses|gaiters?|crampons?|traction|foam roller|massage|"
    r"recovery slides?|sandals?|slides?|flip ?flops?|clogs?|slippers?|zip|sleeve|thermal|tight|"
    r"gift pack|sneaker balls?|arch support|orthotics?|compression)\b",
    re.I,
)


def is_shoe(listing: dict) -> bool:
    """False for accessories, apparel and recovery footwear mixed into shoe feeds."""
    from identity import canonical_brand, is_running_brand
    if _NOT_A_SHOE.search(listing.get("model") or ""):
        return False
    return is_running_brand(canonical_brand(listing.get("brand"), listing.get("model")))


def normalize_gender(*texts: Optional[str]) -> Optional[str]:
    """'Men' / 'Women' / 'Unisex' from any of the given strings, women checked first."""
    joined = " ".join(t for t in texts if t)
    if not joined:
        return None
    if _UNISEX.search(joined):
        return "Unisex"
    if _WOMEN.search(joined):
        return "Women"
    if _MEN.search(joined):
        return "Men"
    return None


def normalize_category(*texts: Optional[str]) -> Optional[str]:
    """'trail' when any text signals trail; 'road' for other running shoes; else None."""
    joined = " ".join(t for t in texts if t)
    if not joined:
        return None
    if _TRAIL.search(joined):
        return "trail"
    if _ROAD.search(joined):
        return "road"
    return None


def classify(shoe: dict) -> dict:
    """Copy of the listing with gender/category normalized or inferred (never overwritten by guesses)."""
    gender = normalize_gender(shoe.get("gender")) or normalize_gender(
        shoe.get("model"), shoe.get("category"), shoe.get("link"))
    category = normalize_category(shoe.get("category")) or normalize_category(shoe.get("model"), shoe.get("link"))
    if category is None and shoe.get("model"):
        category = "road"  # every scraper targets running-shoe listings; trail is the marked exception
    return {**shoe, "gender": gender, "category": category}
