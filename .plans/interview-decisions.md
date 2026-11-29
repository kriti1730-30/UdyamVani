# UdyamVani — Interview decisions (Rounds 1–5, 29 Nov 2026)

Source of truth for the answers given in the planning interview. The interview agent hit its quota before it finished writing these into the spec, so this file hands them over.

How to apply:
- Later rounds override earlier ones where they conflict. The Round 5 addendum overrides everything about scope ("No Phase 2").
- Where an answer says "Option 1, plus", apply the quoted Option 1 text AND the additions under it.
- Round 1 Question 1 is not in this file. Keep whatever the repo already says for it.
- If two decisions conflict or something is missing, list it and ask. Do not invent rules.

---

## Round 1

### R1 Q2 — 2-year financials vs first-time filers (≥₹2 lakh)

Answer (write-in):
```
For first-time filers with a loan ≥ ₹2L:
- Don't block on two_years_present. Make it an INFORM: "Your bank may ask for a second year. We've prepared a projected sheet for that."
- Readiness = FY 2025-26 ITR (belated, file by 31 Dec 2026) + FY 2025-26 P&L and balance sheet + 1-year projected balance sheet/P&L (loan tenure if it's a term loan) + current-FY sales to date from D4.
- D11 is "as on 31 Mar 2026". Build it from the Apr 2025–Mar 2026 bank statement collected in S5, not from D4.
- Before drafting D11, ask 4 voice questions as on 31 Mar 2026: cash in hand, stock value, money customers owe you / you owe suppliers, existing loans. Treat capital as the balancing figure; don't ask for it.
- Reuse the same answers for the ITR-4 financial particulars so the user is only asked once.
```

### R1 Q3 — Period & GST mismatch in W_TURNOVER_MISMATCH

Answer (write-in, combines options 1 and 2):
```
Use two separate windows, never mix them.
1. FY window (FY 2025-26): ITR, P&L, GSTR-3B Apr 2025–Mar 2026, and a full Apr 2025–Mar 2026 bank statement asked for in S5, separate from D4.
2. Current window (D4, May–Oct 2026): compare only with return periods that sit fully inside D4 and whose due date has passed. For QRMP that means whole quarters only (Jul–Sep 2026). Never split a quarter.

GST side: Table 3.1 (a)+(b)+(c)+(e) taxable value plus the tax on them. Leave out 3.1(d) (inward reverse charge).
Bank side: credits minus loan disbursals, own-account transfers, refunds/reversals and capital introduced.

W_TURNOVER_MISMATCH:
- net credits > GST turnover by more than 25% -> WARN (possible under-reported turnover)
- net credits < 50% of GST turnover -> INFORM ("banks look at what goes through your account, deposit cash sales")
- anything in between -> no flag
Keep the thresholds in config.

W_GST_RETURNS_MISSING fires only after the due date: monthly 3B on the 20th of the next month; QRMP 3B on the 22nd/24th after the quarter (by state); composition CMP-08 on the 18th after the quarter, GSTR-4 by 30 Apr. For composition filers compare against CMP-08 turnover, not 3B. If not GST-registered, skip both checks.
```

### R1 Q4 — Portal ordering, Aadhaar-OTP trap, sub-₹2L ITRs

Option 1 text: "Move itr_login_check (and self-registration guide if needed) right before D5/D6, add a bank-account EVC / postal ITR-V fallback for users without Aadhaar-linked mobile, and make D5/D6/D11/D14/ITR optional (inform, not forced) for sub-₹2L sole proprietors below the ₹4L tax exemption limit."

Answer:
```
Option 1, plus:
- The sub-₹2L skip rule uses total income before the 87A rebate. Filing is optional only if income ≤ ₹4L (new regime) / ₹2.5L (old regime) AND none of these apply: turnover > ₹60L, TDS+TCS > ₹25k, current-account deposits > ₹1 cr, savings deposits ≥ ₹50L. Otherwise it stays mandatory.
- When optional, still show filing as "recommended": it starts the ITR history their next, bigger loan will need.
- E-verify order: Aadhaar OTP → bank-account EVC (pre-validated) → net banking → signed ITR-V by speed post to CPC Bengaluru. Tell the user the 30-day clock starts at upload.
```

---

## Round 2

### R2 Q1 — ITR-4 & tax calculation

Option 1 text: "Enforce ITR-4 exclusions (auto-switch to ITR-3/5 if commission/agency income, capital gains in AIS, >1 house, or >₹50L income), count 6% only on digital receipts (never cash deposited later), and include s.87A marginal relief (>₹12L) + s.234A/B/C interest in the indicative tax estimate."

