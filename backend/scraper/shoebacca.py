"""
Shoebacca scraper via Shopify's public collection feed.

GET /collections/running-shoes/products.json?limit=250&page=N returns products
with vendor, title, tags (gender, "Color::Grey") and variants carrying size,
width, price, compare-at price and availability, so this scraper also fills
per-size stock (size/width filters).
"""
import re
import time
from typing import Optional

import requests

BASE = "https://www.shoebacca.com"
FEED = f"{BASE}/collections/running-shoes/products.json"
PAGE_SIZE = 250
MAX_PAGES = 30
REQUEST_DELAY_S = 1.0
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                  "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Accept": "application/json",
}
_KIDS_TAGS = {"kids", "youth", "toddler", "infant", "boys", "girls", "big kids", "little kids"}
_COLOR_TAG = re.compile(r"color::\s*([^~]+)", re.I)


def _tags(product: dict) -> list:
    tags = product.get("tags") or []
    return tags if isinstance(tags, list) else [t.strip() for t in str(tags).split(",")]


def _gender(tags: list) -> Optional[str]:
    lowered = {t.lower() for t in tags}
    if lowered & _KIDS_TAGS:
        return "kids"
    if "unisex" in lowered or {"mens", "womens"} <= lowered:
        return "Unisex"
    if "womens" in lowered or "women" in lowered:
        return "Women"
    if "mens" in lowered or "men" in lowered:
        return "Men"
    return None


def _colorway(tags: list) -> str:
    for tag in tags:
        match = _COLOR_TAG.search(tag)
        if match:
            return match.group(1).strip()
    return ""


def _variants(product: dict, link: str) -> list:
    return [
        {
            "size": v.get("option1") or "",
            "width": v.get("option2") or "",
            "price": f"${float(v['price']):.2f}" if v.get("price") else "",
            "list_price": f"${float(v['compare_at_price']):.2f}" if v.get("compare_at_price") else "",
            "available": bool(v.get("available")),
            "variant_id": str(v.get("id", "")),
            "link": f"{link}?variant={v.get('id')}",
        }
        for v in product.get("variants") or []
    ]


def to_listing(product: dict) -> Optional[dict]:
    tags = _tags(product)
    gender = _gender(tags)
    if gender == "kids" or not product.get("title") or not product.get("vendor"):
        return None
    link = f"{BASE}/products/{product.get('handle')}"
    variants = _variants(product, link)
    prices = [float(v["price"]) for v in product.get("variants") or [] if v.get("available") and v.get("price")]
    if not prices:
        return None  # sold out everywhere
    images = product.get("images") or []
    return {
        "brand": product["vendor"],
        "model": product["title"],
        "colorway": _colorway(tags),
        "price": f"${min(prices):.2f}",
        "image": images[0].get("src") if images else None,
        "link": link,
        "gender": gender,
        "size_variants": variants,
        "retailer": "Shoebacca",
    }


def scrape_shoebacca(max_pages: int = MAX_PAGES) -> list:
    session = requests.Session()
    session.headers.update(HEADERS)
    listings = []
    for page in range(1, max_pages + 1):
        try:
            response = session.get(FEED, params={"limit": PAGE_SIZE, "page": page}, timeout=30)
            response.raise_for_status()
            products = response.json().get("products") or []
        except (requests.RequestException, ValueError) as exc:
            print(f"Shoebacca: page {page} failed: {exc}")
            break
        if not products:
            break
        listings.extend(filter(None, (to_listing(p) for p in products)))
        time.sleep(REQUEST_DELAY_S)
    print(f"Shoebacca: {len(listings)} listings")
    return listings


if __name__ == "__main__":
    for item in scrape_shoebacca(max_pages=1)[:5]:
        print({k: v for k, v in item.items() if k != "size_variants"})
