from datetime import date, timedelta
from decimal import Decimal

from app.content import get_content
from app.documents import cc_od
from app.documents.amounts import parse_amount

from .helpers import build_rows, chained, load

CHECKS = get_content().rules["checks"]
START, END = date(2026, 5, 1), date(2026, 10, 31)


def test_cc_od_fixture_is_detected_and_regular():
    fx = load("cc_od.json")
    chain = chained(fx["rows"], fx["opening"])
    assert chain.ok
    limit = parse_amount(fx["sanctioned_limit"])
    det = cc_od.detect(chain.rows, sanctioned_limit=limit)
    status = cc_od.evaluate(
        chain.rows, chain.opening,
        period_from=date.fromisoformat(fx["period_from"]), period_to=date.fromisoformat(fx["period_to"]),
        sanctioned_limit=limit, drawing_power=parse_amount(fx["drawing_power"]),
    )
    assert det.is_cc_od and not det.needs_limit_ask
    assert len(det.interest_months) == 6
    assert status.stage == "regular" and status.findings == []
    assert status.running_debt == Decimal("200000.00")


def test_detection_without_header_asks_limit():
    fx = load("cc_od.json")
    det = cc_od.detect(chained(fx["rows"], fx["opening"]).rows)
    assert det.is_cc_od and det.needs_limit_ask


def _over_limit(days_over):
    """Within the limit until the excess starts days_over days before the period end."""
    excess_start = END - timedelta(days=days_over - 1)
    txns = [("2026-05-02", "NEFT CUST", "5000", "A1"), ("2026-05-28", "INT CHG", "-1000"),
            (excess_start.isoformat(), "CHQ SUPPLIER", "-80000", "C1")]
    for m in ("06", "07", "08", "09", "10"):  # credits keep flowing, so only the excess rule applies
        txns.append((f"2026-{m}-01", "NEFT CUST", "1000", f"N{m}"))
    txns.sort(key=lambda t: t[0])
    rows = chained(build_rows("-150000", txns), "-150000").rows
    return cc_od.evaluate(rows, Decimal("-150000"), period_from=START, period_to=END,
                          sanctioned_limit=Decimal("200000"))


def test_sma_stages_follow_rules_day_counts():
    sma1, sma2, ooo = CHECKS["cc_od_sma1_days"], CHECKS["cc_od_sma2_days"], CHECKS["cc_od_out_of_order_days"]
    s = _over_limit(sma1)
    assert s.stage == "regular" and s.excess_days == sma1
    s = _over_limit(sma1 + 1)
    assert s.stage == "SMA-1" and s.findings == [("WARN", "W_CC_OD_SMA1", "over_limit_sma1")] and not s.blocks
    s = _over_limit(sma2 + 1)
    assert s.stage == "SMA-2" and s.findings == [("BLOCK", "W_CC_OD_OUT_OF_ORDER", "over_limit_sma2")]
    s = _over_limit(ooo + 1)
    assert s.stage == "out_of_order" and s.findings[0][:2] == ("BLOCK", "W_CC_OD_OUT_OF_ORDER")


def test_lower_of_limit_and_drawing_power():
    rows = chained(build_rows("-150000", [("2026-08-01", "NEFT", "1000", "X")]), "-150000").rows
    status = cc_od.evaluate(rows, Decimal("-150000"), period_from=START, period_to=END,
                            sanctioned_limit=Decimal("200000"), drawing_power=Decimal("100000"))
    assert status.excess_days > CHECKS["cc_od_out_of_order_days"]


def test_no_credits_or_credits_below_interest_in_window():
    quiet = chained(build_rows("-100000", [("2026-05-03", "NEFT", "2000", "A"), ("2026-09-28", "INT CHG", "-1000")]),
                    "-100000").rows
    s = cc_od.evaluate(quiet, Decimal("-100000"), period_from=START, period_to=END, sanctioned_limit=Decimal("200000"))
    assert ("BLOCK", "W_CC_OD_OUT_OF_ORDER", "no_credits_in_window") in s.findings
    thin = chained(build_rows("-100000", [("2026-09-01", "NEFT", "500", "A"), ("2026-09-28", "INT CHG", "-1200")]),
                   "-100000").rows
    s = cc_od.evaluate(thin, Decimal("-100000"), period_from=START, period_to=END, sanctioned_limit=Decimal("200000"))
    assert s.findings[-1][2] == "credits_in_window_below_interest_debited"


def test_short_statement_skips_window_check():
    rows = chained(build_rows("-100000", [("2026-10-01", "INT CHG", "-1000")]), "-100000").rows
    s = cc_od.evaluate(rows, Decimal("-100000"), period_from=date(2026, 10, 1), period_to=END,
                       sanctioned_limit=Decimal("200000"))
    assert s.credits_in_window is None and s.findings == []
