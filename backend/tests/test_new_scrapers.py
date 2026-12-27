from scraper import shoebacca, sixpm


def test_sixpm_parses_state_and_listing():
    html = 'x<script>window.__INITIAL_STATE__ = {"products": {"list": [1]}};</script>'
    assert sixpm.parse_state(html) == {"products": {"list": [1]}}
    assert sixpm.parse_state("no state") == {}
    listing = sixpm.to_listing({
        "productType": "Shoes", "brandName": "adidas", "productName": "Adizero Boston 13 Running Shoes",
        "styleColor": "Off-White/Beam Orange", "price": "$120.00", "originalPrice": "$160.00",
        "productUrl": "/p/x/product/1/color/2", "msaImageId": "71abc", "txAttrFacet_Gender": ["Women"]})
    assert listing["colorway"] == "Off-White/Beam Orange" and listing["gender"] == "Women"
    assert listing["link"] == "https://www.6pm.com/p/x/product/1/color/2" and "71abc" in listing["image"]


def test_sixpm_skips_kids_and_non_shoes():
    base = {"brandName": "Nike", "productName": "Pegasus", "price": "$50", "productUrl": "/p"}
    assert sixpm.to_listing({**base, "productType": "Shoes", "txAttrFacet_Gender": ["Boys"]}) is None
    assert sixpm.to_listing({**base, "productType": "Clothing"}) is None


def test_shoebacca_listing_with_sizes():
    product = {
        "title": "Triumph 24 Running Shoes", "vendor": "Saucony", "handle": "triumph-24",
        "tags": ["Running", "SAPG::S10099 ~ Color::Grey", "Womens"],
        "images": [{"src": "https://cdn/x.jpg"}],
        "variants": [
            {"id": 1, "option1": "8", "option2": "Medium", "price": "169.95", "compare_at_price": None, "available": True},
            {"id": 2, "option1": "9", "option2": "Wide", "price": "149.95", "compare_at_price": "169.95", "available": True},
            {"id": 3, "option1": "10", "option2": "Medium", "price": "99.00", "available": False},
        ],
    }
    listing = shoebacca.to_listing(product)
    assert listing["price"] == "$149.95" and listing["colorway"] == "Grey" and listing["gender"] == "Women"
    assert [(v["size"], v["width"], v["available"]) for v in listing["size_variants"]] == [
        ("8", "Medium", True), ("9", "Wide", True), ("10", "Medium", False)]


def test_shoebacca_skips_kids_and_sold_out():
    product = {"title": "X", "vendor": "Y", "handle": "x", "tags": ["Kids"], "variants": [{"price": "1", "available": True}]}
    assert shoebacca.to_listing(product) is None
    sold_out = {**product, "tags": ["Mens"], "variants": [{"price": "1", "available": False}]}
    assert shoebacca.to_listing(sold_out) is None