Answer:
```
Option 1, plus these corrections:
ITR form selection:
- ITR-4 only if ALL true: resident (not NRI/RNOR); individual, HUF or firm (not LLP); total income ≤ ₹50L; income under 44AD/44ADA/44AE; at most 2 house properties (AY 2026-27 rule, not 1); no capital gains except 112A LTCG ≤ ₹1.25L; agricultural income ≤ ₹5,000; no foreign assets, no director/unlisted shares, no brought-forward losses.
- Commission/brokerage/agency income can't use 44AD -> ITR-3 (individual) / ITR-5 (firm), flag for CA.
- Specified professionals under 44AA(1) use 44ADA at 50% and stay on ITR-4. Don't push them to ITR-3.
Presumptive income:
- 6% only on receipts by account-payee cheque/draft, NEFT/IMPS/RTGS/UPI or other electronic mode received by the 139(1) due date (31 Aug 2026 for FY 25-26 ITR-4). Everything else is 8%, including cash sales later deposited ("BY CASH"/CDM credits).
Tax:
- Belated filers with business income: new regime only (Form 10-IEA can't be filed after the due date). Ask only if they filed 10-IEA in an earlier year.
- Individuals: new-regime slabs -> 87A rebate up to ₹60,000 if income ≤ ₹12L -> marginal relief above ₹12L (tax capped at income − ₹12L, runs out around ₹12.7L) -> 4% cess. Resident individuals only.
- Firms: flat 30% + 4% cess, no 87A, no slabs, no deduction for partner salary/interest under 44AD.
- 234A: 1%/month or part on unpaid tax from due date to filing. 234B: 1%/month from 1 Apr if advance tax < 90%. 234C for 44AD: 1% for one month on shortfall vs 100% by 15 Mar. Advance tax only applies if tax ≥ ₹10,000.
- 234F: ₹5,000; ₹1,000 if total income ≤ ₹5L; nil if not required to file. Show this before filing — a belated return can't be submitted until it's paid.
- Label the output "estimate"; the portal's computed figure is final.
- Key rules.json by tax year. FY 2026-27 starts the Income-tax Act 2025 (new forms, new section numbers).
```

### R2 Q2 — Banks, trade names, CC/OD & passbooks

Option 1 text: "Allow trade-name matching on current accounts/bills when linked via Udyam/GST/Shop Licence, detect CC/OD accounts (negative/Dr balances + monthly interest debits counted as running loan in Q4/D12 check, not zero-balance/bounce), and accept multi-photo passbooks (requiring cover page + sequential pages with continuous running balance)."

Answer:
```
Option 1, plus:
Name matching:
- Build the link from documents: Aadhaar/PAN name = GST legal name -> GST trade name / Udyam enterprise name / Shop licence -> bank account title. Match on GSTIN/Udyam number where printed.
- Accept titles like "SHYAM LAL PROP SHYAM TAILORS"; normalise spacing, initials and Hindi/English spellings.
- Trade-name account with nothing linking it to the owner -> WARN and ask for GST/Udyam certificate.
CC/OD:
- Detect from Dr balances + monthly "INT" debits + limit/DP in header; ask the limit by voice if missing.
- Don't flag a negative balance. Flag RBI "out of order" signals: over limit/DP continuously (WARN at 30+ days = SMA-1, block at 60+ = SMA-2), no credits for 90 days, or credits in any 90-day window < interest debited.
- Count the sanctioned limit (not the balance) as an existing running loan in Q4/D12.
Passbooks:
- Accept multi-photo: first page (name, account no., branch) + pages covering the D4 window, running balance continuous across pages.
- If any line inside the window is a compressed/summary entry -> can't analyse -> ask for branch-printed statement.
- Passbook is for our analysis only. Tell the user the bank will want a bank-issued 6-month statement, and offer to fetch it via Account Aggregator with their consent.
```

### R2 Q3 — Data model & WhatsApp flow edge cases

Option 1 text: "Store child document_files rows per document code (supporting multi-account D4, 12+ D8 PDFs, FY25-26 vs 6-mo D4, and D9/D10 bursts); buffer burst photos+voice notes for ~15-30s (or until 'Sent all') before running 1 grouped read-back; and if business_type switches at D7, mark prior personal D3-D6 as superseded and re-collect for the entity PAN."

