# ITR filing

Kriti's decision (locked): we file through the Income Tax Department's Type 2 e-Return Intermediary (ERI) API. Real access needs registration as an ERI (undertaking, bank guarantee, audit report) and the Registrar's approval, so the prototype simulates the same steps. The prototype works for all four business types.

## Which form

| Type | Form (locked) | Inside the type |
|---|---|---|
| Sole proprietorship | ITR-4 or ITR-3 | `itr_books_ask`: no books and eligible for presumptive (resident individual, total income up to ₹50 lakh, turnover within s.44AD: ₹2 crore, or ₹3 crore if cash receipts within 5%) → ITR-4; otherwise ITR-3 |
| Private limited company (incl. OPC) | ITR-6 | |
| LLP | ITR-5 | No presumptive for LLPs |
| Partnership | ITR-5, or ITR-4 if presumptive | Same question as the proprietor |

## Who files (locked)

| Type | Who files |
|---|---|
| Sole proprietorship | We file |
| Partnership or LLP, unaudited | We file |
| Partnership or LLP, audited (from D11, or turnover over the audit limit) | His choice: his CA files, or we file with his DSC (`itr_filer_choice`) |
| Company | His choice: his CA files, or we file with his DSC (`itr_filer_choice`) |

- His CA files: `itr_ca_files`; we send him the checklist and our checks as a PDF for his CA, and ask for the acknowledgement afterwards. The loan path continues.
- No DSC yet: `itr_dsc_needed`; W_DSC_NEEDED (inform); we file once he has one.

## Login and registration (locked: he registers himself)

`itr_login_check` asks whether he has an income tax portal account. If not:

- Individual: `itr_register_guide`, his own registration step by step on incometax.gov.in: Register → Register as a Taxpayer → PAN → Validate → Basic Details (name, date of birth, gender, residential status as on the PAN) → Contact Details (mobile, email, address) → two OTPs (mobile and email) → Confirm → set password (8-14 characters with upper and lower case, a number and a special character) → Register. Slow mode: one step per voice note.
- Firm, LLP or company: `itr_register_entity`; their registration differs; done with their CA.
- We never register him through the API and never see his password.

## The real Type 2 flow and the simulation

| Real API step | What it does | Simulation |
|---|---|---|
| Login | The ERI creates a session with its own ERI user id and password | `sim.login()` |
| Add client | ERI sends PAN + date of birth / incorporation; a request goes to the taxpayer's registered mobile and email; he approves on the portal under "Verify service request" within 7 days | `sim.add_client(pan, dob)` → `PENDING`; the /sim/filing page shows the request with Approve; expires after 7 days. If he isn't registered yet, the simulation answers `NOT_REGISTERED` and the flow goes back to the registration guide |
| Prefill | Fetch prefill data after consent | `sim.get_prefill(pan, year)` built from his papers |
| Validate and submit | Validate the return JSON; submit | `sim.validate(json)` → errors; `sim.submit(json)` → acknowledgement number and date |
| e-Verify | The client verifies | `sim.everify(ack, method)`: Aadhaar OTP shown on /sim/filing; DSC path for companies and audited entities |
| Acknowledgement | Download after e-verification | `sim.acknowledgement(ack)` → PDF stamped "SIMULATED - not a real filing" |

Simulation pages: title "Filing simulation", plain design, no government names, emblems, colours or layout. Never accept real portal passwords. His consent tap (`itr_consent_ask`) is logged before `add_client`.

## Preparing the return

- ITR-4: gross turnover split into digital and other receipts (bank + invoices + GST); presumptive income at 6% of digital and 8% of other receipts (he may declare more); GSTIN and GST turnover; other income from AIS; TDS/TCS from 26AS; financial particulars (capital, loans, debtors, creditors, stock, cash and bank) from D11 or the draft and his answers.
- ITR-3 / ITR-5: P&L and balance sheet schedules from D11 and D14 (or the drafts), GST turnover, TDS, AIS items.
- ITR-6: from the company's financial statements; tax from his CA (not computed in the prototype).
- Before the read-back: every 26AS entry included (W_TDS_NOT_CLAIMED); every AIS/TIS item included or explained (W_AIS_UNREPORTED); GST, ITR, P&L and bank turnover within 10% (W_TURNOVER_MISMATCH).
- Indicative tax (label "estimate, a CA confirms"): individual new regime FY 2025-26 slabs in rules.json with the ₹60,000 rebate up to ₹12 lakh and 4% cess; firm and LLP 30% plus 4% cess.

## Rules and dates to tell him

- FY 2025-26 can still be filed late (belated) until 31 Dec 2026. Late fee: ₹1,000 if income up to ₹5 lakh, ₹5,000 above; none if he was not required to file.
- An updated return (ITR-U) cannot be filed when no extra tax is due.
- E-verify within 30 days; late counts as filed late; never verified counts as not filed.
- Presumptive lock-out: declaring less in any of the next 5 years removes the scheme for 5 years.
- A PAN not linked to Aadhaar is inoperative: refunds held, higher TDS.
- From tax year 2026-27 the Income-tax Act, 2025 applies (Form 168, s.58). Keep these as data.

## After filing

Send the acknowledgement PDF (next year's D3), schedule next year's reminder, then the deletion rules apply.
