"""Write small SIMULATED bank-statement PDFs for the forensics tests. Never a real statement.

Produces plain, uncompressed PDFs with Helvetica text, optional extra font, hidden white text,
white cover-up rectangles, and an incremental update that rewrites one page (an edit).
"""

from __future__ import annotations

import re


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _page_stream(lines, *, font="F1", hidden=None, cover=None) -> bytes:
    parts = ["BT", f"/{font} 9 Tf", "0 g"]
    y = 800
    for line in lines:
        parts.append(f"1 0 0 1 40 {y} Tm ({_esc(line)}) Tj")
        y -= 14
    parts.append("ET")
    if hidden:
        parts += ["BT", f"/{font} 9 Tf", "1 1 1 rg", f"1 0 0 1 300 {y - 20} Tm ({_esc(hidden)}) Tj", "ET"]
    if cover:
        x, cy, w, h = cover
        parts += ["q", "1 g", f"{x} {cy} {w} {h} re f", "Q"]
    return "\n".join(parts).encode("latin-1")


def make_pdf(
    pages: list[list[str]],
    *,
    producer: str = "SIMULATED Bank Statement Engine",
    creator: str = "SIMULATED Core Banking",
    created: str = "D:20261102101500+05'30'",
    modified: str | None = None,
    hidden_text: dict[int, str] | None = None,
    cover_rect: dict[int, tuple[int, int, int, int]] | None = None,
    font_on_page: dict[int, str] | None = None,
) -> bytes:
    hidden_text = hidden_text or {}
    cover_rect = cover_rect or {}
    font_on_page = font_on_page or {}
    objs: dict[int, bytes] = {}
    n_pages = len(pages)
    # 1 catalog, 2 pages, 3 F1 font, 4 F2 font, 5 info, then (page, content) pairs
    page_ids = [6 + 2 * i for i in range(n_pages)]
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = ("<< /Type /Pages /Kids [" + " ".join(f"{p} 0 R" for p in page_ids) + f"] /Count {n_pages} >>").encode()
    objs[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    objs[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"
    info = f"<< /Producer ({producer}) /Creator ({creator}) /CreationDate ({created})"
    if modified:
        info += f" /ModDate ({modified})"
    objs[5] = (info + " >>").encode()
    for i, lines in enumerate(pages):
        pid, cid = page_ids[i], page_ids[i] + 1
        font = font_on_page.get(i, "F1")
        objs[pid] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /{font} {3 if font == 'F1' else 4} 0 R >> >> /Contents {cid} 0 R >>"
        ).encode()
        stream = _page_stream(lines, font=font, hidden=hidden_text.get(i), cover=cover_rect.get(i))
        objs[cid] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
    return _serialise(objs, info_id=5)


def _serialise(objs: dict[int, bytes], info_id: int) -> bytes:
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for num in sorted(objs):
        offsets[num] = len(out)
        out += b"%d 0 obj\n" % num + objs[num] + b"\nendobj\n"
    size = max(objs) + 1
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % size
    for num in range(1, size):
        out += b"%010d 00000 n \n" % offsets[num] if num in offsets else b"0000000000 65535 f \n"
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, info_id, xref)
    return bytes(out)


def edit_page(pdf: bytes, page_index: int, new_lines: list[str], *, font: str = "F2",
              modified: str = "D:20261120183000+05'30'",
              producer: str = "SIMULATED PDF Editor") -> bytes:
    """Append an incremental update that replaces one page's content, as editors do."""
    size = int(re.findall(rb"/Size (\d+)", pdf)[-1])
    prev_xref = int(re.findall(rb"startxref\n(\d+)", pdf)[-1])
    content_id = 6 + 2 * page_index + 1
    page_id = content_id - 1
    stream = _page_stream(new_lines, font=font)
    new = {
        content_id: b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        page_id: (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /{font} {3 if font == 'F1' else 4} 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode(),
        size: f"<< /Producer ({producer}) /CreationDate (D:20261102101500+05'30') /ModDate ({modified}) >>".encode(),
    }
    out = bytearray(pdf)
    offsets = {}
    for num in sorted(new):
        offsets[num] = len(out)
        out += b"%d 0 obj\n" % num + new[num] + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n"
    for num in sorted(new):
        out += b"%d 1\n%010d 00000 n \n" % (num, offsets[num])
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R /Prev %d >>\nstartxref\n%d\n%%%%EOF\n" % (
        size + 1, size, prev_xref, xref)
    return bytes(out)


def statement_pages(rows: list[dict], *, opening: str, closing: str, per_page: int = 12,
                    holder: str = "SIMULATED HOLDER", account: str = "SIM-XXXX-0001",
                    period: str = "01-05-2026 to 31-10-2026", page_numbers: bool = True,
                    summary: dict | None = None) -> list[list[str]]:
    """Statement text lines in the generic layout read by app.documents.statement_text."""
    chunks = [rows[i:i + per_page] for i in range(0, len(rows), per_page)] or [[]]
    pages = []
    for n, chunk in enumerate(chunks, start=1):
        lines = ["SIMULATED BANK - ACCOUNT STATEMENT (TEST FIXTURE)",
                 f"Account Holder: {holder}", f"Account No: {account}", f"Statement Period: {period}"]
        if n == 1:
            lines.append(f"Opening Balance: {opening}")
        lines.append("Date Narration Ref Amount Balance")
        for r in chunk:
            d = "-".join(reversed(r["date"].split("-")))
            lines.append(f"{d} {r['narration']} {r.get('ref') or '-'} {r['amount']} {r['balance']}")
        if n == len(chunks):
            if summary:
                lines.append(f"Total Credits: {summary['credits']}")
                lines.append(f"Total Debits: {summary['debits']}")
            lines.append(f"Closing Balance: {closing}")
        if page_numbers:
            lines.append(f"Page {n} of {len(chunks)}")
        pages.append(lines)
    return pages