Answer (overrides the "mark superseded" part):
```
Option 1, plus:
Data model:
- documents(code, owner_type person|entity, owner_id, period_from, period_to, status)
  -> document_files(document_id, account_id, page_no, sha256, wa_media_id, source whatsapp|aa|portal, received_at, superseded_by).
- D4 = one document per bank account per window, so FY25-26 and the current 6 months sit side by side.
WhatsApp bursts:
- Download media the moment its webhook arrives (URLs expire in 5 min), then add it to the open batch.
- Idempotency on message id; order by message timestamp; drop exact duplicates by sha256.
- Close the batch after ~20s of silence (timer resets on each item) or on a "Sent all / हो गया" button.
- Transcribe voice notes first and use them as the batch caption ("ye March ke bill hain").
- One grouped read-back: "Got 6 bills: 4 readable, 2 blurry (#3, #5) — resend those?" No per-photo confirmations.
Entity:
- Ask GSTIN or Udyam number at S1/D2; read PAN 4th char (P individual, F firm/LLP, C company, H HUF) and set business_type there.
- If it still switches at D7: don't supersede D3-D6. Re-tag them as the partner's personal docs (banks still need partner KYC and often their ITRs), then collect the firm's own: firm PAN, partnership deed, firm 26AS/AIS, firm ITR (ITR-4 if 44AD and not LLP, else ITR-5).
```

### R2 Q4 — WAIT exit, monthly check-ins, partner/proxy blockers

Option 1 text: "At month 6 (wait_done), run a full S4 recheck (covering fresh D4, any new running loans/bounces, and overdue GST returns/new FY shifts); send bank_share_monthly during WAIT only when W_LOW_BANK_USE is open; and allow passport/OCI as KYC fallback for NRI partners plus an explicit 'Are you the owner/authorized partner or helping someone?' check at S3A."

Answer:
```
Option 1, plus:
WAIT exit (wait_done):
- Fresh D4 must be a full 6 months starting after the last bounce (banks ask for the last 6 months' statement).
- Full S4 recheck: new EMIs/running loans, CC/OD out-of-order status, GST returns now due, FY shift. FY 2026-27 ITR (due 31 Aug 2027) is the second year that clears two_years_present for first-time filers — schedule it. Use tax-year-versioned rules (Income-tax Act 2025 from FY 26-27).
Check-ins:
- Anything sent >24h after the user's last message must be an approved utility template; collect opt-in at WAIT entry.
- bank_share_monthly only while W_LOW_BANK_USE is open. W_BOUNCES-only users get a countdown nudge at month 3 and 6, not monthly asks.
NRI partner:
- KYC: passport (+ OCI card if foreign citizen) + overseas address proof; Aadhaar optional. Check PAN shows "operative" (NRIs exempt from PAN-Aadhaar linking once status is updated to non-resident).
- CA flag: NRI capital in the firm is fine on non-repatriation basis; repatriation basis needs RBI approval.
- Firm ITR is verified by the managing partner (or another adult partner), so an NRI partner doesn't block filing.
Proxy (S3A: "Are you the owner/authorised partner, or helping someone?"):
- Helper mode: helper can upload docs and answer questions.
- Consent steps go to the owner's own phone: ERI client-add OTP, Aadhaar OTP/EVC e-verification, AA consent, data-use consent. Log who did each step.
- Owner's ITR can only be verified by someone else holding a power of attorney when the owner is abroad or unable to verify — never by a manager just because he's chatting.
- Build owner-consent capture + logs now; DPDP notice/consent duties apply from 13 May 2027.
```

---

## Round 3

### R3 Q1 — Identity binding & /s/{token} access

Option 1 text: "Keep WhatsApp as the primary entry (no mandatory email or separate portal password); require mobile-only verification (WhatsApp wa_id match or 6-digit OTP to owner's Aadhaar/ITR-linked mobile when wa_id differs, e.g. helper mode) plus an expiring OTP-gated /s/{token} link for final loan-handoff approval, with email strictly optional."

Answer (overrides "email strictly optional" and the Aadhaar-linked OTP):
```
Option 1, with these changes:
Identity:
- WhatsApp wa_id is the login. No UdyamVani password; email not required for UdyamVani itself.
- Strong identity = OTPs we already need from government/bank: ERI add-client OTP (e-filing registered mobile + email) and Account Aggregator consent (bank-registered mobile). Don't build our own "Aadhaar-linked mobile" OTP — we can't know that number.
- Email for e-filing: first check the Google account already on their Android phone (WhatsApp from Play Store means one exists); else help create one; a family member's email/mobile is allowed as e-filing contact (portal records relationship).
/s/{token}:
- GET has no side effects and shows no PII (previews and forwards will open it).
- To view details or approve: "Confirm on WhatsApp" button -> wa.me link with a one-time code prefilled -> user taps Send from the owner's wa_id -> server opens a 15-min device-bound session. Sent from any other number = rejected. Fallback: 6-digit code in chat.
- Tokens: 128-bit random, separate view vs approve tokens, 24h expiry, revocable; approval is a POST after fresh confirm.
- Remove "forward this message" from helper_share; helpers get their own PII-free status link.
- Loan handoff = stored consent record: which docs, which lender, purpose, time, wa_id, confirm method.
```

