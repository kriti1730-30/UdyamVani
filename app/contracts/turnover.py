"""Compare one like-for-like GST window. None means unavailable, never nil."""
from decimal import Decimal


def compare_gst(checks, *, registered, nil_returns, gst_turnover, bank=None,
                itr=None, outward_tax=None):
    """Pass tax-inclusive GST for bank comparison, FY tax-exclusive GST for ITR.

    Call separately for the two bases. Inputs are rupees for the same period.
    """
    if not registered or gst_turnover is None:
        return []
    rule = checks["turnover_product"]
    if gst_turnover == 0:
        if nil_returns and any(value is not None and value >= rule["nil_gst_sales_min"]
                               for value in (bank, itr)):
            return [("WARN", "W_TURNOVER_MISMATCH", rule["nil_gst_reason"])]
        return []
    findings = []
    floor = rule["percentage_difference_min"]
    if bank and abs(bank - gst_turnover) >= floor:
        if (bank - gst_turnover) * 100 > checks["bank_vs_gst_warn_above_percent"] * gst_turnover:
            findings.append(("WARN", "W_TURNOVER_MISMATCH", "excess_bank_credits"))
        elif bank * 100 < checks["bank_vs_gst_inform_below_percent"] * gst_turnover:
            findings.append(("INFORM", "low_bank_credits"))
    if itr:
        gap = itr - gst_turnover
        if outward_tax is not None and abs(gap - outward_tax) <= max(
            rule["gst_tax_gap_floor"], Decimal(outward_tax) * rule["gst_tax_gap_percent"] / 100
        ):
            findings.append(("INFORM", rule["tax_gap_message"]))
        elif -gap >= floor and -gap * 100 > checks["gst_vs_itr_warn_tolerance_percent"] * gst_turnover:
            findings.append(("WARN", "W_TURNOVER_MISMATCH", "itr_below_gst"))
        elif gap > 0:
            findings.append(("INFORM", "itr_above_gst"))
    return findings
