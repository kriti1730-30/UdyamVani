# Documents and business types

Data: data/documents.json and data/business_types.json.

## Order in the ITR stage (locked)

Aadhaar → PAN → one document proving the business type → the bank documents for that type → the 14 general documents → the machine quotation (machine loans only).

## The 14 general documents (locked: the same for every business type)

| # | Document | Notes |
|---|---|---|
| 1 | Aadhaar card | The person applying; masked Aadhaar preferred; we keep the last 4 digits |
| 2 | PAN card | The person applying; for a sole proprietor this is also the business PAN |
| 3 | Previous year ITR acknowledgement | If he never filed, we file this year's ITR with him |
| 4 | Bank statements, last 6 months | Sole proprietor: personal and business accounts (health check); others: the business's current account |
| 5 | Form 26AS | Form 168 from tax year 2026-27 |
| 6 | AIS | TIS comes from the same screen |
| 7 | GST registration certificate | If he has GST; "GST नहीं है" skips 7 and 8 |
| 8 | GST returns: GSTR-1, GSTR-3B | Composition: CMP-08 and GSTR-4. IGST / CGST / SGST read and matched |
| 9 | Sales invoices | Bill book photos with voice captions are fine |
| 10 | Purchase invoices, last 1 year, showing assets | |
| 11 | Balance sheet | Audited or unaudited, signed by a CA or not: all accepted. None: we draft one marked "draft, not audited" |
| 12 | Details of earlier or running business loans | If Q4 is repaid, running or trouble, or EMIs show in the bank statement |
| 13 | Taxpayer Information Summary (TIS) | Done already if it came with AIS |
| 14 | Profit and loss account | A separate document; audited or unaudited; done already if it came with the balance sheet |
| L1 | Machine supplier's quotation | Machine (term) or composite loans: told in advance and collected |

Whose (locked): 1 and 2 are the person's own. 3 to 14 and L1 are the business's own: for a sole proprietor that is the owner himself; for a partnership, LLP or company it is the business's PAN, GSTIN, bank account and records, because its ITR is filed on its own PAN.

How he gets each one (portal steps), its PDF password, what we read from it, what we check, and the "I don't have it" help are in documents.json.

## The four business types

| | Individual / sole proprietorship | Private limited company (incl. OPC) | LLP | Partnership firm |
|---|---|---|---|---|
| Registered with MCA | No | Yes | Yes | No (state Registrar of Firms, optional) |
| PAN | Owner's (P); no separate business PAN | Company's (C) | LLP's (F) | Firm's (F) |
| ITR form (locked) | ITR-4 if presumptive, else ITR-3 | ITR-6 | ITR-5 | ITR-5, or ITR-4 if presumptive |
| Who files (locked) | We file | His choice: his CA, or us with his DSC | Unaudited: we file; audited: his choice | Unaudited: we file; audited: his choice |
| E-verification | Aadhaar OTP / EVC | DSC | EVC; DSC if audited | EVC; DSC if audited |

### Recognising the type: any one document (locked)

These are only for recognising that the business is real and of that type; they are not analysed further.

| Type | Any one of |
|---|---|
| Individual / sole proprietorship | Udyam certificate; GST registration number; shop and establishment licence; business PAN-related records (his PAN, or an ITR showing business income) |
| Private limited company | Certificate of Incorporation (COI); CIN; company PAN, if applicable; MOA and AOA (together) |
| LLP | Certificate of Incorporation (COI); LLP agreement; LLPIN |
| Partnership | Partnership deed; the firm's PAN card; the firm's GST certificate; the firm's registration certificate |

If the document belongs to a different type than he tapped (say a partnership deed after tapping sole proprietorship): show an error that it doesn't match, name the type it belongs to, and offer [हाँ, बदल दीजिए] to switch (locked).

### Bank documents for the type: collected right after (locked)

| Type | Collected | Why |
|---|---|---|
| Individual / sole proprietorship | A second proof of business from: Udyam, GST certificate, shop licence, ITR with business income. His PAN card does not count here. None: help him register on Udyam (free) | RBI KYC: a proprietor gives any two proofs of business |
| Private limited company | COI, company PAN, MOA, AOA, Board resolution to borrow, each director's Aadhaar and PAN | RBI KYC for companies; Mudra form asks MOA and AOA; Companies Act s.179(3)(d) |
| LLP | COI, LLP agreement, LLP's PAN, each designated partner's Aadhaar and PAN | Same pattern; the LLP's PAN files its ITR |
| Partnership | Partnership deed, firm's PAN card, firm's registration certificate (if registered), each partner's Aadhaar and PAN | RBI KYC for firms; registration is optional under the Partnership Act, so an unregistered firm is only told the bank may ask |

Anything he already sent as the type proof is not asked again. The plan (S2) tells him about these in advance.

### One person company is not a sole proprietorship (locked)

| | Sole proprietorship | One person company |
|---|---|---|
| Example | A tailor or a weaver | A one-owner business set up as a company |
| Registration | Not with MCA | Incorporated with MCA; CIN carries "OPC" |
| Legal identity | Owner and business are the same | A separate company |
| PAN | Owner's (P) | Company's (C) |
| ITR | ITR-3 / ITR-4 | ITR-6 |
| Accounts | Books and audit only above the limits | Books and audit every year |
| Later | Can switch to a company form as it grows | Already a company |

In the flow, OPC is under "Private limited company". If he says "one person company" while choosing, play `bt_opc_note`.

## GST tax heads and the profit and loss account

- Within the same state, a sale carries CGST + SGST (UTGST in a union territory). To another state, IGST. Some goods also carry a cess.
- GSTR-3B by tax head (integrated, central, state/UT, cess): Table 3.1 tax on outward supplies, Table 4 eligible input tax credit, Table 6.1 tax paid. GSTR-1: invoice-level sales with the tax split.
- We read from D8: taxable value and IGST / CGST / SGST / cess per period; ITC by head; cash paid by head; B2B and B2C values. Composition: turnover and tax from CMP-08, annual turnover from GSTR-4 (no ITC; bill of supply).
- We check: every period filed (missing → guide him to file with his GST practitioner); GSTR-1 vs GSTR-3B; GST turnover vs ITR turnover vs P&L revenue vs bank credits (10% tolerance); IGST present means inter-state sales.
- D14 profit and loss account: revenue, purchases, expenses, depreciation, interest, net profit, tax. Revenue is matched with GST and bank; net profit with ITR income. Banks ask for financials of the last 2 years (some 3) and a projected P&L for term loans.
- Public sector banks' new credit assessment model reads GST data, bank statements and ITRs digitally, so mismatches between them are what stall a file.

## Told in advance only (not collected)

From the Mudra form and bank checklists: 2 photos of the proprietor / partners / directors; from ₹2 lakh, a projected balance sheet (1 year for working capital, the loan period for a term loan); sales this financial year till the application; a project report for a new project; an asset and liability statement.
