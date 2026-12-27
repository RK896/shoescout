"""
Shoe identity: one catalog entry per shoe, whatever the retailer calls it.

Retailers list the same shoe as "ASICS GEL-Cumulus 28 Black/Aegean Blue",
"Men's ASICS Gel-Cumulus 28 Running Shoe" and "GEL-Cumulus® 28 (Wide)". This
module turns any listing into (canonical brand, display name, merge key):

- brand: alias table ("On Running" -> "On", "adidas Terrex" -> "adidas"); junk
  brand values from bad parsing ("New", "The", "Men's") are recovered from the
  product name.
- name: drop brand, gender words, ®/™, "Running Shoe" suffixes, width labels
  and the colorway. The colorway is everything after the last version number
  ("Revel 8 Primer Blackened Pearl" -> "Revel 8") except real modifiers that
  make a different shoe (GTX, Trail, Shield, Max...). Names without a version
  lose a trailing "A/B" color code and trailing color words.
- key: lowercase alphanumerics, minus marketing prefixes that retailers add or
  drop inconsistently (Nike "Air Zoom", New Balance "Fresh Foam X").

Version numbers always stay in the key, so Pegasus 40 and 41 never merge.
"""
import re
from typing import Optional

# canonical brand -> aliases (lowercase) found in brand fields or product names
BRANDS = {
    "ASICS": ["asics"], "Saucony": ["saucony", "saucony originals"], "Brooks": ["brooks", "brooks running"],
    "HOKA": ["hoka", "hoka one one"], "Nike": ["nike", "nike running"], "On": ["on running", "on"],
    "New Balance": ["new balance", "new balance classics"], "Mizuno": ["mizuno"],
    "Altra": ["altra", "altra run natural", "altra running"], "PUMA": ["puma"],
    "adidas": ["adidas", "adidas terrex", "adidas running", "adidas performance"], "Salomon": ["salomon"],
    "Diadora": ["diadora"], "Topo Athletic": ["topo athletic", "topo"], "norda": ["norda"], "Karhu": ["karhu"],
    "Under Armour": ["under armour"], "Skechers": ["skechers", "skechers performance"], "Speedland": ["speedland"],
    "Craft": ["craft"], "Mount to Coast": ["mount to coast"], "NNormal": ["nnormal"], "KIPRUN": ["kiprun"],
    "Merrell": ["merrell"], "VJ": ["vj", "vj shoes"], "Veja": ["veja"], "Keen": ["keen"],
    "La Sportiva": ["la sportiva"], "Reebok": ["reebok"], "X-BIONIC": ["x-bionic"],
    "The North Face": ["the north face", "north face"], "TYR": ["tyr"], "Inov-8": ["inov-8", "inov8"],
    "Athletic Propulsion Labs": ["athletic propulsion labs", "apl"], "Scarpa": ["scarpa"],
    "Lane Eight": ["lane eight"], "COROS": ["coros"], "Tracksmith": ["tracksmith"], "Skora": ["skora"],
    "Hylo": ["hylo"], "rabbit": ["rabbit"], "R.A.D": ["r.a.d", "rad one"], "CEP": ["cep"], "Kailas": ["kailas"],
    "361 Degrees": ["361 degrees", "361°"], "Xero Shoes": ["xero shoes", "xero"], "Vivobarefoot": ["vivobarefoot"],
    # Recovery / accessory brands: kept recognizable so is_running_brand can exclude them.
    "OOFOS": ["oofos"], "Birkenstock": ["birkenstock"], "Teva": ["teva"], "OluKai": ["olukai"],
    "2Toms": ["2toms"], "Crep Protect": ["crep protect"], "Sof Sole": ["sof sole"], "Spenco": ["spenco"],
    "DryGuy": ["dryguy"], "OS1st": ["os1st"], "Sneaker Balls": ["sneaker balls"], "Yaktrax": ["yaktrax"],
    "Lock Laces": ["lock laces"], "ForceField": ["forcefield"], "Archies": ["archies"], "STAND+": ["stand+"],
    "Feetures": ["feetures"], "Balega": ["balega"], "Superfeet": ["superfeet"], "Currex": ["currex"],
}
NON_RUNNING_BRANDS = {
    "OOFOS", "Birkenstock", "Teva", "OluKai", "2Toms", "Crep Protect", "Sof Sole", "Spenco", "DryGuy", "OS1st",
    "Sneaker Balls", "Yaktrax", "Lock Laces", "ForceField", "Archies", "STAND+", "Feetures", "Balega",
    "Superfeet", "Currex",
}
# Words that are never a brand (truncated or promotional values seen in feeds).
_JUNK_BRANDS = {"new", "the", "la", "mount", "north", "men's", "mens", "women's", "womens", "unisex",
                "best seller", "new arrival", "new color", "low", "roll", "sale", ""}

