"""Read bank-statement rows and header fields from a PDF's text layer.

Generic layout: one line per entry, "DD-MM-YYYY <narration> <ref or -> <amount> <balance>[ Dr|Cr]",
plus labelled header and summary lines. Bank-specific layouts plug in as further readers with
the same output. Amounts are kept as text; the balance chain parses and checks them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

_MONEY = r"\(?-?[\d,]+\.\d{2}\)?"
_ROW = re.compile(
    rf"^(?P<date>\d{{2}}[-/]\d{{2}}[-/]\d{{4}})\s+(?P<narration>.+?)\s+(?P<ref>\S+)\s+"
    rf"(?P<amount>{_MONEY})\s+(?P<balance>{_MONEY}(?:\s?(?:Dr|Cr|DR|CR))?)$"
)
_FIELDS = {
    "account_holder": re.compile(r"^Account Holder\s*:\s*(.+)$", re.I),
    "account_identifier": re.compile(r"^Account No\.?\s*:\s*(.+)$", re.I),
    "opening": re.compile(rf"^Opening Balance\s*:\s*({_MONEY}(?:\s?(?:Dr|Cr))?)$", re.I),
    "closing": re.compile(rf"^Closing Balance\s*:\s*({_MONEY}(?:\s?(?:Dr|Cr))?)$", re.I),
    "credits": re.compile(rf"^Total Credits\s*:\s*({_MONEY})$", re.I),
    "debits": re.compile(rf"^Total Debits\s*:\s*({_MONEY})$", re.I),
    "sanctioned_limit": re.compile(rf"^(?:Sanctioned )?Limit\s*:\s*({_MONEY})$", re.I),
    "drawing_power": re.compile(rf"^(?:Drawing Power|DP)\s*:\s*({_MONEY})$", re.I),
}
_PERIOD = re.compile(r"^Statement Period\s*:\s*(\d{2}[-/]\d{2}[-/]\d{4})\s+to\s+(\d{2}[-/]\d{2}[-/]\d{4})$", re.I)
PAGE_OF = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b", re.I)


def _iso(dmy: str) -> date:
    d, m, y = re.split(r"[-/]", dmy)
    return date(int(y), int(m), int(d))


@dataclass
class StatementText:
    header: dict[str, str] = field(default_factory=dict)
    rows: list[dict] = field(default_factory=list)
    period_from: date | None = None
    period_to: date | None = None
    page_numbers: list[tuple[int, int, int]] = field(default_factory=list)  # (pdf page, x, y)

    @property
    def summary(self) -> dict[str, str]:
        return {k: self.header[k] for k in ("opening", "credits", "debits", "closing") if k in self.header}


def read(page_texts: list[str]) -> StatementText:
    out = StatementText()
    for page_index, text in enumerate(page_texts):
        for raw in text.splitlines():
            line = raw.strip()
            m = _ROW.match(line)
            if m:
                ref = m["ref"]
                out.rows.append({
                    "date": _iso(m["date"]).isoformat(),
                    "narration": m["narration"],
                    "ref": None if ref == "-" else ref,
                    "amount": m["amount"],
                    "balance": m["balance"],
                    "page": page_index + 1,
                })
                continue
            p = _PERIOD.match(line)
            if p:
                out.period_from, out.period_to = _iso(p[1]), _iso(p[2])
                continue
            for key, pattern in _FIELDS.items():
                f = pattern.match(line)
                if f and key not in out.header:
                    out.header[key] = f[1].strip()
            for x, y in PAGE_OF.findall(line):
                out.page_numbers.append((page_index + 1, int(x), int(y)))
    return out
