from decimal import Decimal

import pytest

from app.documents.amounts import AmountError, parse_amount


@pytest.mark.parametrize(
    "text, value",
    [
        ("1,50,000.00", "150000.00"),
        ("150,000.00", "150000.00"),
        ("12,34,567", "1234567"),
        ("₹ 2,500.50", "2500.50"),
        ("1,500.00 Dr", "-1500.00"),
        ("1,500.00Cr", "1500.00"),
        ("(3,000.00)", "-3000.00"),
        ("-45.5", "-45.5"),
        ("999", "999"),
    ],
)
def test_accepts_indian_and_western_forms(text, value):
    assert parse_amount(text) == Decimal(value)


@pytest.mark.parametrize("text", ["1,5,000", "15,00.00", "1,50,00", "12.345", "abc", "", "1.2.3"])
def test_rejects_invalid_grouping_instead_of_guessing(text):
    with pytest.raises(AmountError):
        parse_amount(text)
