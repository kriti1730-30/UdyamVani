"""Shared helpers for the documents tests. All statements here are SIMULATED."""

import json
from decimal import Decimal
from pathlib import Path

from app.documents.amounts import parse_amount
from app.documents.balance_chain import rows_from_dicts, run_chain

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def chained(items, opening):
    rows, failures = rows_from_dicts(items)
    return run_chain(rows, opening, pre_failures=failures)


def build_rows(opening, txns):
    """Statement rows from (date, narration, signed amount[, ref]) with correct balances."""
    balance = parse_amount(opening)
    out = []
    for t in txns:
        date, narration, amount = t[:3]
        amount = Decimal(amount)
        balance += amount
        row = {"date": date, "narration": narration, "amount": str(abs(amount)), "balance": str(balance)}
        if len(t) > 3 and t[3]:
            row["ref"] = t[3]
        out.append(row)
    return out
