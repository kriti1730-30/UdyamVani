"""The amount parser and the spoken-amount formatter (canonical spec 9.1)."""

import pytest

from app.content import get_content
from app.nlu.numbers import amount_words, format_inr, native_digits_to_ascii, parse_amount

# TEST-ONLY tables in the shape app/nlu/numbers.py reads. The real ones come from Lane L in
# data/number_words.json; these few words exist only to exercise the parser's logic.
TEST_TABLES = {
    "words": get_content().file("number_words")["words"],
    "romanized": {"hi": ["ek", "do", "teen", "chaar", "paanch", "chhah", "saat", "aath", "nau", "das",
                         "gyarah", "baarah"] + [f"x{i}" for i in range(13, 50)] + ["pachaas"]
                  + [f"x{i}" for i in range(51, 100)]},
    "scales": {"hi": {"sau": 100, "hazaar": 1000, "lakh": 100000, "crore": 10000000,
                      "हज़ार": 1000, "लाख": 100000},
               "en": {"hundred": 100, "thousand": 1000, "lakh": 100000, "crore": 10000000}},
    "fractions": {"hi": {"dedh": {"value": 1.5}, "dhai": {"value": 2.5}, "sava": {"add": 0.25},
                         "saade": {"add": 0.5}, "paune": {"add": -0.25}}},
    "range_words": {"hi": ["se", "ya"], "en": ["to", "or"]},
    "spoken_scales": {"hi": {"100": "सौ", "1000": "हज़ार", "100000": "लाख", "10000000": "करोड़"}},
    "currency": {"hi": "रुपये"},
}


def amount(text, lang="hi", tables=TEST_TABLES):
    return parse_amount(text, lang, tables)


@pytest.mark.parametrize(
    "said, rupees",
    [
        ("150000", 150000),
        ("1,50,000", 150000),
        ("150,000", 150000),
        ("₹2,00,000 chahiye", 200000),
        ("1.5 lakh", 150000),
        ("2.5 lakh", 250000),
        ("dedh lakh", 150000),
        ("dhai lakh", 250000),
        ("sava lakh", 125000),
        ("saade teen lakh", 350000),
        ("paune do lakh", 175000),
        ("do lakh", 200000),
        ("ek lakh pachaas hazaar", 150000),
        ("baarah lakh", 1200000),
        ("दो लाख", 200000),  # native Hindi number word from data + test scale
        ("२ लाख", 200000),  # Devanagari digit
        ("௨ lakh", 200000),  # Tamil digit
        ("౨ lakh", 200000),  # Telugu digit
        ("૨ lakh", 200000),  # Gujarati digit
        ("twenty five thousand", 25000),
        ("do lakh chahiye silai machine ke liye", 200000),
    ],
)
def test_amounts_in_rupees(said, rupees):
    assert amount(said) .value == rupees


@pytest.mark.parametrize(
    "said, status",
    [
        ("teen chaar lakh", "range"),
        ("teen se chaar lakh", "range"),
        ("3-4 lakh", "range"),
        ("do lakh ya teen lakh", "ambiguous"),
        ("1,5,0000", "invalid"),
        ("loan chahiye", "none"),
        ("", "none"),
    ],
)
def test_ranges_two_numbers_and_bad_grouping_ask_again(said, status):
    assert amount(said).status == status


def test_without_scale_tables_digits_and_native_words_still_parse():
    data = get_content().file("number_words")
    assert parse_amount("200000", "hi", data).value == 200000
    assert parse_amount("२,००,०००", "hi", data).value == 200000
    assert parse_amount("पचास", "hi", data).value == 50
    assert parse_amount("ஐம்பது", "ta", data).value == 50


def test_native_digits_become_ascii():
    assert native_digits_to_ascii("१२३ ૪૫ ௬ ౭") == "123 45 6 7"


def test_rupees_in_text_use_indian_grouping():
    assert format_inr(150000) == "₹1,50,000"
    assert format_inr(12345678) == "₹1,23,45,678"
    assert format_inr(500) == "₹500"


def test_spoken_amounts_use_words_and_the_currency_word():
    assert amount_words(250000, "hi", TEST_TABLES) == "दो लाख पचास हज़ार रुपये"
    assert amount_words(150, "hi", TEST_TABLES) == "एक सौ पचास रुपये"


def test_spoken_amounts_need_the_scale_table():
    assert amount_words(250000, "hi", get_content().file("number_words")) is None