### R3 Q2 — Shared phones vs middlemen/agents

Option 1 text: "Key borrowers/cases by (case_id, PAN) rather than 1-to-1 on wa_id: allow up to e.g. 2-3 family profiles on one shared phone (with an explicit 'Who is this loan for?' switcher + PIN/last-4-Aadhaar gate on /s/{token}), while flagging/throttling high-volume (>3 unrelated PANs) numbers as commercial agents; in helper mode, restrict sensitive read-backs/drafts and send approval OTPs only to the owner's own phone."

Answer (overrides the 2-3 cap and last-4-Aadhaar gate):
```
Option 1, plus:
- wa_id -> many profiles -> cases keyed by (case_id, PAN). No hard cap on family profiles. Ask "Kiske liye loan hai?" (buttons) at the start of each session and before any read-back.
- Profile lock = 4-digit PIN set by that person (rate-limited; reset via that profile's ERI/AA OTP). Not last-4 Aadhaar.
- Each profile needs its own ERI/AA consent; the OTP may land on a family member's phone — allowed; record whose contact it is.
- Sahayak (helper) mode for CSC VLEs, CAs, family helpers: helper registers with own PAN; each borrower links by confirming from their own phone or their e-filing/bank OTP; helper can upload/answer but never sees full PII read-backs or drafts; borrower gets status directly and can revoke anytime.
- Unregistered number with >3 unrelated PANs, or any fee talk -> throttle, stop showing data, ask them to register as Sahayak or have borrowers message from their own phones.
- Show every borrower once: "UdyamVani never charges a fee to approve a loan. MUDRA has no agents." Add "Is this real?": forward a loan letter/message and we flag upfront-fee demands.
```

### R3 Q3 — PDF authenticity & tamper policy

Option 1 text: "Tiered PDF integrity check: (1) Always run row-by-row running-balance math, date continuity, font/text-layer consistency, and hidden-text detection; (2) If re-saved/unsigned (e.g. Print-to-PDF) AND math reconciles, accept for draft analysis with an 'unverified_reprint' tag + INFORM that bank needs original e-statement; (3) If math fails, hidden/overlapping text is found, or UDIN/GSTIN/CIN checksums fail, reject the figures immediately, demand the password-locked bank-issued PDF (or AA), and never auto-advance or trigger WAIT from bad figures."

Answer:
```
Option 1, plus:
Provenance level per D4 file, shown to the lender:
- L1 AA-fetched (bank-signed) -> fully trusted
- L2 original bank PDF, untouched (valid bank signature if present; single revision; bank producer) -> trusted
- L3 re-saved/Print-to-PDF, all checks pass -> "unverified_reprint", draft analysis only, INFORM
- L4 photo/passbook -> analysis only
- Bank handoff needs L1 or L2.
Checks on every PDF: balance chain; opening/closing vs summary totals; "page x of y" continuity; date order; duplicate UTR/cheque nos; extra %%EOF/xref (edited after creation); CreationDate vs ModDate; Producer/Creator; font set per page; text layer vs OCR of rendered page; hidden/white/overlapping text.
Cross-checks: credits vs GST turnover and AIS entries; name/account no. vs statement header.
IDs: GSTIN check digit + live Search Taxpayer (Active, legal/trade name, constitution); Udyam via Udyam portal; UDIN via ICAI Verify UDIN; CIN via MCA. Checksum fail = reject; checksum pass alone != valid.
Hard fail: neutral message ("We couldn't verify this file — please send the bank's original or connect via Account Aggregator"), never forward to lender, never auto-advance or trigger WAIT, flag internally; repeat fails -> manual review.
Prevention: tell users to send the locked original as-is — no unlocking websites (that uploads their statement to a stranger). We unlock it (see R3 Q4).
```

### R3 Q4 — Aadhaar masking, password logging & PII

Option 1 text: "Enforce zero-retention PII hygiene: (1) Immediately crop/mask the first 8 Aadhaar digits + QR on any unmasked Aadhaar image/PDF on ingestion (never save raw unmasked Aadhaar to disk or send to external OCR/LLMs); (2) Intercept password-reply turns before messages_log so passwords are never logged in plaintext and auto-warn to delete from chat; (3) Scope /sim/filing to a user/admin session (never a global public list of all users); (4) Strip/tokenize PAN & account numbers before any external NLU/LLM call."

