# Analysis

## The problem

Identity proof is not what stops a small borrower. Loan applications stall on missing or messy business documents (ITR, bills, bank-verifiable statements, audited reports, quotations) and on the owner's credit and banking history. JanSamarth already lists the schemes and takes the application; it does not get the owner's papers ready before the bank asks, file the ITR he never filed, or tell him early where and why his loan will stall. That is UdyamVani's niche. We work with the banks' process, not against it.

## Who it is for

- First-time borrowers running small businesses in small towns and villages: tailors, weavers, saree and utensil shops. Loans below ₹25 lakh are the main segment.
- Persona: Dada ji, an elderly tailor with a passbook, cash, some UPI and no ITR.
- Three age groups must find it easy: young, middle-aged and elderly (talking modes).
- Four business types: individual / sole proprietorship, private limited company (including one person company), LLP, partnership. A one person company is not a sole proprietorship.
- Six languages: Hindi, English, Gujarati, Marathi, Tamil, Telugu, with mixed speech understood.

## Scope (locked)

| We do | We don't |
|---|---|
| File his ITR (Type 2 e-Return Intermediary API; simulated in the prototype); for companies and audited firms, at their choice | Fix banking history: he repays and waits about 6 months, and we remind him |
| Tell him in advance which documents the loan needs, and collect them one by one with spoken steps | Provide services for other failure reasons: we tell him why, where, and who handles it |
| Help him make a document he doesn't have (the ITR we file for him) | Register him on government portals (he registers himself with our steps), audit or stamp accounts |
| Route him to the right loan by the purpose: Mudra, other JanSamarth business loans above ₹20 lakh, Kisan Credit Card for crops | Ask for money or passwords, or share his papers |
| Warn and remind: why it is failing, where, what to do | |

Stall rule (locked): stalled on financial documents, we help. Rejected for poor banking history, he waits about 6 months and repays the loans. Any other reason, we only inform.

Trust (locked): greeting first, then "हम आपसे कभी पैसे नहीं माँगेंगे" (we will never ask you for money) at the start of the conversation. We never ask for passwords and never share his papers. We delete his data 7 days after he tells us the loan was approved, after 90 days of silence, or whenever he asks.

## The numbers

| Fact | Number | Source |
|---|---|---|
| Enterprises registered on Udyam and Udyam Assist (June 2026) | 8.7 crore | PIB |
| Registered MSMEs that have ever had formal credit (July 2026) | 41% (~3.6 crore); ~5.1 crore never have | SIDBI, citing MSME Pulse |
| MSME credit gap | ~₹30 lakh crore, ~24% of finance demand | SIDBI with Crisil, May 2025 |
| Mudra loans a year | ~5 crore (52 crore cumulative in April 2025 to over 57 crore in March 2026) | PIB, SBI report |
| FY25 share by count | Shishu 51.7%, Kishor 44.7%, rest Tarun | SBI report |
| Loans to first-time entrepreneurs | ~21% of loan accounts (FY 2024-25) | PIB |
| Average Mudra ticket (FY25) | ₹1.02 lakh | SBI report |
| First-timers a year in the ₹50,000-₹20 lakh band | ~50 lakh (our estimate) | |
| JanSamarth (1 June 2026) | 54.10 lakh applications processed, 49.55 lakh digital approvals, 269 lenders, 16 schemes, 8 languages | PIB |
| A 2025 field study of 57 micro-entrepreneurs | 6 got loans, 10 rejected, 33 stalled with no answer, 7 pending (not representative) | IFMR LEAD |
| Public sector bank Mudra rates (2026) | 9.5%-12% | IIFL |
| Moneylender / agent | 24-36% a year / 10-15% fee | our Activity 1 |
| Households with a smartphone (2025) | 85.5% | NSO telecom survey |
| Public sector banks' new MSME credit assessment model | Uses GST data, bank statement analysis and ITR verification; over 3 lakh applications worth over ₹52,300 crore sanctioned April-December 2025 | News on AIR |

"70-80% of MSMEs" has no source in our work; use 59% of registered enterprises with no formal credit.

## Impact we submitted (targets for the pilot)

- Reach: 50,000 owners in year 1 in two Hindi-speaking states, 5 lakh by year 3; ~3 lakh loan-ready, ~2 lakh ITRs filed, ~1 lakh on a 6-month countdown, ~1 lakh new loans worth ~₹1,000 crore in year 3.
- North star: 60% of users loan-ready within 30 days. 1 in 3 loan-ready users get a loan within 60 days; 95% of filings e-verified within 30 days; every stall gets a why-where-fix message within 48 hours; 40% of waiting users re-apply; 90% of answers confirmed at the first read-back; 12 reminders cost under ₹2 a user.
- Main risk: drop-off at steps only he can do (portal login and registration, approving our request within 7 days, e-verifying). Limit: we fix documents, not credit decisions.

