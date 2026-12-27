"""
6pm.com scraper (Zappos' outlet store; often the deepest running-shoe discounts).

6pm server-renders search results into `window.__INITIAL_STATE__`, 100 products
per page, with brand, name, colorway (styleColor), sale/original price, gender
and URL. No browser needed.

Each product is one colorway. The colorway is passed as its own field, so
identity.py never has to guess where the name ends and the color begins.
"""
import json
import re
import time
from typing import Optional

import requests

BASE = "https://www.6pm.com"
SEARCH_URL = f"{BASE}/search"
SEARCH_TERMS = ("running shoes", "trail running shoes")
MAX_PAGES = 40
REQUEST_DELAY_S = 1.0
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                  "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}
_STATE = re.compile(r"window\.__INITIAL_STATE__\s*=\s*")
_KIDS = {"boys", "girls", "kids", "toddler", "infant", "little kids", "big kids"}
IMAGE_URL = "https://m.media-amazon.com/images/I/{}._AC_SR700,525_.jpg"


def parse_state(html: str) -> dict:
    """The page's __INITIAL_STATE__ object, or {} when absent."""
    match = _STATE.search(html)
    if not match:
        return {}
    try:
        state, _ = json.JSONDecoder().raw_decode(html[match.end():])
    except ValueError:
        return {}
    return state if isinstance(state, dict) else {}


def _gender(product: dict) -> Optional[str]:
    genders = [g.lower() for g in product.get("txAttrFacet_Gender") or []]
    if any(g in _KIDS for g in genders):
        return "kids"
    if "unisex" in genders or ("men" in genders and "women" in genders):
        return "Unisex"
    if "women" in genders:
        return "Women"
    if "men" in genders:
        return "Men"
    return None


def to_listing(product: dict) -> Optional[dict]:
    """Normalized listing dict, or None for non-shoes, kids' shoes or missing data."""
    if (product.get("productType") or "Shoes") != "Shoes":
        return None
    gender = _gender(product)
    name, brand, price = product.get("productName"), product.get("brandName"), product.get("price")
    url = product.get("productUrl") or product.get("productSeoUrl")
    if gender == "kids" or not (name and brand and price and url):
        return None
    colorway = (product.get("styleColor") or product.get("color") or "").strip()
    image_id = product.get("msaImageId")
    return {
        "brand": brand,
        "model": name,
        "colorway": colorway,
        "price": price,
        "list_price": product.get("originalPrice") or "",
        "image": IMAGE_URL.format(image_id) if image_id else product.get("thumbnailImageUrl"),
        "link": f"{BASE}{url}" if url.startswith("/") else url,
        "gender": gender,
        "retailer": "6pm",
    }


def _fetch_page(session: requests.Session, term: str, page: int) -> list:
    response = session.get(SEARCH_URL, params={"term": term, "page": page}, timeout=30)
    response.raise_for_status()
    return (parse_state(response.text).get("products") or {}).get("list") or []


def scrape_sixpm(max_pages: int = MAX_PAGES) -> list:
    session = requests.Session()
    session.headers.update(HEADERS)
    seen, listings = set(), []
    for term in SEARCH_TERMS:
        for page in range(1, max_pages + 1):
            try:
                products = _fetch_page(session, term, page)
            except requests.RequestException as exc:
                print(f"6pm: {term!r} page {page} failed: {exc}")
                break
            fresh = [p for p in products if (p.get("productId"), p.get("colorId")) not in seen]
            if not fresh:
                break
            for product in fresh:
                seen.add((product.get("productId"), product.get("colorId")))
                listing = to_listing(product)
                if listing:
                    listings.append(listing)
            time.sleep(REQUEST_DELAY_S)
    print(f"6pm: {len(listings)} listings")
    return listings


if __name__ == "__main__":
    for item in scrape_sixpm(max_pages=1)[:5]:
        print(item)