Answer:
```
Option 1, plus:
Aadhaar:
- Prefer e-Aadhaar/mAadhaar secure QR: verify UIDAI signature in-process; keep only name, DOB, gender, address, last-4. Apply for OVSE registration with UIDAI before launch.
- Any Aadhaar image: detect + mask first 8 digits and the QR in-process before disk or any external API; store only the masked image.
Bank PDF passwords:
- With consent, try the bank's known format using data we already hold (e.g., SBI emailed = last 5 of mobile + DOB DDMMYY). Most users never type a password.
- Else collect via a WhatsApp Flow (encrypted to our endpoint), never as a chat message.
- If typed in chat anyway: intercept before logging, use once in memory, never store, ask user to delete it.
Logs & storage:
- Logs carry IDs/tokens only (redaction middleware, no message bodies). Kept 1 year per DPDP Rule 6, so secrets must never reach them.
- Message bodies + docs in an encrypted store with the 7/90-day deletion rule; field-level encryption for PAN/account nos; Aadhaar never stored beyond last-4.
External APIs:
- Tokenise PAN, account nos, names before any LLM/NLU/OCR call; prefer India-region, zero-retention endpoints; DPA with each processor.
Access:
- /sim/filing scoped to the user; admin views behind SSO + role + audit log; no global lists.
- Breach runbook: notify affected users and the Data Protection Board as DPDP requires.
```

---

## Round 4

### R4 Q1 — Extraction quality gates

Option 1 text: "Enforce deterministic sanity gates before saving extracted values: (1) D4 strip sweep-in/MOD FD auto-reversals and check Debit/Credit column polarity; (2) D11/D14 verify Assets == Capital+Liabilities and Revenue-Expenses == Net Profit (within ₹100 rounding); (3) Flag 10x decimal-shift outliers (e.g. against Q3/GST/bank magnitude), impossible dates/ages (<18 or >95), and PAN 5th-char surname mismatch; (4) Require manual/user confirmation whenever OCR confidence < threshold or a math gate fails, never silently saving unverified figures."

Answer:
```
Option 1, plus:
Bank statements (D4):
- Derive Dr/Cr from the balance chain, not column position: prev_bal + amt = bal -> credit; prev_bal - amt = bal -> debit; neither -> row fails.
- Balance chain is the master gate: a dropped decimal, lost comma or flipped sign breaks it at that exact row. Also: opening + credits - debits = closing, and must match the statement's own summary block if printed.
- Net out own-money moves before computing turnover: sweep to FD/MOD and reverse-sweep credits, FD closure/interest, own-account transfers, loan disbursals, reversals paired with their original debit, cheque returns. Keep them listed and tagged, never deleted.
- Amount parser: accept Indian (1,50,000.00) and Western (150,000.00) grouping, Dr/Cr suffix, minus or (brackets) for negatives; reject invalid grouping instead of guessing.
D11/D14:
- Every total = sum of its lines (mirrors CBDT ITR-4 validation rules).
- Capital is a balancing figure, so A = C + L can't fail. Real gate: capital >= 0, and when a prior year exists, closing capital ~= opening + profit - drawings.
- 44AD: declared profit >= 6% of digital + 8% of cash turnover, else block (portal rejects it anyway).
Plausibility (soft, ask the user):
- Value ~10x/100x off vs other sources (bank credits, GST, user's spoken estimate) -> read back both.
- Borrower age < 18 -> block; > 80 -> confirm.
- PAN 5th letter vs surname -> soft warning only.
Confidence:
- Don't rely on one OCR confidence score. Mark "verified" only if structural checks pass, or text layer and OCR agree, or the user confirmed by read-back. Otherwise save as "unverified" with the failing check. Never silent.
```

### R4 Q2 — Read-backs, voice corrections & number parsing

Option 1 text: "Add Yes/No read-back confirmation (with key totals: e.g. D11 assets/loans, D14 sales/profit, D12 lender/EMI/outstanding, L1 price/machine, D8 taxable/tax) on every financial doc; on 'No, change it' for multi-field docs, show a numbered field picker ('Which one: 1. Sales 2. Profit 3. Bank?') rather than restarting; format all TTS numbers into spoken words (e.g. 'do lakh pachaas hazaar'); parse regional/fractional amounts ('sava/paune/dhai lakh') and regional numerals; and auto-trigger re-ask/buttons if STT confidence < 0.75."

