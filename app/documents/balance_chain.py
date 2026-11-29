"""D4 balance chain: the master gate for bank statements and passbooks (canonical spec 8.2, 8.3).

Credit or debit comes only from the running balance, never from the column a reader put the
amount in: prev_bal + amt == bal is a credit, prev_bal - amt == bal is a debit, anything else
fails at that exact row. A dropped decimal, a lost comma or a flipped sign shows up as a row
failure. Balances are signed: a Dr (overdrawn) balance is negative.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Mapping

from app.documents.amounts import AmountError, parse_amount

CREDIT = "Cr"
DEBIT = "Dr"


@dataclass
class Row:
    """One statement line. `amount` is unsigned; its direction is derived by the chain."""

    index: int
    date: date
    narration: str
    amount: Decimal
    balance: Decimal
    ref: str | None = None
    page: int | None = None
    direction: str | None = None  # CREDIT or DEBIT, set by the chain
    tags: list[dict[str, Any]] = field(default_factory=list)  # set by netting; rows are never deleted

    @property
    def signed(self) -> Decimal:
        return self.amount if self.direction == CREDIT else -self.amount


@dataclass(frozen=True)
class Failure:
    check: str
    row: int | None = None  # row index, when the failure sits on a row
    detail: str = ""


@dataclass
class ChainResult:
    rows: list[Row]
    opening: Decimal
    closing: Decimal | None
    total_credits: Decimal
    total_debits: Decimal
    failures: list[Failure]

    @property
    def ok(self) -> bool:
        return not self.failures

    @property
    def failed_rows(self) -> list[int]:
        return [f.row for f in self.failures if f.row is not None]


def _to_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def rows_from_dicts(items: Iterable[Mapping[str, Any]]) -> tuple[list[Row], list[Failure]]:
    """Rows from extracted dicts (date, narration, amount, balance, ref, page).

    `amount` may be a single value or separate `debit` / `credit` cells; the column it came
    from is ignored. An unparseable amount or balance is a row failure, never a guess.
    """
    rows: list[Row] = []
    failures: list[Failure] = []
    for i, item in enumerate(items):
        try:
            raw = item.get("amount")
            if raw in (None, ""):
                raw = item.get("credit") or item.get("debit")
            amount = abs(parse_amount(raw))
            balance = parse_amount(item["balance"])
        except (AmountError, KeyError, TypeError) as exc:
            failures.append(Failure("amount_unreadable", i, type(exc).__name__))
            amount, balance = Decimal(0), Decimal(0)
        rows.append(
            Row(
                index=i,
                date=_to_date(item["date"]),
                narration=str(item.get("narration", "")),
                amount=amount,
                balance=balance,
                ref=(str(item["ref"]).strip() or None) if item.get("ref") else None,
                page=item.get("page"),
            )
        )
    return rows, failures


def run_chain(
    rows: list[Row],
    opening: Decimal | str,
    *,
    closing: Decimal | str | None = None,
    summary: Mapping[str, Any] | None = None,
    pre_failures: Iterable[Failure] = (),
) -> ChainResult:
    """Derive Dr/Cr per row and check the whole chain.

    `summary` is the statement's own summary block if printed: opening, credits, debits,
    closing. Every mismatch is a failure; nothing is silently corrected.
    """
    opening = parse_amount(opening)
    failures = list(pre_failures)
    bad_rows = {f.row for f in failures}
    prev = opening
    credits = debits = Decimal(0)
    for row in rows:
        if row.index in bad_rows:
            prev = row.balance
            continue
        if row.amount > 0 and prev + row.amount == row.balance:
            row.direction = CREDIT
            credits += row.amount
        elif row.amount > 0 and prev - row.amount == row.balance:
            row.direction = DEBIT
            debits += row.amount
        else:
            failures.append(Failure("balance_chain", row.index, "prev_bal +/- amount != balance"))
        prev = row.balance

    last = rows[-1].balance if rows else opening
    stated_closing = parse_amount(closing) if closing is not None else None
    if not failures and opening + credits - debits != last:
        failures.append(Failure("opening_credits_debits_closing"))
    if stated_closing is not None and stated_closing != last:
        failures.append(Failure("closing_balance_mismatch"))
    if summary:
        for key, actual in (("opening", opening), ("credits", credits), ("debits", debits), ("closing", last)):
            if summary.get(key) is not None and parse_amount(summary[key]) != actual:
                failures.append(Failure("summary_block_mismatch", detail=key))

    failures.extend(date_order_failures(rows))
    failures.extend(duplicate_ref_failures(rows))
    return ChainResult(rows, opening, last, credits, debits, failures)


def date_order_failures(rows: list[Row]) -> list[Failure]:
    out = []
    for before, after in zip(rows, rows[1:]):
        if after.date < before.date:
            out.append(Failure("date_order", after.index))
    return out


def duplicate_ref_failures(rows: list[Row]) -> list[Failure]:
    """The same UTR or cheque number on two rows of the same direction.

    A reversal legitimately repeats the original reference in the opposite direction.
    """
    counts = Counter((r.ref, r.direction) for r in rows if r.ref)
    return [
        Failure("duplicate_reference", r.index)
        for r in rows
        if r.ref and counts[(r.ref, r.direction)] > 1
    ]
