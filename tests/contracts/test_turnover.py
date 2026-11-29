import json
from pathlib import Path

import pytest

from app.contracts.turnover import compare_gst


@pytest.mark.parametrize("gst,inputs,expected", [
    (0, {"itr": 50000}, "nil_gst_returns_with_sales"),
    (0, {"bank": 49999}, None),
    (0, {"itr": 0, "bank": 0}, None),
    (0, {"bank": 90000, "registered": False}, None),
    (200000, {"itr": 0, "bank": 0}, None),
    (200000, {"itr": 175001}, None),
    (200000, {"itr": 175000}, "itr_below_gst"),
    (400000, {"itr": 502000, "outward_tax": 100000}, "ITR turnover seems to include GST"),
    (400000, {"itr": 502001, "outward_tax": 100000}, "itr_above_gst"),
    (200000, {"bank": 300000}, "excess_bank_credits"),
    (200000, {"bank": 90000}, "low_bank_credits"),
    (40000, {"bank": 60000}, None),
    (40000, {"bank": 16000}, None),
    (560000, {"itr": 500000}, "itr_below_gst"),
])
def test_comparable_window(gst, inputs, expected):
    rules = json.loads((Path(__file__).resolve().parents[2] / "data/rules.json").read_text("utf-8"))
    args = {"registered": True, "nil_returns": gst == 0, **inputs}
    result = compare_gst(rules["checks"], gst_turnover=gst, **args)
    assert [item[-1] for item in result] == ([expected] if expected else [])
