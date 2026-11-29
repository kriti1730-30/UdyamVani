from decimal import Decimal

from app.documents.balance_chain import CREDIT, DEBIT, rows_from_dicts, run_chain


def chain(items, opening="1000.00", **kw):
    rows, failures = rows_from_dicts(items)
    return run_chain(rows, opening, pre_failures=failures, **kw)


def test_direction_comes_from_balance_delta_not_column():
    # The reader put the debit in the credit column; the chain still calls it a debit.
    result = chain([
        {"date": "2026-05-02", "narration": "UPI/CUST", "credit": "500.00", "balance": "1,500.00"},
        {"date": "2026-05-03", "narration": "ATM", "credit": "200.00", "balance": "1,300.00"},
    ])
    assert result.ok
    assert [r.direction for r in result.rows] == [CREDIT, DEBIT]
    assert result.total_credits == Decimal("500.00") and result.total_debits == Decimal("200.00")


def test_dropped_decimal_breaks_at_that_row():
    result = chain([
        {"date": "2026-05-02", "narration": "A", "amount": "500.00", "balance": "1,500.00"},
        {"date": "2026-05-03", "narration": "B", "amount": "20000", "balance": "1,300.00"},  # was 200.00
        {"date": "2026-05-04", "narration": "C", "amount": "100.00", "balance": "1,400.00"},
    ])
    assert not result.ok
    assert result.failed_rows == [1]


def test_summary_block_must_match():
    items = [{"date": "2026-05-02", "narration": "A", "amount": "500.00", "balance": "1,500.00"}]
    assert chain(items, summary={"opening": "1000", "credits": "500", "debits": "0", "closing": "1500"}).ok
    bad = chain(items, summary={"credits": "5000"})
    assert [f.check for f in bad.failures] == ["summary_block_mismatch"]


def test_overdrawn_balances_chain_normally():
    result = chain([
        {"date": "2026-05-02", "narration": "SUPPLIER", "amount": "5,000.00", "balance": "2,000.00 Dr"},
        {"date": "2026-05-03", "narration": "CASH", "amount": "1,000.00", "balance": "1,000.00 Dr"},
    ], opening="3,000.00")
    assert result.ok
    assert [r.direction for r in result.rows] == [DEBIT, CREDIT]


def test_date_order_and_duplicate_utr():
    result = chain([
        {"date": "2026-05-05", "narration": "A", "amount": "100", "balance": "1100", "ref": "UTR1"},
        {"date": "2026-05-04", "narration": "B", "amount": "100", "balance": "1200", "ref": "UTR1"},
    ])
    checks = {f.check for f in result.failures}
    assert checks == {"date_order", "duplicate_reference"}


def test_unreadable_amount_is_a_row_failure():
    result = chain([{"date": "2026-05-02", "narration": "A", "amount": "1,5,00", "balance": "1500"}])
    assert [f.check for f in result.failures] == ["amount_unreadable"]