Answer:
```
Option 1, plus:
- Every financial doc ends with a read-back: key totals as voice AND the same numbers as digits in text (₹2,50,000), then 3 buttons: "Haan, sahi hai" / "Badlo" / "Phir suno".
- "Badlo": first try the user's own sentence ("nahi, turnover teen lakh hai"); if it names a field + value, apply it and read back only that field. Otherwise show a list message of fields (max 10 rows; bigger docs: pick section, then field).
- Money fields are ALWAYS read back regardless of STT confidence. Re-ask when: parse fails, two numbers heard, value outside the plausible band from other docs, or STT confidence below threshold (0.75 is a starting point; tune per language from logs).
- Number parser, table-driven per language: hazaar/lakh/crore; sava (+1/4), saade (+1/2), paune (-1/4), dedh (1.5), dhai (2.5) and equivalents in other languages; native digits (०-९ ௦-௯ ౦-౯ ૦-૯); mixed forms ("2.5 lakh", "dhai lakh", "250000"). Ranges like "teen-chaar lakh" -> ask for one number.
- TTS: never pass digits. Convert to words in the Indian system first, using a lookup table for 1-99 in each language, and end with "rupaye".
```

### R4 Q3 — WhatsApp bubble floods & 6-language truncation (language picker first)

Option 1 text: "Combine consecutive narrative texts at a step into 1 cohesive voice note + 1 text bubble (2 messages total instead of 10 at S0, keeping trust_line as a distinct opening line inside that intro or max 2 audio clips in slow mode); enforce a build-time CI check on all 6 languages for WhatsApp byte/char limits (20/24/72/1024) and auto-fallback from tight reply buttons to a WhatsApp list (up to 24 chars/row + 72-char description) when any language exceeds 20 chars."

Answer:
```
Option 1, plus LANGUAGE FIRST:
- First message to any new user = language picker as a list message (6 rows; buttons cap at 3). Row titles in native script: हिन्दी, English, தமிழ், తెలుగు, ગુજરાતી, मराठी, each with a one-line description in that language. Body: short greeting in 2-3 scripts + trust_line.
- If the user's first message gives it away (script of their text, language of their voice note), skip the list: "Hindi mein baat karein?" [Haan] [Bhasha badlo].
- Only after language is set, send S0: max 2 messages (1 voice note + 1 text with buttons). Voice notes OGG/OPUS, voice:true, each <= 512 KB.
- Per-user send queue: one message at a time, ~6 s average spacing, retry 131056 with backoff, no bursts.
- "Bhasha badlo / change language" works at any step; saved per profile.
Labels:
- CI check for all 6 languages: button <= 20, list row title <= 24, row description <= 72, header/footer <= 60, body <= 1024 (buttons) / 4096 (list). Count Unicode code points (stricter than visible letters for Indic) + one real staging send per language, since Meta doesn't document how it counts Indic text.
- If any language overflows a button at a step, use a list message at that step for ALL languages. Never truncate with "...".
- Native-speaker review writes the short labels.
/try: first screen = same 6-language picker (big native-script buttons), then the demo.
```

### R4 Q4 — Cheap-phone browser UX on /try, /s/{token}, /sim/filing

Option 1 text: "On /try: use tap-to-start / tap-to-stop recording (not hold-to-record) with a clear pulsing timer + cancel button, support WebM/Opus + MP4/AAC fallback (for iOS Safari & old Android WebViews) and detect WhatsApp's in-app browser with an 'Open in Chrome' banner; compress photos client-side (<400 KB JPEG) before upload, show real upload progress, and attach client message_id for safe retry on 2G/3G drops; chain reply audio sequentially with big >=48px controls; and add a 'Listen' audio button on /s/{token} and /sim/filing in the user's language."

Answer (overrides the <400 KB cap):
```
Option 1, plus:
Recording (/try):
- Tap-to-start / tap-to-stop, visible timer, cancel; auto-stop at 60 s; under 1 s -> "kuch suna nahi, phir se boliye".
- Choose format via MediaRecorder.isTypeSupported: audio/webm;codecs=opus, else audio/mp4. Server converts everything to one format before STT.
- Detect mic failure by actually calling getUserMedia (not by user agent); on failure show "Open in Chrome/Safari" with 2-step pictures. WhatsApp users: "Or just send a voice note in our chat."
Uploads:
- Resize photos client-side to ~2000 px long side, JPEG ~0.8, fix EXIF rotation, HEIC -> JPEG. Target size, not a hard 400 KB cap (small print must stay readable for OCR).
- Chunked/resumable upload with client message_id; server dedupes; real progress bar; show "saved" only after server ack.
Pages (/s/{token}, /sim/filing):
- "Suno" button on every page in the chosen language; audio starts only on tap (no autoplay); one audio element reused to chain clips.
- Tap targets >= 48 px, body text >= 18 px, works at 320 px width and 200% font scale; icon + text on every action; no hover-only UI.
- System fonts for Indic scripts (no heavy web fonts), small JS bundle, test on a throttled slow-network profile; cache last status so the page shows something on a dropped connection.
- Test matrix: one ₹6-8k Android, WhatsApp in-app browser, Chrome, Samsung Internet, iOS Safari.
```

