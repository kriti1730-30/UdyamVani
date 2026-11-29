from decimal import Decimal

import pytest

from app.documents import netting
from app.documents.netting import EXCLUDED, UNRESOLVED

from .helpers import build_rows, chained, load


def test_sweep_mod_fixture_nets_out_own_money_and_keeps_every_row():
    fx = load("sweep_mod.json")
    chain = chained(fx["rows"], fx["opening"])
    assert chain.ok
    result = netting.net_account(chain.rows)
    assert len(result.rows) == len(fx["rows"])  # never deleted
    assert result.net_credits == Decimal(fx["expected"]["net_credits"])
    untagged = [r.narration for r in result.rows if r.direction == "Cr" and not r.tags]
    assert untagged == fx["expected"]["sales_credits"]
    kinds = result.by_tag()
    assert set(kinds) == {"fd_reverse_sweep", "fd_interest", "reversal_paired_to_original", "loan_disbursal"}
    sweep_out = next(r for r in result.rows if "SWEEP TO MOD" in r.narration)
    assert sweep_out.tags[0]["kind"] == "fd_mod_sweep"


def test_tag_kinds_come_from_rules():
    rows = chained(build_rows("0", [("2026-05-01", "X", "10")]), "0").rows
    with pytest.raises(ValueError):
        netting.tag(rows[0], "made_up_kind", EXCLUDED, "test")


def test_reversal_without_original_stays_unresolved():
    rows = chained(build_rows("1000", [("2026-05-01", "IMPS REV/UNKNOWN", "300", "R9")]), "1000").rows
    result = netting.net_account(rows)
    assert rows[0].tags[0]["status"] == UNRESOLVED
    assert result.net_credits == Decimal(300) and result.unresolved_credits == Decimal(300)


def test_own_transfer_needs_shared_reference():
    personal = chained(build_rows("50000", [
        ("2026-05-04", "CUSTOMER UPI", "30000", "UPI1"),
        ("2026-05-05", "NEFT TO SHOP A/C", "-30000", "N555"),
    ]), "50000").rows
    shop = chained(build_rows("0", [
        ("2026-05-05", "NEFT FROM SHYAM LAL", "30000", "N555"),
        ("2026-05-05", "UPI FROM SHYAM", "30000", "U999"),
    ]), "0").rows
    pairs = netting.pair_own_transfers({"personal": personal, "shop": shop})
    assert pairs == [("personal", 1, "shop", 0)]
    netting.flag_unpaired_same_amount({"personal": personal, "shop": shop})
    shop_result = netting.summarise(shop)
    # The traced transfer is excluded; the other credit's look-alike debit is already explained.
    assert shop_result.net_credits == Decimal(30000)
    assert shop[1].tags == []
    # The customer's original payment is a separate sale and stays counted once.
    assert netting.summarise(personal).net_credits == Decimal(30000)


def test_borrower_declared_capital_is_excluded():
    rows = chained(build_rows("0", [("2026-05-01", "CASH DEP", "50000")]), "0").rows
    result = netting.net_account(rows, declared={0: "capital_introduced"})
    assert result.net_credits == 0


def test_same_day_same_amount_without_reference_stays_unresolved():
    personal = chained(build_rows("50000", [("2026-05-05", "TRF TO SHOP", "-30000")]), "50000").rows
    shop = chained(build_rows("0", [("2026-05-05", "UPI FROM SHYAM", "30000", "U999")]), "0").rows
    assert netting.pair_own_transfers({"personal": personal, "shop": shop}) == []
    netting.flag_unpaired_same_amount({"personal": personal, "shop": shop})
    assert shop[0].tags[0]["status"] == UNRESOLVED
    assert netting.summarise(shop).net_credits == Decimal(30000)


def test_narration_patterns_live_in_rules_and_compile():
    import re

    from app.content import get_content

    rules = get_content().rules["checks"]["bank_net_credit_exclusions"]
    assert set(rules) == set(netting.exclusion_kinds())
    for kind, entry in rules.items():
        assert set(entry) == {"patterns"}, kind
        for pattern in entry["patterns"]:
            re.compile(pattern)
