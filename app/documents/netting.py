"""Net own-money movements out of D4 credits (canonical spec 7.3, 8.3; R4 Q1; section 5 "₹30,000").

Every row stays listed. A row the netting recognises gets a tag; nothing is deleted. The tag
kinds are exactly rules.checks.bank_net_credit_exclusions. A tag has a status:

- "excluded": the evidence holds, so the credit leaves net credits (sales and digital share).
- "unresolved": a claim or a look-alike without the evidence the spec asks for (for example an
  own-account transfer with no traced debit in the other account). The credit stays in net
  credits, is listed with the evidence still needed, and dependent warnings can be withheld.

The narration patterns below recognise how Indian banks print these entries. They describe
statement text only; thresholds and rules stay in data/rules.json.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Mapping

from app.content import get_content
from app.documents.balance_chain import CREDIT, DEBIT, Row

EXCLUDED = "excluded"
UNRESOLVED = "unresolved"

# Narration patterns, upper-case text. Order matters: the first match wins.
_CREDIT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("fd_interest", re.compile(r"\b(FD|TD|MOD|TERM DEP\w*)[\s/-]*INT\b|\bINT\w*[\s/-]+(ON[\s/-]+)?(FD|TD|MOD)\b")),
    ("fd_closure", re.compile(r"\b(FD|TD|TERM DEP\w*)\b.*\b(CLOS\w*|PREMAT\w*|MATUR\w*|PRE[\s-]?CLOS\w*)\b")),
    ("fd_reverse_sweep", re.compile(r"\b(REV\w*[\s/-]*SWEEP|SWEEP[\s/-]*(IN|REV\w*|BACK)|MOD[\s/-]*(BREAK|REDEMP\w*|CLOS\w*|REV\w*)|AUTO[\s/-]*SWEEP)\b")),
    ("loan_disbursal", re.compile(r"\b(LOAN[\s/-]*DISB\w*|DISBURSE\w*|DISB)\b")),
    ("refund", re.compile(r"\bREFUND\b")),
)
_REVERSAL = re.compile(r"\b(REV|REVERSAL|RVSL|REVERSED)\b")
_CHEQUE_RETURN = re.compile(r"\b(CHQ|CHEQUE|CLG)\b.*\b(RET\w*|RTN)\b|\b(RET\w*|RTN)\b.*\b(CHQ|CHEQUE)\b")
_DEBIT_SWEEP = re.compile(r"\b(SWEEP|MOD|TO[\s/-]+FD|FD[\s/-]+BOOK\w*|TD[\s/-]+BOOK\w*)\b")
_SELF = re.compile(r"\b(SELF|OWN[\s/-]+A/?C)\b")
_CASH = re.compile(r"\b(CASH|CDM)\b")  # "CASH DEP SELF" is a cash deposit, not a transfer


@dataclass
class NettingResult:
    rows: list[Row]
    gross_credits: Decimal
    excluded_credits: Decimal
    unresolved_credits: Decimal

    @property
    def net_credits(self) -> Decimal:
        return self.gross_credits - self.excluded_credits

    def by_tag(self) -> dict[str, Decimal]:
        out: dict[str, Decimal] = defaultdict(Decimal)
        for row in self.rows:
            for tag in row.tags:
                if row.direction == CREDIT and tag["status"] == EXCLUDED:
                    out[tag["kind"]] += row.amount
        return dict(out)

    def net_credits_by_month(self) -> dict[str, Decimal]:
        out: dict[str, Decimal] = defaultdict(Decimal)
        for row in self.rows:
            if row.direction == CREDIT and not _is_excluded(row):
                out[row.date.strftime("%Y-%m")] += row.amount
        return dict(out)


def exclusion_kinds() -> list[str]:
    return list(get_content().rules["checks"]["bank_net_credit_exclusions"])


def tag(row: Row, kind: str, status: str, evidence: str, needs: str | None = None) -> None:
    if kind not in exclusion_kinds():
        raise ValueError(f"{kind!r} is not in rules.checks.bank_net_credit_exclusions")
    if any(t["kind"] == kind for t in row.tags):
        return
    entry = {"kind": kind, "status": status, "evidence": evidence}
    if needs:
        entry["needs"] = needs
    row.tags.append(entry)


def _is_excluded(row: Row) -> bool:
    return any(t["status"] == EXCLUDED for t in row.tags)


def net_account(
    rows: list[Row],
    *,
    declared: Mapping[int, str] | None = None,
) -> NettingResult:
    """Tag one account's chained rows and total its net credits.

    `declared` maps a row index to a kind the borrower confirmed by read-back, for example
    capital he introduced. Rows without a direction (chain failures) count nowhere.
    """
    _tag_patterns(rows)
    _pair_reversals(rows)
    for index, kind in (declared or {}).items():
        tag(rows[index], kind, EXCLUDED, "borrower_confirmed")
    return summarise(rows)


def summarise(rows: list[Row]) -> NettingResult:
    gross = excluded = unresolved = Decimal(0)
    for row in rows:
        if row.direction != CREDIT:
            continue
        gross += row.amount
        if _is_excluded(row):
            excluded += row.amount
        elif any(t["status"] == UNRESOLVED for t in row.tags):
            unresolved += row.amount
    return NettingResult(rows, gross, excluded, unresolved)


def _tag_patterns(rows: list[Row]) -> None:
    for row in rows:
        text = row.narration.upper()
        if row.direction == CREDIT:
            for kind, pattern in _CREDIT_PATTERNS:
                if pattern.search(text):
                    tag(row, kind, EXCLUDED, "narration")
                    break
            if _SELF.search(text) and not _CASH.search(text) and not row.tags:
                tag(row, "own_account_transfer", UNRESOLVED, "narration_claim",
                    needs="traced_debit_in_other_own_account")
        elif row.direction == DEBIT and _DEBIT_SWEEP.search(text):
            tag(row, "fd_mod_sweep", EXCLUDED, "narration")


def _pair_reversals(rows: list[Row]) -> None:
    """Pair a reversal or cheque-return credit with the earlier debit it undoes."""
    used: set[int] = set()
    for row in rows:
        if row.direction != CREDIT or _is_excluded(row):
            continue
        text = row.narration.upper()
        kind = "cheque_return" if _CHEQUE_RETURN.search(text) else (
            "reversal_paired_to_original" if _REVERSAL.search(text) else None)
        if kind is None:
            continue
        original = next(
            (
                d for d in reversed(rows[: rows.index(row)])
                if d.direction == DEBIT and d.amount == row.amount and d.index not in used
                and (not row.ref or not d.ref or d.ref == row.ref)
            ),
            None,
        )
        if original is None:
            tag(row, kind, UNRESOLVED, "narration", needs="original_debit")
            continue
        used.add(original.index)
        tag(row, kind, EXCLUDED, f"paired_with_row_{original.index}")


def pair_own_transfers(accounts: Mapping[str, list[Row]]) -> list[tuple[str, int, str, int]]:
    """Trace own-account transfers across this borrower's accounts.

    A debit in one account proves a credit in another when the amount matches, the credit does
    not post before the debit, and both carry the same bank or network reference. Equal amounts
    on the same day without a shared reference stay unresolved (section 5). Returns the pairs
    as (debit_account, debit_row, credit_account, credit_row).
    """
    pairs = []
    taken: set[tuple[str, int]] = set()
    for debit_acc, debit_rows in accounts.items():
        for d in debit_rows:
            if d.direction != DEBIT or not d.ref:
                continue
            for credit_acc, credit_rows in accounts.items():
                if credit_acc == debit_acc:
                    continue
                match = next(
                    (
                        c for c in credit_rows
                        if c.direction == CREDIT and c.ref == d.ref and c.amount == d.amount
                        and c.date >= d.date and (credit_acc, c.index) not in taken
                    ),
                    None,
                )
                if match is not None:
                    taken.add((credit_acc, match.index))
                    match.tags = [t for t in match.tags if t["kind"] != "own_account_transfer"]
                    tag(match, "own_account_transfer", EXCLUDED, f"traced_debit:{debit_acc}")
                    tag(d, "own_account_transfer", EXCLUDED, f"traced_credit:{credit_acc}")
                    pairs.append((debit_acc, d.index, credit_acc, match.index))
                    break
    return pairs


def flag_unpaired_same_amount(accounts: Mapping[str, Iterable[Row]]) -> None:
    """Mark a credit equal to a same-day debit in another own account as an unresolved transfer.

    Leaves it in net credits: equal amounts on the same day are not proof (section 5).
    """
    accounts = {acc: list(rows) for acc, rows in accounts.items()}
    debits = {
        (acc, d.date, d.amount)
        for acc, rows in accounts.items()
        for d in rows
        if d.direction == DEBIT and not d.tags
    }
    for acc, rows in accounts.items():
        for c in rows:
            if c.direction == CREDIT and not c.tags and any(
                other != acc and (other, c.date, c.amount) in debits for other in accounts
            ):
                tag(c, "own_account_transfer", UNRESOLVED, "same_day_same_amount",
                    needs="shared_reference_or_bank_trace")