---

## Round 5

### R5 Q1 — Scope: NO PHASE 2 (addendum replaces the original answer fully)

Lane 0 (stays exactly as given, and is lane #1):
```
LANE 0 — LIVE WHATSAPP CHANNEL (P0, never mocked; everything else may be sandbox/spec-mock)
H0–H2 setup:
- Meta app + WABA. Test number for dev; add team phones (max 5 recipients).
- Register a REAL demo number (spare SIM, not on WhatsApp) so any judge can message it; set business profile name/photo/description to UdyamVani.
- System User permanent token (temporary token dies in <24h). Store in secrets, never in repo.
- Webhook on a stable public HTTPS host (not a laptop tunnel), verify token, subscribe to messages.
H2–H8 channel adapter (real API):
- Inbound: text, voice note (audio/ogg), image, document/PDF, button + list replies. Download media immediately; dedupe by message id; store wa_id AND BSUID.
- Outbound: text, reply buttons, list messages, voice notes (OGG/OPUS, voice:true, <=512 KB), documents (drafted ITR/BS/P&L PDFs).
- Per-user send queue (~6 s spacing), retry 131056 with backoff, status webhooks logged.
- Submit utility templates now (WAIT check-in, reminders) for anything sent >24h after the user's last message.
H8–H16 WhatsApp Flows (real, draft mode; publish if checks pass):
- Bank PDF password capture (encrypted endpoint, RSA key pair uploaded).
- Optional: profile/consent form (name, PAN, business type, loan amount).
Rules:
- /try web demo is just another channel adapter on the SAME engine — no separate logic.
- Integration checkpoint 1 (H20) must pass on real WhatsApp, not the web sim.
- Demo: wa.me link + QR on the first slide so judges message the real number; backup = screen recording of a real WhatsApp run + /try.
```

Addendum:
```
Q1: No Phase 2. Build the full scope now. Integrations are built against real specs/sandboxes behind adapters, with a Live / Sandbox / Spec-mock badge per integration on screen. Only Lane 0 (WhatsApp) is never mocked.

H0–H3 CONTRACTS FIRST (blocks everything else):
- Update canonical spec + data/*.json (tax-year rules, thresholds) + DB migrations (profiles, cases by (case_id, PAN), document_files, consents).
- Adapter interfaces + fixtures for: ERI, AA, UIDAI QR, GST, Udyam, UDIN, WhatsApp Flows, templates.
- Fixtures for all personas (Dada ji passbook, partnership switch, NRI partner, CC/OD, sweep/MOD, tampered PDF, Sahayak, first-time filer).
- Kick off today: AA sandbox signup, Meta test number + real demo number + draft Flow, WAIT template submissions, OVSE application.

H3–H20 PARALLEL LANES (one agent per lane, separate worktree/branch):
A Conversation: language-first S0 + trust_line, read-backs + field picker, number parser + number-to-words TTS, burst buffer, per-user send queue, 6-language label CI.
B Documents: D4 balance chain, Dr/Cr from deltas, sweep/MOD/self-transfer netting, CC/OD out-of-order checks, passbook pages, PDF tamper + provenance L1–L4, bank-format password unlock, Aadhaar QR signature verify + masking.
C Tax/rules: ITR-4 eligibility + routing, 44AD 6/8, 87A marginal relief, firm 30%, 234A/B/C/F, two-window + directional turnover checks, CBDT validation rules as gates, D11/D14 drafts, projected BS.
D Identity/security: multi-profile + PIN, Sahayak mode, /s/{token} wa.me confirm, consent records, PII-free logging, field encryption, tokenisation before LLM calls, /sim/filing authz + admin SSO.
E Integrations: ERI spec-mock (add client, prefill, file, e-verify), AA sandbox (live consent/fetch), GST/Udyam/UDIN adapters, WAIT templates.
F Web: /try cheap-phone UX (iOS Safari fallback), /s/ + /sim/ with "Suno", lender handoff view with provenance badges, admin dashboard.
G QA/demo: golden-path E2E test, persona tests, trust-line + label CI, judge script.

H20–H22 INTEGRATION 1: golden path must pass end-to-end ON REAL WHATSAPP (Dada ji, Hindi, passbook -> ITR-4 draft -> read-back -> lender handoff).
H22–H36 DEPTH: all 6 languages, every persona, edge cases.
H36–H40 INTEGRATION 2 + persona bug bash.
H40 FEATURE FREEZE. After freeze: only fixes that make the golden path pass.
H40–H46 deploy, polish, record backup demo video, finalize judge script.
H46–H48 rehearse twice on a cheap Android + iOS Safari.

Safety rules: feature flag per lane; golden-path test must pass on every merge to main; if any sandbox call fails during the demo, fall back to fixtures automatically and show the badge; small commits per lane (commit history is judged). If the real deadline is earlier than 48h, move the freeze to 8 hours before it.
```

### R5 Q2 — Turnover threshold vs Persona 2 test

Option 1 text: "Keep +25% / <50% strictly for Bank credits vs GST/ITR turnover (since cash sales and timing cause normal gaps), and keep 10% tolerance for FY GST vs FY ITR vs FY P&L (so Persona 2's 12% GST-vs-ITR mismatch in 07_TESTS_AND_DEMO.md still fires W_TURNOVER_MISMATCH)."

Answer:
```
Option 1, plus:
- Bank credits vs GST/ITR turnover: +25% WARN / <50% INFORM (cash sales + timing).
- FY GST vs FY ITR turnover: 10% tolerance, directional:
  ITR lower than GST by >10% -> W_TURNOVER_MISMATCH (WARN); ITR higher -> INFORM (non-GST/exempt sales).
  Persona 2 (GST 12% above ITR) still fires.
- Compare GST taxable value (excl. tax) with ITR turnover. If the gap ~= the GST tax amount -> INFORM "ITR turnover seems to include GST", not a mismatch.
- FY P&L (D14) vs ITR: must match within ₹100 — the ITR is drafted from the P&L, so any gap is our bug.
- All thresholds live only in rules.json; tests read them from there.
```

### R5 Q3 — Trust-line invariant & spec consolidation

Option 1 text: "Yes — always include greeting + trust_line ('हम आपसे कभी पैसे नहीं माँगेंगे') in the very first reply on BOTH language-picker and auto-detected language paths; treat this new spec as superseding/extending .plans/borrower-verification-spec.md while keeping its borrower-linkage and ₹30,000 rules intact."

Answer (with the addendum change applied: no "Phase 2 section"):
```
Option 1, plus:
Trust line:
- Invariant: the first outbound message on EVERY entry path contains greeting + trust_line.
  Picker path: trust_line in 2-3 scripts in the list body, then again in the chosen language in the first S0 message.
  Auto-detect path: first reply = greeting + trust_line + "Hindi mein baat karein?" [Haan] [Bhasha badlo].
- Wording: "हम आपसे कभी पैसे नहीं माँगेंगे" + "OTP sirf isi chat mein, kabhi call pe nahi". Never promise "we never ask for OTP" (ERI/AA need them).
- CI test: for each entry path x 6 languages, assert message 1 contains trust_line.
Spec:
- One canonical spec file supersedes .plans/borrower-verification-spec.md; keep the old file with a "SUPERSEDED BY <new file>" banner at the top (don't delete).
- Carry over its borrower-linkage and ₹30,000 rules verbatim, plus the impersonation decisions.
- Add a dated Decision Log (Rounds 1-5: decision + one-line reason) and an Integration status table: Live / Sandbox / Spec-mock, and what each needs to go live.
- Numbers live only in data/*.json; the spec references keys, not values.
- AGENTS.md and build-waves.md point to the new spec.
```

## Post-interview decisions (supersede earlier values)

Use official GSTR-4 deadlines, all Rule 12AB and seventh-proviso filing triggers and RBI day-end CC/OD rules in live checks and fixtures. WARN at SMA-1 and block at SMA-2. See the official sources in data/rules.json.

Product rules for comparable periods: skip GST comparisons if unregistered. For filed nil GST returns warn with nil_gst_returns_with_sales if net credits or ITR turnover reach the configured threshold. Otherwise skip a pair with a missing or zero reference; zero ITR and zero bank credits remain with W_NO_ITR and W_LOW_BANK_USE respectively. Both zero gives no comparison flag. Percentage warnings require the absolute difference floor as well. For full-year ITR minus GST taxable turnover, inform if the difference from outward GST tax is within the greater of the rupee or percentage allowance in checks.turnover_product.

Kriti owns Meta number, Flow, templates and AA sandbox. Aadhaar QR uses Sandbox with real signature verification, unregistered. Remove the OVSE application from the work plan.