_ALIAS_TO_BRAND = sorted(
    ((alias, brand) for brand, aliases in BRANDS.items() for alias in aliases),
    key=lambda pair: len(pair[0]), reverse=True,
)

# Tokens after the version number that make a genuinely different shoe.
MODIFIERS = {"gtx", "gore-tex", "goretex", "trail", "tr", "shield", "flyease", "mid", "waterproof", "wp",
             "max", "elite", "pro", "sl", "plus", "speed", "boa", "spikeless", "xc", "spike", "racer",
             "carbon", "hyper", "x"}
COLORS = {
    "black", "white", "grey", "gray", "blue", "red", "green", "orange", "yellow", "pink", "purple", "brown",
    "beige", "navy", "silver", "gold", "cream", "ivory", "teal", "coral", "olive", "tan", "khaki", "lime",
    "aqua", "charcoal", "oatmeal", "multi", "multicolor", "volt", "mint", "peach", "lavender", "lilac",
    "burgundy", "maroon", "rust", "copper", "bronze", "graphite", "pearl", "metallic", "neon",
}  # deliberately no "sky", "sun", "light"... which appear in model names (Wave Sky, Vectiv Sky)
_NOISE = re.compile(
    r"[®™©]|\b(?:men'?s|women'?s|mens|womens|unisex|kids'?|youth)\b|"
    r"\b(?:(?:road|trail)[- ]?)?running shoes?\b|\bsneakers?\b|\bshoes?\b|"
    r"\((?:wide|extra wide|narrow|[24]e|d|b)\)|\b(?:extra[- ])?wide\b|\b[24]e\b|"
    r"\s-\s*$",
    re.I,
)
_VERSION = re.compile(r"^(?:v?\d+(?:\.\d+)?|\d+v\d+|[a-z]+-?\d+[a-z]*|v\d+)$", re.I)
_KEY_PREFIXES = {
    "Nike": r"\b(?:air zoom|air|zoom)\b",
    "New Balance": r"\b(?:fresh foam x|fresh foam|fuelcell|fuel cell)\b",
    "HOKA": r"\bone one\b",
}


_LEADING_NOISE = re.compile(r"^(?:\s*(?:men'?s|women'?s|mens|womens|unisex|kids'?)\s+)+", re.I)


def _leading_brand(model: str) -> Optional[str]:
    """Brand named at the start of the product name, which beats a mislabeled brand field."""
    text = _LEADING_NOISE.sub("", (model or "").lower()).strip()
    for alias, canonical in _ALIAS_TO_BRAND:
        if len(alias) > 2 and re.match(rf"{re.escape(alias)}(?![\w-])", text):
            return canonical
    return None


def canonical_brand(brand: Optional[str], model: Optional[str] = "") -> str:
    """Canonical brand: a brand leading the product name, else the brand field, else any brand in the name."""
    leading = _leading_brand(model)
    if leading:
        return leading
    raw = (brand or "").strip()
    lowered = raw.lower()
    for alias, canonical in _ALIAS_TO_BRAND:
        if lowered == alias:
            return canonical
    text = f" {(model or '').lower()} "
    for alias, canonical in _ALIAS_TO_BRAND:
        if re.search(rf"(?<![\w-]){re.escape(alias)}(?![\w-])", text):
            if lowered in _JUNK_BRANDS or lowered.startswith(alias.split()[0]):
                return canonical
    if lowered in _JUNK_BRANDS:
        return ""
    return raw


def is_running_brand(brand: str) -> bool:
    return brand not in NON_RUNNING_BRANDS


def _strip_brand(name: str, brand: str) -> str:
    for alias in sorted(BRANDS.get(brand, [brand.lower()]), key=len, reverse=True):
        name = re.sub(rf"(?<![\w-]){re.escape(alias)}(?![\w-])", " ", name, flags=re.I)
    return name


