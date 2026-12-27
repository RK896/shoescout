import pytest

from classify import classify, normalize_category, normalize_gender


@pytest.mark.parametrize("texts,expected", [
    (("Women's Ghost 16",), "Women"),
    (("Ghost 16", None, "https://shop.example/womens-ghost-16.html"), "Women"),
    (("Novablast 4 W",), "Women"),
    (("Men's Pegasus 41",), "Men"),
    (("https://x.example/mens/pegasus",), "Men"),
    (("Cloudmonster unisex",), "Unisex"),
    (("Pegasus 41",), None),
    ((None,), None),
])
def test_normalize_gender(texts, expected):
    assert normalize_gender(*texts) == expected


def test_womens_is_not_misread_as_mens():
    assert normalize_gender("https://x.example/womens/pegasus") == "Women"


@pytest.mark.parametrize("texts,expected", [
    (("HOKA Speedgoat 6",), "trail"),
    (("Pegasus Trail 5",), "trail"),
    (("Men's Trail Running Shoes",), "trail"),
    (("Men's Running Shoes",), "road"),
    (("Ghost 16",), None),
])
def test_normalize_category(texts, expected):
    assert normalize_category(*texts) == expected


def test_classify_keeps_explicit_values_and_defaults_to_road():
    explicit = classify({"model": "Speedgoat 6", "gender": "womens", "category": "trail"})
    assert explicit["gender"] == "Women" and explicit["category"] == "trail"

    inferred = classify({"model": "Ghost 16", "link": "https://rw.example/womens-ghost.html"})
    assert inferred["gender"] == "Women" and inferred["category"] == "road"


def test_classify_does_not_mutate():
    shoe = {"model": "Peregrine 14"}
    assert classify(shoe)["category"] == "trail"
    assert "category" not in shoe
