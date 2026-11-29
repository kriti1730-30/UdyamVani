"""CC/OD accounts: detection and RBI day-end out-of-order checks (canonical spec 7.3; R2 Q2).

A cash-credit or overdraft account runs in Dr balance by design, so a negative balance alone is
never a warning and never a bounce. Detection: Dr balances plus monthly interest ("INT")
debits, plus the sanctioned limit / drawing power from the header (asked by voice if missing).

Day-end checks follow rules.checks.cc_od_day_end and warnings.conditional_checks
.W_CC_OD_OUT_OF_ORDER, evaluated at the last day-end of the statement:

- continuous outstanding above the lower of sanctioned limit and drawing power:
  over cc_od_sma1_days -> SMA-1, W_CC_OD_SMA1 (WARN);
  over cc_od_sma2_days -> SMA-2, W_CC_OD_OUT_OF_ORDER (BLOCK);
  over cc_od_out_of_order_days -> out of order / NPA, W_CC_OD_OUT_OF_ORDER (BLOCK);
- in the previous cc_od_out_of_order_days: no credits, or credits below interest debited
  -> out of order, W_CC_OD_OUT_OF_ORDER (BLOCK).

The sanctioned limit, not the balance, is the running debt for Q4 / D12.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.content import get_content
from app.documents.balance_chain import CREDIT, DEBIT, Row

SMA1_WARNING = "W_CC_OD_SMA1"  # WARN
WARNING_ID = "W_CC_OD_OUT_OF_ORDER"  # BLOCK: SMA-2, over the out-of-order days, no credits, credits < interest
_INTEREST = re.compile(r"\b(INT|INTEREST|INT\.?\s*(COLL|CHG|DEBIT|APPLIED)?)\b")


@dataclass
class CcOdDetection:
    is_cc_od: bool
    negative_balance_days: int
    interest_months: list[str]
    sanctioned_limit: Decimal | None
    drawing_power: Decimal | None

    @property
    def needs_limit_ask(self) -> bool:
        """Ask the sanctioned limit by voice when the header did not print it."""
        return self.is_cc_od and self.sanctioned_limit is None


@dataclass
class CcOdStatus:
    evaluated_on: date
    excess_days: int  # continuous days above the lower of limit and DP, up to evaluated_on
    stage: str  # "regular" | "SMA-1" | "SMA-2" | "out_of_order"
    credits_in_window: Decimal | None  # None when the statement is shorter than the window
    interest_in_window: Decimal | None
    findings: list[tuple[str, str, str]] = field(default_factory=list)  # (severity, warning, reason)
    running_debt: Decimal | None = None  # the sanctioned limit, for Q4 / D12

    @property
    def blocks(self) -> bool:
        return any(sev == "BLOCK" for sev, _, _ in self.findings)


def _checks() -> dict[str, Any]:
    return get_content().rules["checks"]


def is_interest_debit(row: Row) -> bool:
    return row.direction == DEBIT and bool(_INTEREST.search(row.narration.upper()))


def detect(rows: list[Row], *, sanctioned_limit: Decimal | None = None,
           drawing_power: Decimal | None = None) -> CcOdDetection:
    """CC/OD when the account runs in Dr balance and interest is debited month after month,
    or the header prints a limit or drawing power."""
    negative_days = {r.date for r in rows if r.balance < 0}
    interest_months = sorted({r.date.strftime("%Y-%m") for r in rows if is_interest_debit(r)})
    header = sanctioned_limit is not None or drawing_power is not None
    is_cc_od = bool(negative_days) and (len(interest_months) >= 2 or header)
    return CcOdDetection(is_cc_od, len(negative_days), interest_months, sanctioned_limit, drawing_power)


def day_end_balances(rows: list[Row], opening: Decimal, start: date, end: date) -> dict[date, Decimal]:
    """The balance at each day-end from start to end; days without entries carry forward."""
    last_by_day: dict[date, Decimal] = {}
    for row in rows:
        last_by_day[row.date] = row.balance
    out: dict[date, Decimal] = {}
    balance = opening
    day = start
    while day <= end:
        balance = last_by_day.get(day, balance)
        out[day] = balance
        day += timedelta(days=1)
    return out


def evaluate(
    rows: list[Row],
    opening: Decimal,
    *,
    period_from: date,
    period_to: date,
    sanctioned_limit: Decimal,
    drawing_power: Decimal | None = None,
) -> CcOdStatus:
    """Classify the account at the statement's last day-end. Only chained rows count."""
    checks = _checks()
    sma1, sma2, ooo = checks["cc_od_sma1_days"], checks["cc_od_sma2_days"], checks["cc_od_out_of_order_days"]
    ceiling = min(v for v in (sanctioned_limit, drawing_power) if v is not None)
    balances = day_end_balances([r for r in rows if r.direction], opening, period_from, period_to)

    excess_days = 0
    day = period_to
    while day >= period_from and -balances[day] > ceiling:
        excess_days += 1
        day -= timedelta(days=1)

    stage = "regular"
    findings: list[tuple[str, str, str]] = []
    if excess_days > ooo:
        stage = "out_of_order"
        findings.append(("BLOCK", WARNING_ID, "over_limit_beyond_out_of_order_days"))
    elif excess_days > sma2:
        stage = "SMA-2"
        findings.append(("BLOCK", WARNING_ID, "over_limit_sma2"))
    elif excess_days > sma1:
        stage = "SMA-1"
        findings.append(("WARN", SMA1_WARNING, "over_limit_sma1"))

    window_start = period_to - timedelta(days=ooo - 1)
    credits = interest = None
    if window_start >= period_from:
        in_window = [r for r in rows if window_start <= r.date <= period_to]
        credits = sum((r.amount for r in in_window if r.direction == CREDIT), Decimal(0))
        interest = sum((r.amount for r in in_window if is_interest_debit(r)), Decimal(0))
        if credits == 0:
            stage = "out_of_order"
            findings.append(("BLOCK", WARNING_ID, "no_credits_in_window"))
        elif credits < interest:
            stage = "out_of_order"
            findings.append(("BLOCK", WARNING_ID, "credits_in_window_below_interest_debited"))

    return CcOdStatus(period_to, excess_days, stage, credits, interest, findings,
                      running_debt=sanctioned_limit)