def _drop_colorway(tokens: list) -> list:
    slash_at = next((i for i, t in enumerate(tokens) if "/" in t), None)
    # A version number after a color word belongs to the colorway ("Clifton 9 Gtx Black Black 1").
    first_color = next((i for i, t in enumerate(tokens) if i > 0 and t.lower() in COLORS and t.lower() not in MODIFIERS),
                       len(tokens))
    version_at = max((i for i, t in enumerate(tokens[:first_color]) if _VERSION.match(t) and "/" not in t), default=None)
    if version_at is not None and (slash_at is None or version_at < slash_at):
        head, tail = tokens[:version_at + 1], tokens[version_at + 1:]
        kept = []
        for token in tail:
            if token.lower() not in MODIFIERS:
                break
            kept.append(token)
        return head + kept
    if slash_at is not None:
        tokens = tokens[:slash_at]
    while len(tokens) > 1 and tokens[-1].lower() in COLORS:
        tokens = tokens[:-1]
    return tokens


def _split(brand: str, model: str) -> tuple:
    text = _NOISE.sub(" ", model or "")
    text = _strip_brand(text, brand)
    text = re.sub(r"\s+", " ", text).strip(" -–,|")
    tokens = text.split()
    kept = _drop_colorway(tokens)
    name = " ".join(kept).strip(" -–,|") or (model or "").strip()
    colorway = " ".join(tokens[len(kept):]).strip(" -–,|") if tokens[:len(kept)] == kept else ""
    return name, colorway


def clean_name(brand: str, model: str) -> str:
    """Model name without brand, gender, suffix noise, width or colorway."""
    return _split(brand, model)[0]


# Color words -> filter buckets shown in the UI.
COLOR_BUCKETS = {
    "black": "black", "charcoal": "black", "graphite": "black", "onyx": "black", "ebony": "black", "obsidian": "black",
    "white": "white", "ivory": "white", "cream": "white", "coconut": "white", "alabaster": "white", "snow": "white",
    "grey": "grey", "gray": "grey", "silver": "grey", "steel": "grey", "concrete": "grey", "pewter": "grey", "ash": "grey",
    "blue": "blue", "navy": "blue", "aqua": "blue", "cobalt": "blue", "indigo": "blue", "ultramarine": "blue",
    "sky": "blue", "azure": "blue", "denim": "blue",
    "red": "red", "burgundy": "red", "maroon": "red", "crimson": "red", "cherry": "red", "berry": "red",
    "green": "green", "olive": "green", "lime": "green", "mint": "green", "teal": "green", "moss": "green",
    "sage": "green", "volt": "green", "forest": "green", "jade": "green",
    "orange": "orange", "tangerine": "orange", "rust": "orange", "copper": "orange", "coral": "orange",
    "cantaloupe": "orange", "apricot": "orange",
    "yellow": "yellow", "gold": "yellow", "citron": "yellow", "lemon": "yellow", "yuzu": "yellow", "sun": "yellow",
    "pink": "pink", "rose": "pink", "peach": "pink", "magenta": "pink", "fuchsia": "pink", "morganite": "pink",
    "purple": "purple", "lilac": "purple", "lavender": "purple", "violet": "purple", "plum": "purple", "mauve": "purple",
    "taro": "purple",
    "brown": "brown", "beige": "brown", "tan": "brown", "khaki": "brown", "sand": "brown", "oatmeal": "brown",
    "mocha": "brown", "taupe": "brown", "bronze": "brown", "biscuit": "brown",
}
COLOR_ORDER = ["black", "white", "grey", "blue", "red", "green", "orange", "yellow", "pink", "purple", "brown"]


def color_buckets(colorway: str) -> list:
    """['black', 'blue'] for 'Black/Aegean Blue', in display order."""
    words = re.findall(r"[a-z]+", (colorway or "").lower())
    found = {COLOR_BUCKETS[w] for w in words if w in COLOR_BUCKETS}
    return [c for c in COLOR_ORDER if c in found]


def merge_key(brand: str, name: str) -> str:
    text = name.lower()
    prefix = _KEY_PREFIXES.get(brand)
    if prefix:
        stripped = re.sub(prefix, " ", text)
        text = stripped if stripped.strip() else text
    return f"{brand.lower()}:{re.sub(r'[^a-z0-9.]', '', text).strip('.')}"


def identify(brand: Optional[str], model: Optional[str]) -> dict:
    """{brand, model (display), model_key} for a raw listing."""
    canonical = canonical_brand(brand, model) or (brand or "").strip()
    name, colorway = _split(canonical, model or "")
    display = f"{canonical} {name}".strip() if canonical else name
    return {"brand": canonical, "model": display, "model_key": merge_key(canonical, name), "colorway": colorway}