## Decision log (Kriti)

| When | Decision |
|---|---|
| 4 Nov | Core problem is documents and credit history, not ID. 6-month health check of personal and business bank statements. Loans below ₹25 lakh, first-timers. Tell him in advance. Bills by photo and voice on WhatsApp. Delete personal data once used, no third-party sharing. Dada ji the tailor. |
| 23 Nov | Easy for 3 major age groups. Handle edge cases. |
| 27 Nov morning | Monthly reminders and stage-change messages on WhatsApp; he is taken to our site; reimagine JanSamarth's paperwork; "don't have" means we help make it; voice first on WhatsApp. |
| 27 Nov, 18:10 | Narrow scope: ITR via Type 2 API, documents in advance, warnings and reminders. The stall rule. The four questions. The 13 documents from Aadhaar and PAN. ITR forms per type. |
| 27 Nov, 18:47 | Proof of business type: any one document from each type's list. |
| 28 Nov morning | One person company is not a sole proprietorship. GST tax heads and the P&L account for loans. |
| 28 Nov, 11:52 | The 13 documents are general, the same for every type. Business type is a tap at the start; the proof comes in the ITR stage after Aadhaar and PAN. Unaudited balance sheets (CA-signed or not) are accepted. Keep the AOA. Prototype works for all four types; proprietors and unaudited firms: we file; companies and audited firms: their choice (their CA, or us with a DSC). Trust line at the start after the greeting. |
| 28 Nov, 12:22 | Business type is the fifth question. Collect MOA and AOA from every company. Proof documents are the business's own and only for recognition; one per type is enough to identify; the bank's second proof / full set is collected right there in the ITR stage. Business PAN records: his PAN or an ITR with business income. Wrong-type document: show an error and offer to switch. P&L is a separate 14th document. Route by purpose, not just Mudra (crop loans to Kisan Credit Card). Machine quotation: told in advance and collected. Running loans asked in Q4 and checked against bank EMIs. Partners'/directors' KYC and Board resolution: told in advance and collected. First-time filers register themselves with our steps (no automated registration). Missing GST returns: guide him to file with his GST practitioner. Delete 7 days after the loan is approved or after 90 days of silence. Languages: Hindi, English, Gujarati, Marathi, Tamil, Telugu. Fixed 20-day line. Name: UdyamVani. Browser version of the chat as the live link. |

## Research facts this design rests on

- Income-tax Act, 1961 (copy shared, ~2017-18 text): s.139(1) companies and firms file every year; s.2(23) firm includes LLP; s.44AA books; s.44AB tax audit; s.44AD presumptive (8%, 6% digital; not for LLPs; 5-year lock-out). From tax year 2026-27 the Income-tax Act, 2025 applies (Form 168 replaces 26AS; presumptive moves to s.58).
- Companies Act, 2013 (copy shared, 2016-17 text): s.7(1)(a) memorandum and articles filed at incorporation; s.17 copies to members; s.128 books; s.2(40), s.129 financial statements; s.137 filing; s.139, s.143 audit; s.179(3)(d) Board borrows by resolution; s.399 inspection of Registrar records.
- e-Return Intermediary: Type 2 builds on the department's API (login, add client, prefill, validate and submit, e-verify, acknowledgement); the taxpayer approves the add-client request on the portal within 7 days; registration as an ERI needs an undertaking, a bank guarantee, an audit report and the Registrar's approval.
- Taxpayer registration on the e-filing portal: Register > Register as a Taxpayer > PAN > Validate > Basic Details > Contact Details > two OTPs > Confirm > Set Password > Register (individuals; companies have a separate process).
- Mudra form (PNB): 6 months' statement; from ₹2 lakh, last 2 years' balance sheets with ITR and a projected balance sheet; current-year sales; project report; machinery supplier and cost; MOA and AOA or partnership deed; asset and liability statement; photos; existing facilities.
- RBI KYC Directions, 2025: proprietor, any two proofs of business; firm, registration certificate + deed + PAN; company, COI + MOA and AOA + PAN + Board resolution.
- GST: CGST + SGST within the state, IGST across states; GSTR-3B tables 3.1, 4, 6.1 by tax head; composition taxpayers file CMP-08 and GSTR-4.
- Kisan Credit Card: crop production and allied working capital; one-page form at banks; PM-KISAN portal and Common Service Centres help.
