# UdyamVani Canonical System Specification

> **Status:** Canonical architecture, domain rules, borrower verification, security, extraction quality, and cheap-phone UX specification.
> **Supersedes:** [borrower-verification-spec.md](./borrower-verification-spec.md) (carrying over its borrower-linkage, ₹30,000 deduplication, and impersonation rules verbatim alongside Rounds 1–5 and Addendum decisions).
> **Data single source of truth:** All thresholds, limits, tax-year parameters, warning triggers, and user-facing strings live exclusively in `data/*.json`. Behavioural rules in Sections 1–11 reference `data/*.json` key paths, never inline rule literals; Section 12 holds the `H0–H3` seed contract used to populate `data/*.json`.

---

## 1. Dated Decision Log (Interview Rounds 1–5 & Addendum)

| Date | Round | Decision | One-line Reason |
|---|---|---|---|
| 2026-11-29 | R1 Q1 | Restrict `W_LOW_BANK_USE` `WAIT` block to low total bank credits (digital + cash deposits) or loans ≥ `rules.loan.document_line_amount`; make low digital share `INFORM` below that threshold | Cash-heavy micro-tailors like Dada ji deposit cash into passbooks and are not rejected by Mudra Shishu/Kishor purely for low UPI share |
| 2026-11-29 | R1 Q2 | Drop `two_years_present` as a blocker for first-timers ≥ `rules.loan.document_line_amount` (`INFORM` + projected sheet); draft prior-FY D11 from full-FY statement + 4 voice balance-sheet questions (capital = plug) | First-time filers cannot retroactively file older closed belated years, and current 6-month D4 lacks FY opening/closing items |
| 2026-11-29 | R1 Q3 | Enforce two non-mixed windows (FY statement in S5 vs current `D4`); strip non-revenue credits; compare GST Table `3.1(a)+(b)+(c)+(e)` + tax (or CMP-08); fire `W_GST_RETURNS_MISSING` only past exact monthly/QRMP/composition due dates | Prevents false turnover/GST mismatches caused by comparing recent months against full-FY figures or unfiled/quarterly periods |
| 2026-11-29 | R1 Q4 | Move `itr_login_check` + registration guide before D5/D6; gate optional sub-`document_line_amount` ITR on pre-87A income + mandatory filing triggers; support Aadhaar OTP → bank EVC → NetBanking → postal ITR-V | First-timers cannot download 26AS/AIS before creating an e-filing login, and unlinked Aadhaar mobiles need EVC/ITR-V fallbacks |
| 2026-11-29 | R2 Q1 | Key `rules.json` by tax year (`Income-tax Act 1961` vs `Income-tax Act 2025`); enforce full ITR-4 exclusions, strict s.44AD due-date digital rules, mandatory belated new regime, s.87A marginal relief, firm flat rate, and s.234A/B/C/F | Eliminates the 87A tax cliff, improper digital-rate treatment of cash deposits, and wrong ITR-4 routing for agency/capital-gains cases |
| 2026-11-29 | R2 Q2 | Match trade names via document link chain; detect CC/OD from `Dr` + `INT` + limit/DP and apply RBI SMA-1/SMA-2/out-of-order rules; accept multi-photo passbooks for analysis only + offer AA fetch | Reflects how Indian proprietors bank (trade-name current accounts, CC/OD limits as running debt, physical passbooks) |
| 2026-11-29 | R2 Q3 | Split `documents` and `document_files` (`account_id`, `period`, `sha256`, `source`); buffer WhatsApp media bursts with silence timer + voice-caption transcription; detect entity at S1/D2; re-tag personal D3–D6 on late D7 switch | Handles multi-account/multi-file Indian doc sets and async WhatsApp photo bursts without breaking on mid-flow entity discovery |
| 2026-11-29 | R2 Q4 | At `wait_done`, require clean `rules.flow.wait_months_banking_history` months post-bounce and run full S4 recheck (incl. next-FY 2nd-year ITR); gate `bank_share_monthly` to `W_LOW_BANK_USE`; support NRI passport/OCI KYC; distinguish Helper vs Owner OTP consents | Prevents stale filings from exiting WAIT unchecked, avoids misleading bounce-only users, and unblocks NRI partners & family helpers |
| 2026-11-29 | R3 Q1 | WhatsApp `wa_id` is login (no UdyamVani password/email); strong auth via ERI + AA OTPs; `/s/{token}` PII-free GET, `wa.me` one-time confirm → device-bound session, separate view/approve tokens, POST consent record | Removes email/password friction for low-literacy borrowers while closing unauthenticated bearer-link & link-preview leaks |
| 2026-11-29 | R3 Q2 | Hierarchy `wa_id` → multiple `profiles` (user-set PIN) → `cases(case_id, pan)`; add `Sahayak` mode (PAN-registered helper, blind to PII drafts) + throttle unregistered multi-PAN / fee demands + `"Is this real?"` check | Supports shared family phones safely while blocking unauthorized loan agents and upfront-fee scams |
| 2026-11-29 | R3 Q3 | Classify D4 files into provenance `L1–L4` (lender handoff requires `L1`/`L2`); run structural/metadata/text-vs-OCR PDF forensics + live/adapter ID checks (GSTIN/Udyam/UDIN/CIN); neutral hard-fail without triggering WAIT | Allows legitimate Print-to-PDFs for draft analysis while blocking altered bank statements from entering lender packets or triggering bad penalties |
| 2026-11-29 | R3 Q4 | Verify UIDAI Secure QR + mask first 8 Aadhaar digits & QR in-process before disk/API; unlock bank PDFs via format/WhatsApp Flow and intercept/never-log chat passwords; tokenise PII before LLM/OCR; scope `/sim/filing` + SSO `/admin` | Enforces zero-retention Aadhaar/password hygiene, redaction-safe DPDP audit logs, and least-privilege web pages |
| 2026-11-29 | R4 Q1 | Derive D4 `Dr`/`Cr` from balance-chain deltas; net out FD/MOD sweeps, own-transfers, disbursals, and reversals; enforce CBDT-aligned BS/P&L sums, capital ≥ 0, and 44AD profit floor; gate `"verified"` on math/dual-read/read-back | Prevents silent 10x OCR errors, shifted bank columns, and sweep-inflated turnover from corrupting returns or loan checks |
| 2026-11-29 | R4 Q2 | Standardize Yes/`Badlo`/`Phir suno` read-backs (voice in words + digits in text) on every financial doc; support natural-language & list field correction; table-driven Indian/regional number parser; tuneable STT confidence gate | Ensures elderly and non-English users verify every extracted financial figure accurately |
| 2026-11-29 | R4 Q3 | Language-first onboarding (native-script list or auto-detect confirm) before S0; max 2 messages per S0 turn; per-user send queue with backoff; CI code-point validation + automatic list fallback if any language exceeds button limit | Eliminates multi-bubble WhatsApp floods and prevents script expansion in Indic languages from breaking Meta limits |
| 2026-11-29 | R4 Q4 | `/try` tap-to-start/stop recorder (`webm/opus` + `mp4` fallback), `getUserMedia` check + Chrome/Safari guide, EXIF/HEIC-safe resize + resumable chunked upload; `"Suno"` audio + accessible tap/font/viewport UI on `/s/` & `/sim/` | Makes voice recording, photo uploads, and status/filing pages reliable on low-end Androids, flaky 2G/3G, WhatsApp WebViews, and iOS Safari |
| 2026-11-29 | R5 & Addendum | Build **full scope now** (no Phase 2) with **Lane 0 (WhatsApp) never mocked** and adapters + automatic fixture fallback + `Live`/`Sandbox`/`Spec-mock` badges for all else; `H0–H3` contracts first; `H3–H20` Lanes A–G; invariant `trust_line` on every entry path; directional GST-vs-ITR vs Bank-vs-GST checks; freeze at `deadline - 8h` | Delivers a judge-ready real WhatsApp product while guaranteeing deterministic demo resilience via adapters and fixture fallbacks |

---

## 2. Integration Status Table (No Phase 2 — Full Scope Behind Adapters)

Every external integration runs behind a clean adapter interface. **Only Lane 0 (WhatsApp) is never mocked.** All other integrations show an on-screen **`Live` / `Sandbox` / `Spec-mock` badge** in `/admin`, `/try`, and lender handoff views; if any sandbox or public-portal call fails during a run or demo, the adapter falls back automatically to labelled test fixtures and updates the badge.

| Integration | Status in Current Build | Adapter & Runtime Behaviour | What It Needs to Go Live |
|---|---|---|---|
| **WhatsApp Cloud API (Lane 0)** | **Live (never mocked in app; fixtures for unit tests only)** | Meta WABA + dev test number (≤ `rules.whatsapp_limits.test_number_recipients_max` recipients) + real demo number (spare SIM, `UdyamVani` business profile), permanent System User token in `.env` secrets, webhook on stable public HTTPS host, per-user send queue, retry `rules.flow.send_queue_retry_code` with backoff, inbound/outbound OGG/Opus voice (`voice: true`, ≤ `rules.whatsapp_limits.voice_note_play_icon_max_kb`), documents, status logging, `wa_id` + `BSUID` | Meta Business Verification for public production display name & high messaging tiers; already live on demo SIM |
| **Browser Chat (`/try`)** | **Live** | Channel adapter (`web`) on the exact same conversation engine as WhatsApp; `MediaRecorder` + chunked upload + `"Suno"` playback | Public HTTPS host (deployed) |
| **Account Aggregator (AA)** | **Sandbox** (with automatic fixture fallback) | Real AA sandbox consent + FI data-fetch adapter (`aa_sandbox` → signed/structured JSON bank data = Provenance `L1`) | RBI NBFC-AA TSP partnership / production FIP onboarding & FIU registration |
| **WhatsApp Flows (Bank PDF Passwords & Optional Intake)** | **Sandbox / Draft Mode** (publish if Meta checks pass) | RSA-encrypted Flow endpoint (`FLOW_PRIVATE_KEY`) collecting bank PDF passwords without chat history exposure; falls back to in-chat intercepted ephemeral ask | Meta Flow health check pass & published Flow approval |
| **WhatsApp Utility Templates (`> free_form_window_hours`)** | **Live / Pending Approval** | Pre-submitted in all `rules.flow.languages` (`monthly_loan_update`, `stage_change`, `deadline_alert`, `wait_countdown`, `pending_document`) | Meta template approval (submitted at `H0–H3`) |
| **GST Search Taxpayer / Udyam / ICAI UDIN / MCA CIN** | **Live Public Adapter** (with automatic fixture fallback) | Deterministic HTTP/parser clients validating active registration, constitution, legal/trade names, and UDIN/CIN status | Official GSP/API commercial keys where public rate limits apply |
| **Income Tax ERI Type 2 API** | **Spec-mock** | Exact Type 2 flow (`login`, `add_client` within `rules.flow.consent_request_window_days`, `get_prefill`, `validate`, `submit`, `everify` OTP/DSC/EVC, `acknowledgement` stamped `"SIMULATED"`) | Income Tax Department Type 2 ERI registration, undertaking, bank guarantee, audit report, Registrar approval |
| **UIDAI Aadhaar Secure QR & Image Masking** | **Spec-mock (QR verification local; OVSE pending)** | In-process UIDAI Secure QR decode & signature verification + mandatory in-process 8-digit & QR redaction before disk/external calls | UIDAI Offline Verification Seeking Entity (OVSE) approval (application kicked off at `H0–H3`) |
| **STT / TTS / NLU / Translation** | **Live (with API keys) / Mock (keyless CI)** | Swappable provider interfaces (`stt`, `tts`, `nlu`, `translate`) with India-region zero-retention config and PII tokenisation before NLU/OCR calls | Production DPAs & provisioned regional quota |
| **JanSamarth & KCC Routing** | **Live Link / Guidance** | Official URLs and spoken instructions (no public API exists) | Direct JanSamarth lender/partner API if opened by GoI |

---

## 3. Onboarding, Language-First S0 & Trust-Line Invariant

### 3.1 Trust-Line Invariant (All Entry Paths)
- **Rule:** The very first outbound message on **every** entry path and **every** language MUST contain `messages.greeting` + `messages.trust_line` (covering both *"we will never ask for money"* and *"OTP only in this chat, never on a call"* — never promising *"we never ask for OTP"* because ERI and AA flows legitimately use OTPs).
- **CI Assertion:** Automated CI verifies `entry_path × rules.flow.languages` (`picker` and `auto_detect`) so message #1 always contains the localized `trust_line`.

### 3.2 Language-First Entry Flow
1. **Language Picker Path (unknown language / `/try` start screen):**
   - WhatsApp first outbound message = **List message** (`messages.language_ask`) with rows in native script for all `rules.flow.languages`, each with a one-line description in that language. Body contains short greeting in multiple scripts + `trust_line`.
   - `/try` first screen displays the same native-script language picker as large tap buttons before starting chat.
2. **Auto-Detect Path (first inbound text script or voice language detected):**
   - Skip the list. Send **one** message (`messages.lang_autodetect_confirm`) containing `greeting` + `trust_line` + language confirm (`Yes` / `Change language`).
3. **Post-Language S0:**
   - Once language is confirmed, S0 sends at most `rules.flow.s0_max_messages` messages: 1 voice note (OGG/Opus, `voice: true`, ≤ `rules.whatsapp_limits.voice_note_play_icon_max_kb`) + 1 text bubble with reply buttons (`messages.consent_ask`), restating `trust_line` in the chosen language.
4. **Language Switching & Anti-Scam Notice:**
   - Language change works at any step via `messages.language_ask` and persists per `profile`.
   - Show `messages.scam_guard_notice` once per borrower (*"UdyamVani never charges a fee to approve a loan. MUDRA has no agents."*) and support `"Is this real?"` (`messages.is_this_real_flag`) where a user forwards any loan letter/SMS and UdyamVani flags upfront-fee demands.

---

## 4. Borrower Identity, Multi-Profile Shared Phones, Sahayak Mode & `/s/{token}` Auth

### 4.1 Identity & Multi-Profile Hierarchy
- **Login:** WhatsApp `wa_id` (storing `BSUID` alongside `wa_id` on every inbound webhook) is the login. There is **no** UdyamVani password and **no** mandatory email for UdyamVani itself.
- **Data hierarchy:** `wa_id` → multiple `profiles` (no hard cap for family members sharing a phone) → `cases` keyed by `(case_id, pan)`.
- **Session & Read-Back Guard:** At the start of each session (when >1 profile exists) and before any sensitive read-back, prompt `messages.profile_select_ask` with profile buttons.
- **Profile Lock:** Each profile sets a `rules.security.pin_digits`-digit PIN (rate-limited attempts; resettable via that profile's ERI or AA OTP — **never** last-4 Aadhaar digits).
- **Strong Identity & E-Filing Email:**
  - Strong identity is established through the **government/bank OTPs already needed**: ERI `add_client` OTP (e-filing registered mobile + email) and AA consent OTP (bank-registered mobile). Do **not** build an independent "Aadhaar-linked mobile" OTP.
  - For e-filing registration email: guide checking the existing Google account already on their Android phone first (WhatsApp via Play Store implies one exists), else help create one; a family member's email/mobile is permitted as e-filing contact when the relationship is recorded on the portal.

### 4.2 Helper vs Sahayak Mode & Anti-Agent Throttling
- **S3A Role Question (`messages.role_owner_or_helper_ask`):** Ask whether the person chatting is the owner/authorised partner or helping someone.
- **Family Helper Mode:** Helper can upload documents and answer questions. Every consent step (`ERI add-client`, `Aadhaar OTP/EVC`, `AA consent`, `data-use consent`) routes to the **owner's own phone** (a family member's phone is permitted where recorded as the e-filing/bank relationship); log `actor_wa_id`, `role`, and `channel` for every step. An owner's ITR can only be verified by another person holding a formal Power of Attorney when the owner is abroad or unable to verify — never by an accountant/manager simply because they operate the chat.
- **Registered Sahayak Mode (CSC VLEs, CAs, community/family helpers):**
  - Sahayak registers with their own verified PAN.
  - Each borrower links by confirming from their own phone or completing their e-filing/bank OTP.
  - Sahayak can upload papers and answer intake questions, **but never sees full PII read-backs or financial drafts**; the borrower receives status directly and can revoke Sahayak access at any time.
- **Unauthorized Agent / Fee Guard:** Any unregistered `wa_id` handling `> rules.security.max_unrelated_pans_unregistered` unrelated PANs, or mentioning agent/approval fees, is automatically throttled, blocked from viewing sensitive outputs, and directed to register as a Sahayak or have borrowers message from their own phones.

### 4.3 `/s/{token}`, `/sim/filing`, and `/admin` Access Control
- **`/s/{token}` Safe GET:** `GET /s/{token}` has **zero side effects** and exposes **zero PII** (preventing leakage via WhatsApp link previews, browser history, or accidental forwards).
- **Device-Bound Session via WhatsApp:** Viewing personal details or approving a handoff requires tapping `"Confirm on WhatsApp"` → `wa.me` link prefilled with a one-time code → sent from the owner's `wa_id` → opens a `rules.security.status_session_minutes`-minute device-bound session (sent from any other `wa_id` = rejected; fallback: OTP code in chat).
- **Token & Approval Hygiene:** Separate `view` and `approve` tokens (CSPRNG per `rules.security.token_entropy_bits`, `rules.security.status_token_hours` expiry, revocable). Final approval is a `POST` after fresh confirmation and writes an immutable `consents` record (`docs_json`, `provenance_snapshot`, `lender`, `purpose`, `timestamp`, `actor_wa_id`, `confirm_method`).
- **`helper_share` Fix:** Remove `"forward this message"` from `messages.helper_share`. Helpers receive their own PII-free status link only.
- **`/sim/filing` & `/admin`:** `/sim/filing` is scoped strictly to the authenticated/session-bound borrower (never a global user list). `/admin` requires SSO + role check + full audit logging.

---

## 5. Borrower-to-Document Linkage, ₹30,000 Rule & Impersonation (Carried Verbatim)

> The subsections below carry over the locked borrower-verification rules verbatim from [borrower-verification-spec.md](./borrower-verification-spec.md), updated solely to reflect Section 4's WhatsApp-native login, ERI/AA OTP identity binding, `L1–L4` provenance, and Sahayak controls.

### Whose PAN to use

Keep a personal identity for the applicant and a tax identity for the borrowing business. Identify the party a field describes before comparing its value.

| Borrower | Applicant identity (D1 and D2) | Taxpayer for business papers and ITR | Evidence connecting the two |
|---|---|---|---|
| Sole proprietor | Owner's Aadhaar and individual PAN | The same individual PAN | Link the owner to the trade name using the accepted business proof. Reuse the owner PAN. |
| Partnership firm | Applying partner's personal identity | Firm's PAN | Match the firm named in the deed and firm PAN. Check the applicant's role and authority for this application. |
| LLP | Applying representative's personal identity | LLP's PAN | Link the LLP name and LLPIN to its incorporation papers or agreement and PAN. Check the representative's role and authority. |
| Private limited company, including OPC | Applying representative's personal identity | Company's PAN | Link the company name and CIN to its incorporation papers and PAN. Check who the borrowing resolution authorizes. |

An individual PAN has holder code P, a company has C, and firms and LLPs share F. Use the code to catch inconsistencies. The business proof distinguishes a firm from an LLP. Where an accepted record supplies a business PAN, record which document and field supplied it and corroborate it against the bank-set PAN when that arrives. Partners' and directors' personal PANs belong to their individual KYC records. [Income Tax Department PAN guide](https://www.incometaxindia.gov.in/documents/d/guest/1-permanent-account-number-pan-pdf)

### Sequence and release conditions

| Step | What the borrower does | What the service may do |
|---|---|---|
| 1. Loan intake and plan | Answer Q1–Q4 and choose the business type at Q5 (plus optional GSTIN/Udyam at S1/D2). | Route the loan and explain the applicable papers in advance. Keep portal contact linkage and proof of access separate from the intake answers. |
| 2. Applicant and business | In the first paper steps, provide D1, D2, business-type proof and the relevant bank set (and identify owner vs family helper / Sahayak). | Check the applicant's name and available birth details. Establish the taxpayer PAN and the applicant's relationship to it. A missing bank-set item can remain open under its existing help path. A missing business PAN holds work that depends on it. |
| 3. Document and contact checks | Continue one paper at a time. Demonstrate identity control through owner-phone confirmation plus ERI / AA OTP linkage (and e-filing email/mobile check). | Once the expected PAN is established, release each dependent comparison as its other inputs arrive. Check the owner's or representative's portal mobile against a trustworthy record attributable to that person wherever available. Record the evidence and outcome for mobile and email separately. |
| 4. Approval | Authenticate `/s/{token}` via `"Confirm on WhatsApp"` (device-bound session), review the business, amount, purpose, provenance badges, and intended bank details. Confirm, correct or decline via `POST`. | Offer approval only after borrower identity, contact linkage, representative authority where relevant, and existing readiness checks pass. Neither newly entered contact receives an actionable loan link. |
| 5. Handoff | Open JanSamarth and apply there personally. | Release the application-specific next step and store the immutable `consents` record. The prototype records preparation and handoff. Bank submission, receipt of contacts, sanction and disbursal require their own evidence. The ERI filing simulation has separate consent and e-verification. |

**Work that can overlap.** After collection consent, file readability, orientation, page counts, duplicate detection, document classification and OCR of already supplied files can run independently. Treat extracted fields as provisional. For example, the app may spot a missing statement page while the business PAN is unresolved. Financial figures may enter a turnover comparison or a return only after the subject, period and required identifiers have been checked. Independent checks may run concurrently once their inputs pass. On a PAN correction, recheck every dependent paper and derived total before resuming. A late result for the previous PAN cannot advance the case.

### Document matching matrix

An exact PAN comparison uses a complete, legible identifier in the field belonging to the expected party. Normalize case and surrounding spaces. Require an exact match after normalization. When a document legitimately lacks PAN, establish its relationship through other named fields. An obscured identifier, a matching suffix or an ambiguous OCR character leaves that particular check unresolved.

| Document | Dependency | Evidence to compare before using it |
|---|---|---|
| D1 Aadhaar | Applicant identity before PAN | Compare applicant name and birth date or birth year with D2 at the precision supplied. Keep only the last four Aadhaar digits. |
| D2 PAN card | Establishes applicant PAN | Read the applicant's full PAN, name and date of birth. For a proprietor, reuse this PAN for business records. For the other three types, obtain the entity PAN through the business proof or bank set. |
| D3 Previous ITR acknowledgement | Taxpayer PAN | Compare the taxpayer header where visible, assessment year, form and acknowledgement. Check filing and e-verification status separately. A simulated acknowledgement counts only in the labelled demo journey. |
| D4 Bank statements | Account holder and account ownership | Match each holder to the owner or legal entity, including a documented trade name. Compare holder PAN if printed. Identify the account and period before combining statements. A joint account requires evidence of the relevant holder and an explanation of business use. |
| D5 Form 26AS or period-appropriate successor | Taxpayer PAN | Match the taxpayer header and assessment or tax year before using tax credits. A deductor's identifier describes another party. |
| D6 AIS | Taxpayer PAN | Compare Part A taxpayer identity and period before using Part B figures. Part A also lists mobile and email. Compare visible contact fields separately and record source quality. [Income Tax Department AIS FAQ](https://www.incometax.gov.in/iec/foportal/ais-faq) |
| D7 GST registration, when applicable | PAN inside business GSTIN | Match characters 3–12 of the business GSTIN to its PAN. Record the complete GSTIN, legal name and trade name so returns can be attached to the right registration. [GST Council registration guide](https://www.gstcouncil.gov.in/sites/default/files/e-version-gst-flyers/Registration_under_GST_Law_new.pdf) |
| D8 GST returns, when applicable | D7 registration and taxpayer PAN | Compare the filer's full GSTIN with the applicable D7 registration, then check filing period and scheme. Multiple registrations can belong to one PAN. Keep their figures identifiable before aggregation. |
| D9 Sales invoices | Business as seller | Match the seller's GSTIN if present, else the seller or established trade name and bill-book evidence. Customer details describe the buyer. For a handwritten bill, use the existing voice read-back and retain its evidence quality. |
| D10 Purchase invoices | Business as buyer | Match the buyer's GSTIN or name where present. Corroborate an unaddressed cash bill with purchase or payment records before relying on it. A supplier's GSTIN identifies the supplier. |
| D11 Balance sheet | Legal entity and year | Match the reporting entity, financial year and entity PAN if shown. Check balances and whether the pages form a complete statement. Keep the existing audited, unaudited and draft distinctions. |
| D12 Earlier or running loans, when applicable | Borrower and facility | Match the named borrower, lender and facility to the application and relevant bank entries. Compare PAN only if it labels the borrower. Record details supplied solely by voice as self-reported. |
| D13 TIS | Taxpayer PAN and D6 period | Match taxpayer header and financial year or establish its link to an identified AIS package. Separate an absent header from an exact match. Use TIS as a summary of AIS to avoid counting the same income twice. |
| D14 P&L | Legal entity and year | Match reporting business, financial year and entity PAN if printed. Accept the P&L section already received with D11. A draft derived from invoices cannot independently corroborate those invoices. |
| L1 Machine quotation, when applicable | Business as intended buyer | Match the addressee if named and check supplier, machine and price. An unaddressed quotation can describe a price while leaving the buyer's identity unresolved. |

The current extraction catalogue omits some fields this design needs, including taxpayer headers on several tax papers. An implementation needs optional field role, source document and page, visibility, comparison result and evidence of authenticity. Keep only the information needed for the comparison. Apply the project's encryption, access and deletion rules to these records and keep identifiers, credentials and document contents out of routine logs.

### When the same ₹30,000 appears in two accounts

**Final decision for the prototype.** A voice explanation identifies the entries to investigate. Before using a disputed credit for an ITR, corroborate the underlying sale and any claimed own-account transfer separately. The procedure below is UdyamVani's evidence standard. Its accounting basis is that revenue from tailoring arises from the work sold and that moving the same money between accounts generates no further sale. [ICAI AS 9, paragraph 4.1](https://kb.icai.org/pdfs/69237asb55316-as9.pdf) · [ICAI AS 3, paragraph 7](https://indasaccess.icai.org/Volume-III/AS/asb.html?a=106)

| Entry in the tailor's records | Evidence to check | Effect on the return |
|---|---|---|
| Customer → personal account, ₹30,000 credit | Link the posted incoming payment to a dated invoice, handwritten bill-book entry, sales ledger or other contemporaneous order and payment record. Use the customer or order, amount, dates and work supplied to distinguish it from an advance, loan or collection for an earlier sale. | Count the underlying sale once in its proper period. If it is already in the sales ledger or a previous period's turnover, link the payment to that entry. |
| Personal account, ₹30,000 debit → shop account, ₹30,000 credit | Establish that both accounts belong to this proprietor. Trace the settled outgoing debit to the incoming credit using the transferred amount, compatible posting dates and the same bank or network reference where available. The original customer payment is a separate transaction with its own reference. | Retain both bank entries for the account balances. The internal transfer contributes ₹0 to sales and ₹0 to the digital-sales numerator. |

**When one line is unreadable.** Start with the records already supplied. Ask for just the missing evidence, such as a clearer passbook page with the relevant line and account identifiable, a fresh statement extract, or a bank-issued transaction advice. A posted entry plus bank confirmation tracing the completed transfer between the two identified accounts can settle the question if the opposite line is unavailable. For NEFT, the borrower's bank can trace a transfer using the transaction reference, amount, date and counterparty details. For UPI, inspect the completed transaction details and check any reversal. Equal amounts on the same day, a payer-entered remark or a pending screenshot leave the transfer unresolved. If records conflict or appear edited, use the document-review path below. [RBI NEFT FAQ, questions 15 and 19](https://www.rbi.org.in/scripts/FAQView.aspx?Id=60) · [NPCI UPI FAQ](https://www.npci.org.in/what-we-do/upi/faqs)

**When only one check passes.** Keep each supported result. A proved sale can stay in the draft while the second credit awaits classification. A proved own-account transfer can be excluded from sales while the original customer receipt awaits evidence. Keep unresolved entries visible with their amount and the specific evidence needed. Continue independent preparation and hold simulated submission if the open item could change turnover, its filing period or the receipt-mode split. If the borrower cannot get a clearer record, their CA can reconcile it before submission. Recompute affected figures and read them back when evidence changes. A retry or replacement file must reuse the same transaction.

**Payment mode and banking checks.** Use how and when the customer actually paid for the applicable ITR receipt category. For example, a documented cash sale deposited into the bank later stays a cash sale. Match only comparable periods when calculating digital sales share or comparing bank, GST and ITR turnover. Withhold a dependent warning while the disputed classification could change its outcome. The evidence rule applies to disputed credits and preserves the existing handwritten-bill path. [CBDT ITR-4 validation rules for AY 2026–27, Schedule BP](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%204_Validation%20Rules_AY%202026-27.pdf)

### Handling missing evidence, edited files and impersonation

- **Someone registers using Meena's papers.** An OTP sent to the contact entered during signup proves someone controls that contact. Even the Income Tax Department's public PAN verification service accepts an accessible mobile number. Matching PAN, name and birth date across uploaded papers leaves open who is using the account. A valid lender handoff requires an independently established link between Meena or her authorized representative and the portal account (per Section 4: owner WhatsApp `wa_id` confirmation plus ERI/AA OTP linkage). [Income Tax Department Verify PAN FAQ](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/verify-your-pan)
- **The contact is absent, stale or shared.** Treat a readable applicant phone or email in the correct party's record as corroboration. Distinguish a proprietor's number from a CA's email, a supplier's number or the firm's switchboard. Accept independently checked evidence, such as an issuer-authenticated record that binds the relevant contact to the right person together with proof of current control, or a documented identity and authority check through an independently established channel (including recorded family-member contact relationships on e-filing/AA). A PDF edited to repeat the signup values cannot satisfy this condition. If no such check is available, keep the personalized handoff pending and let the borrower access generic instructions and a correction path. Demonstrate successful linkage with explicitly simulated records in the public demo.
- **An uploaded PDF or photo looks wrong.** Check completeness and document type first. Compare the text layer with visible fields when they disagree, reconcile totals, and check an issuer signature when the format supports one and the verifier is available. Record what was actually checked (per Section 8's `L1–L4` provenance model and PDF forensics). Readable text, consistent figures and a password that opens the file cannot establish issuer authenticity or the presenter's authority. Ask for a fresh issuer copy or AA fetch when necessary. Avoid accusing someone over a blurred digit, transliteration, married name or ordinary unsigned statement.
- **A clear identifier belongs to another party.** First check whether the field is a customer, supplier, director or borrower field. If the borrower field still conflicts, exclude the document and its figures. Give a correction path without exposing the other person's PAN, contacts or figures. Apply the existing business-type switch only to a classification error within the same borrower's case.
- **Approval or contacts change.** A shareable status link can carry progress only within its existing purpose (PII-free GET until WhatsApp confirmation opens a device-bound session). Require authenticated access for identity evidence and loan consent. Bind the approval to the borrower, entity, loan amount, purpose and selected contact details. Changing any of them invalidates approval. A new contact must prove control and pass its applicable linkage check before use. Decline, expiry or loss of access leaves the handoff pending. Record approval once even after a retry.

---

## 6. Privacy, PII Hygiene & Logging Controls

1. **Aadhaar:**
   - Prefer e-Aadhaar / mAadhaar Secure QR: decode and verify UIDAI signature in-process; retain only `name`, `date_or_year_of_birth`, `gender`, `address`/`pincode`, and `aadhaar_last4`. Kick off OVSE registration before production launch.
   - Any uploaded Aadhaar photo/PDF: detect and **mask the first `rules.security.aadhaar_masked_prefix_digits` digits and QR code in-process** *before* writing to disk (`FILES_DIR`) or calling any external OCR/LLM API. Store only the masked file.
2. **Bank PDF Passwords:**
   - With user consent, try the bank's known derived pattern first using data already held (`rules.pdf_passwords.bank_formats`).
   - Otherwise collect via encrypted WhatsApp Flow (RSA key pair).
   - If the user types a password directly in chat: intercept *before* `messages_log` persistence, use once in memory to decrypt, never store, and instruct the user to delete the message from WhatsApp chat.
3. **Logs & Storage:**
   - Application logs carry IDs and tokens only via redaction middleware (zero message bodies, PANs, Aadhaar, account numbers, or passwords). Retain audit logs for `rules.security.audit_log_retention_days` (DPDP Rule 6).
   - Message bodies and files sit in encrypted storage governed by `rules.deletion`; field-level encryption for PAN and account numbers.
4. **External APIs:**
   - Tokenise PAN, bank account numbers, and personal names before sending prompts/text to any external LLM/NLU/OCR endpoint.
   - Configure India-region, zero-data-retention API endpoints with signed DPAs per processor.
5. **DPDP & Incident Readiness:**
   - Implement explicit DPDP notice + consent capture and audit logs now (statutory enforcement from `rules.security.dpdp_effective_date`).
   - Maintain a breach notification runbook covering affected-user notification and Data Protection Board reporting.

---

## 7. Domain Rules: Tax Years, Bank Checks, Business-Type Flows & `WAIT`

### 7.1 Tax-Year-Keyed Rules (`rules.itr.by_tax_year`)
- Key all tax rates, slabs, due dates, forms, and statutory section numbers by tax year (`rules.itr.by_tax_year[ty]`, shifting from Income-tax Act, 1961 to Income-tax Act, 2025 from `rules.itr.income_tax_act_2025_from`).
- **ITR-4 Eligibility (all must hold per `rules.itr.by_tax_year[ty]`):**
  - Resident (not NRI/RNOR); individual, HUF, or partnership firm (not LLP).
  - Total income ≤ `itr4_total_income_limit`.
  - Business/profession income under presumptive sections (`44AD` / `44ADA` / `44AE` or successor sections).
  - At most `max_house_properties` house properties; no capital gains except `ltcg_112a_exempt_limit`-capped s.112A LTCG; agricultural income ≤ `agri_income_itr4_limit`.
  - No foreign assets, no company directorship, no unlisted shares, no brought-forward losses.
  - Commission, brokerage, or agency income cannot use 44AD → route to ITR-3 (individual) / ITR-5 (firm) and flag for CA (`W_ITR4_INELIGIBLE_CA`).
  - Specified professionals under s.44AA(1) use `presumptive_44ada.rate` and **remain on ITR-4** (do not push to ITR-3).
- **Presumptive 44AD Digital vs Cash Rates:**
  - `presumptive_44ad.rate_digital_receipts` applies **strictly** to receipts via account-payee cheque/draft, NEFT/IMPS/RTGS/UPI, or prescribed electronic modes received **on or before** `presumptive_44ad.due_date`.
  - Everything else — explicitly including cash sales later deposited (`"BY CASH"` / CDM credits) — uses `presumptive_44ad.rate_other`.
- **Regime, Rebate, Marginal Relief & Interest/Fees:**
  - Belated filers with business income must use the **new regime** (Form 10-IEA cannot be filed post-due-date; ask only whether 10-IEA was filed in an earlier year).
  - Resident individuals: `new_regime.slabs` → s.87A rebate up to `new_regime.rebate_87a_max` if taxable income ≤ `new_regime.rebate_87a_income_limit` → **marginal relief** above `rebate_87a_income_limit` (tax before cess capped at `income - rebate_87a_income_limit`) → `new_regime.cess`.
  - Partnership firms: flat `rules.itr.firm_and_llp_rate` + `cess` (no 87A, no slabs, no deduction for partner salary/interest under presumptive scheme).
  - Interest & fees (`interest_and_fees`): s.234A (`s234a_monthly_rate`/month or part on unpaid tax from due date to filing), s.234B (`s234b_monthly_rate`/month from start of AY if advance tax < `advance_tax_min_percent`), s.234C for 44AD (`s234c_44ad_rate` for 1 month on shortfall vs full advance tax by `s234c_44ad_due_date`; advance tax applies only when net tax ≥ `advance_tax_threshold`), s.234F late fee (tiered in `late_fee`, nil if not required to file; display clearly before submission because portal blocks belated filing until paid). Label every computed figure `"estimate"` (portal figure is final).

### 7.2 Flow Fixes: Login Order, Optional Sub-`document_line_amount` Rule, E-Verify, First-Time Filers
- **Portal Login Before D5/D6:** Move `itr_login_check` (and `itr_register_guide` / `itr_register_entity`) immediately **before** D5 (Form 26AS / Form 168) and D6 (AIS/TIS) in S3.
- **Optional Filing Below `rules.loan.document_line_amount`:**
  - Evaluate total income **before** s.87A rebate.
  - Filing is optional only for sole proprietors below `rules.loan.document_line_amount` whose pre-rebate income ≤ `basic_exemption` (new/old regime) **and** none of `rules.itr.by_tax_year[ty].mandatory_filing_triggers` apply (turnover, TDS+TCS, current-account deposits, savings-account deposits). Otherwise filing stays mandatory.
  - When optional, present ITR filing as `"recommended"` (builds formal credit history for their next, larger loan).
- **E-Verification Fallback Order:** `Aadhaar OTP` → `Pre-validated Bank-Account EVC` → `NetBanking` → `Signed ITR-V by speed post to CPC Bengaluru` (`messages.evc_or_itrv_fallback`). Inform user that the `rules.flow.everify_window_days` clock starts on upload date.
- **First-Time Filers Seeking ≥ `rules.loan.document_line_amount`:**
  - Do **not** block `loan_ready` on `two_years_present`. Convert to `INFORM`: *"Your bank may ask for more years. We've prepared a projected sheet for that."*
  - Loan-readiness package = prior-FY ITR (`rules.itr.fy_open_for_belated`) + prior-FY P&L & Balance Sheet + projected BS/P&L (`rules.loan.projected_years_working_capital` / loan tenure for term loans) + current-FY sales to date from D4.
  - Draft D11 `"as on FY-end"` (`rules.itr.by_tax_year[ty].fy_end_date`) using the **full-FY bank statement collected in S5** (never from D4).
  - Before drafting D11, ask **4 voice questions (`messages.d11_voice_q1..q4`) as on FY-end**: (1) cash in hand, (2) closing stock value, (3) receivables/payables, (4) existing loans. Compute capital as the balancing figure (never ask for capital); reuse these exact answers for ITR-4 Financial Particulars so the borrower is asked once.

### 7.3 Two-Window Turnover & Directional Checks, `W_LOW_BANK_USE`, CC/OD, Trade Names, Passbooks
- **Two Separate Windows (Never Mix):**
  1. *FY window (`rules.itr.fy_open_for_belated`):* ITR, P&L (`D14`), GSTR-3B for that FY, and full-FY bank statement (collected in S5, separate from D4).
  2. *Current window (`D4`, last `rules.flow.d4_window_months` months):* Compare only against GST return periods completely inside D4 whose due dates have passed. For QRMP, whole quarters only; never split a quarter.
- **GST vs Bank Definitions:**
  - *GST side:* GSTR-3B Table `3.1(a) + (b) + (c) + (e)` taxable value plus tax on them (exclude `3.1(d)` inward reverse charge). Composition filers: CMP-08 turnover. Not GST-registered: skip both GST checks.
  - *Bank side:* Net credits = gross credits minus loan disbursals, own-account transfers, refunds/reversals, and capital introduced.
- **Directional & Tiered Turnover Rules (Thresholds in `rules.checks`):**
  - *Net bank credits vs GST turnover:* net credits > GST by `> bank_vs_gst_warn_above_percent` → `WARN` (possible under-reported turnover); net credits `< bank_vs_gst_inform_below_percent` of GST → `INFORM` (`"banks look at what goes through your account, deposit cash sales"`); in between → clear.
  - *FY GST taxable value (excl. tax) vs FY ITR turnover:* directional `gst_vs_itr_warn_tolerance_percent` — ITR lower than GST by `> tolerance` → `W_TURNOVER_MISMATCH` (`WARN`, preserving Persona 2's GST-above-ITR test in [07_TESTS_AND_DEMO.md](../07_TESTS_AND_DEMO.md)); ITR higher → `INFORM` (non-GST/exempt sales). If gap ≈ GST tax amount → `INFORM` (`"ITR turnover seems to include GST"`), not a mismatch.
  - *FY P&L (`D14`) vs ITR:* must match within `rules.checks.pnl_vs_itr_tolerance_rupees` (any gap is an internal bug).
- **`W_GST_RETURNS_MISSING`:** Fires only past statutory due date (`rules.gst.due_dates`: monthly 3B, QRMP 3B by state, CMP-08, GSTR-4).
- **`W_LOW_BANK_USE`:** Restrict the `rules.flow.wait_months_banking_history`-month `WAIT` block to low **total** bank credits (digital + cash deposits) or loans ≥ `rules.loan.document_line_amount`. Below that amount, low digital share is `INFORM` only (never blocks `loan_ready`).
- **Trade Names:** Build link chain `Aadhaar/PAN name = GST legal name → GST trade name / Udyam enterprise name / Shop licence → bank account title`; match GSTIN/Udyam number where printed; accept `"OWNER PROP TRADE_NAME"` formats; normalize spacing, initials, and Hindi/English transliterations. Unlinked trade-name account → `WARN` (`W_TRADE_NAME_UNLINKED`) and request GST/Udyam certificate.
- **CC/OD Accounts:** Detect from `Dr` balances + monthly `"INT"` debits + Limit/DP in header (ask limit by voice if missing). Never treat negative balances as errors. Flag RBI "out of order" signals per `rules.checks`: over limit/DP (`cc_od_sma1_days` → `WARN` SMA-1; `cc_od_sma2_days` → block SMA-2), no credits for `cc_od_out_of_order_days`, or rolling-window credits < interest debited (`W_CC_OD_OUT_OF_ORDER`). Count **sanctioned limit** (not balance) as running debt in Q4/D12.
- **Passbooks:** Accept multi-photo (cover page with name, account no., branch + pages covering D4 window with continuous running balance). Any compressed/summary entry inside the window → cannot analyse → request branch-printed statement. Inform user (`messages.passbook_analysis_only_aa_offer`) passbook is for UdyamVani analysis only; banks require a bank-issued statement; offer Account Aggregator fetch with consent.

### 7.4 Entity Detection, Mid-Flow Type Switch, NRI Partners & `WAIT` Exit
- **Early Entity Detection & D7 Switch:** Prompt for optional GSTIN or Udyam number at S1/D2; inspect PAN 4th character (`P`, `F`, `C`, `H`) to set `business_type` early. If `business_type` still switches at D7 (`sole_prop` → `partnership`): do **not** supersede prior personal D3–D6; re-tag them as partner's personal KYC/ITRs and collect the firm's own PAN, partnership deed, firm 26AS/AIS, and firm ITR (`ITR-4` if 44AD and not LLP, else `ITR-5`).
- **NRI Partner:** KYC = passport (+ OCI card if foreign citizen) + overseas address proof (Aadhaar optional). Check PAN status `"operative"` (NRIs exempt from PAN-Aadhaar linking once non-resident status is updated). Emit CA flag noting non-repatriation capital is allowed vs repatriation needing RBI approval. Firm ITR is verified by managing/adult resident partner, so an NRI partner does not block filing.
- **`WAIT` Exit (`wait_done`):** Fresh D4 must span a full `rules.flow.wait_months_banking_history` months starting **after** the last bounce. Run a **full S4 recheck** (new EMIs/running loans, CC/OD out-of-order status, newly due GST returns, FY rollover; next-FY ITR clears `two_years_present` for first-timers — schedule it using tax-year-versioned rules). Collect template opt-in upon WAIT entry; send `bank_share_monthly` only while `W_LOW_BANK_USE` is open; `W_BOUNCES`-only users receive countdown nudges at `rules.flow.bounce_wait_nudge_months` only.

---

## 8. Data Model, Multi-File Bursts, PDF Forensics & Extraction Quality Gates

### 8.1 Relational Schema & Async Burst Processing
- **Tables (extending `04_WHATSAPP_VOICE_TECH.md`):**
  - `profiles`: `id`, `wa_id`, `bsuid`, `pin_hash`, `role` (`owner` | `family_helper` | `sahayak`), `sahayak_pan_enc`, `language`, `mode`, `created_at`
  - `cases`: `id`, `profile_id`, `pan_enc`, `business_type`, `stage`, `loan_route`, `status_token_view`, `status_token_approve`, `loan_approved_at`, `deleted_at`
  - `documents`: `id`, `case_id`, `code`, `owner_type` (`person` | `entity`), `owner_id`, `period_from`, `period_to`, `provenance_level` (`L1`..`L4`), `verification_status` (`verified` | `unverified` | `tamper_fail`), `extracted_json`, `checks_json`, `status`
  - `document_files`: `id`, `document_id`, `account_id`, `page_no`, `sha256`, `wa_media_id`, `source` (`whatsapp` | `aa` | `portal` | `web`), `file_path_enc`, `received_at`, `superseded_by`
  - `consents`: `id`, `case_id`, `kind` (`dpdp` | `aa` | `eri` | `loan_handoff`), `docs_json`, `provenance_snapshot`, `lender`, `purpose`, `actor_wa_id`, `confirm_method`, `created_at`
- **WhatsApp Burst Buffer:** Download media immediately upon webhook receipt (Meta URLs expire quickly), store into open batch. Dedupe webhooks by `message_id`, order by message timestamp, drop exact binary duplicates by `sha256`. Close batch after `rules.flow.burst_batch_silence_seconds` of silence (timer resets per item) or `"Sent all / हो गया"`. Transcribe voice notes first and attach as batch caption. Emit **one grouped read-back** (`messages.batch_burst_summary`), never per-photo interruptions.
- **Per-User Send Queue:** Dispatch 1 outbound WhatsApp message at a time spaced `~rules.flow.send_queue_spacing_seconds` apart; retry `rules.flow.send_queue_retry_code` with exponential backoff; zero bursts.

### 8.2 PDF Tamper Forensics & Provenance Levels (`L1`–`L4`)
- **Provenance Badge (shown to lender & `/admin`):**
  - `L1`: AA-fetched (bank-signed) → **fully trusted**
  - `L2`: Untouched original bank PDF (valid bank digital signature if present; single PDF revision; recognized bank producer) → **trusted**
  - `L3`: Re-saved / Print-to-PDF passing all forensic & math checks → **`unverified_reprint`** (draft analysis only + `W_PDF_UNVERIFIED_REPRINT` `INFORM`)
  - `L4`: Photo / passbook → **analysis only**
  - **Lender handoff requires `L1` or `L2` for D4 bank statements.**
- **Mandatory Checks on Every PDF:**
  1. Balance chain row-by-row; `opening + credits - debits == closing`; match statement summary block if printed.
  2. `"Page X of Y"` continuity and chronological date order.
  3. Duplicate UTR / cheque reference detection.
  4. Forensic structure: extra `%%EOF` / `xref` revisions, `CreationDate` vs `ModDate`, `Producer` / `Creator`, per-page font consistency, text layer vs rendered-page OCR agreement, hidden / white / overlapping text objects.
  5. Cross-checks: credits vs GST/AIS; account holder name & account number vs statement header.
  6. Statutory ID checks: GSTIN check digit + GST Search Taxpayer; Udyam portal check; ICAI Verify UDIN; MCA CIN check (checksum fail = reject; checksum pass alone ≠ valid).
- **Hard-Fail Policy:** Return neutral wording (`messages.pdf_tamper_neutral_fail`). Never forward to lender, never auto-advance, never trigger `WAIT` from suspect figures, flag internally, and route repeat failures to manual review. Tell users upfront to send bank-locked originals directly and never use third-party PDF-unlock websites.

### 8.3 Deterministic Extraction Quality Gates
- **D4 Bank Parsing:**
  - Derive `Dr`/`Cr` solely from balance deltas (`prev_bal + amt == bal` → Credit; `prev_bal - amt == bal` → Debit; neither → row fails).
  - Balance chain is the master gate (catches dropped decimals, missing commas, flipped signs at the exact row).
  - Net out own-money movements before turnover/digital-share metrics: FD/MOD sweep & reverse-sweep credits, FD closure/interest, own-account transfers, loan disbursals, paired debit-reversal credits, cheque returns. Keep every row listed and tagged — never delete.
  - Amount parser accepts Indian (`1,50,000.00`) and Western (`150,000.00`) grouping, `Dr`/`Cr` suffixes, and `-` or `(brackets)` for negatives; reject malformed digit grouping instead of guessing.
- **D11 / D14 & ITR-4 Accounting Gates:**
  - Every subtotal/total must equal the sum of its line items (mirroring CBDT ITR-4 validation rules).
  - Capital is the balancing figure; enforce `capital >= 0`, and when prior-year D11 exists, check `closing_capital ~= opening_capital + net_profit - drawings`.
  - Under 44AD, enforce `declared_profit >= rate_digital_receipts * digital + rate_other * cash` turnover (portal rejects lower profit).
- **Plausibility Checks (Soft — Read-Back Confirm):** Flag `rules.checks.outlier_factor_low`/`outlier_factor_high` outliers vs bank credits, GST, or spoken estimates; age `< rules.checks.min_borrower_age` → block; `> rules.checks.confirm_elderly_age` → confirm; PAN 5th char vs surname mismatch → soft warning only.
- **Verification State:** Mark extracted document `"verified"` **only** when structural checks pass, OR text layer agrees with rendered OCR, OR the borrower confirms via read-back; otherwise save `"unverified"` with the failing check recorded. Never silent.

---

## 9. Voice, Number Parsing/TTS & Cheap-Phone UI Standards

### 9.1 Read-Backs, Corrections & Number Handling
- **Universal Read-Back:** Every financial document ends with a voice summary (numbers spoken as words) **and** matching text digits, followed by 3 actions (`messages.readback_financial_3btn`: Yes / Badlo / Phir suno).
- **`"Badlo"` Correction Flow:** First run NLU on the user's natural-language reply (`messages.badlo_field_ask`); if it identifies `(field, value)`, update and read back **only that field**. Otherwise present a field list (up to `rules.whatsapp_limits.list_rows_max_total` rows; two-level section → field picker for larger docs).
- **Mandatory Money Confirmation & STT Gating:** Money fields are **always** read back regardless of confidence. Re-ask whenever parsing fails, two competing numbers are heard, the value falls outside plausible bands from other docs, or STT confidence `< rules.speech.stt_confidence_threshold` (initial threshold tuned per language from production logs).
- **Table-Driven Number Parser & Spoken TTS:**
  - Data-driven tables per language (`rules.speech.number_words_tables`): scale words (`hazaar` / `lakh` / `crore`), fractions (`sava`, `saade`, `paune`, `dedh`, `dhai` and equivalents across all `rules.flow.languages`), native Unicode digits, and mixed forms. Ranges prompt for a single number.
  - **TTS Rule:** Never feed raw digit strings to TTS. Convert amounts to Indian-system spoken words using a `1–99` lookup table per language ending with the currency word (`"rupaye"` / localized equivalent).

### 9.2 6-Language WhatsApp Limit CI
- CI checks every message/template across all `rules.flow.languages` counting **Unicode code points** against `rules.whatsapp_limits` (`button_title_max_chars`, `list_row_title_max_chars`, `list_row_description_max_chars`, `header_footer_max_chars`, `body_text_max_chars`, `list_body_max_chars`) **plus** one real staging Meta Cloud API send per language.
- If **any** language overflows `button_title_max_chars` at a step, switch that step to a **list message across all languages**. Never truncate labels with `"..."`. Native speakers write short labels during review.

### 9.3 Cheap-Phone `/try`, `/s/{token}`, and `/sim/filing` UX
- **`/try` Voice Recording:** Tap-to-start / tap-to-stop (never hold-to-record), visible live timer, cancel button, auto-stop at `rules.ui.max_recording_seconds`, clips `< rules.ui.min_recording_seconds` return `messages.silent_audio_try`. Select codec via `MediaRecorder.isTypeSupported`: `audio/webm;codecs=opus` → `audio/mp4` fallback; server transcodes all inputs to canonical WAV/OGG before STT. Detect mic errors by calling `getUserMedia` directly (not User-Agent sniffing); on failure show `messages.try_mic_help_chrome_safari` 2-step visual guide + `"Or just send a voice note in our chat"`.
- **Photo Uploads:** Resize client-side to `~rules.ui.photo_max_long_side_px` long edge, JPEG quality `~rules.ui.photo_jpeg_quality`, fix EXIF orientation, convert HEIC → JPEG (no hard KB ceiling that degrades bill small print). Chunked/resumable upload with client `message_id`, server deduplication, real progress indicator, and `"saved"` badge only after server ack.
- **`/s/{token}` & `/sim/filing` Accessibility:** `"Suno"` audio button (`messages.suno_button_label`) on every page in the profile's language (tap-triggered only, no autoplay; single `<audio>` element chaining clips). Tap targets `>= rules.ui.min_tap_target_px`, body text `>= rules.ui.min_body_font_px`, zero horizontal overflow at `rules.ui.min_viewport_width_px` and `rules.ui.max_font_scale_percent`, icon + text on every control, zero hover-only interactions, system Indic fonts (no heavy web-font downloads), compact JS bundle, cached last-known status for dropped connections.
- **Device Test Matrix:** Verified on a low-cost Android device, WhatsApp in-app browser, Android Chrome, Samsung Internet, and iOS Safari.

---

## 10. Delivery Schedule & Lane Architecture (`H0–H48`, Freeze at `deadline - 8h`)

- **Freeze Rule:** Feature freeze at `H40` — or **`deadline - 8 hours`** if the real submission deadline is earlier than 48 hours. After freeze, accept only fixes required for the golden path to pass.
- **H0–H3 Contracts First (Blocks Parallel Lanes):**
  1. Canonical spec (this file) + `data/*.json` schema/rule/threshold updates + DB migrations (`profiles`, `cases`, `documents`, `document_files`, `consents`).
  2. Adapter interfaces & fixtures for ERI, AA, UIDAI QR, GST, Udyam, UDIN, WhatsApp Flows, and templates.
  3. Fixtures for all personas (Dada ji passbook, partnership switch, NRI partner, CC/OD, sweep/MOD, tampered PDF, Sahayak, first-time filer).
  4. External kickoffs: AA sandbox signup, Meta test + spare-SIM demo number + draft Flow, WAIT template submissions in all languages, UIDAI OVSE application.
- **H3–H20 Parallel Lanes (1 Worktree/Branch Each, Feature-Flagged):**
  - **Lane 0 (WhatsApp Cloud API — never mocked):** live webhook, media download, send queue, utility templates, WhatsApp Flow password capture, `/try` parity.
  - **Lane A (Conversation):** language-first S0 + invariant `trust_line`, financial read-backs + `"Badlo"` field picker, table-driven number parser + words TTS, burst buffer, per-user send queue, 6-language code-point CI.
  - **Lane B (Documents):** D4 balance chain + delta `Dr`/`Cr`, sweep/MOD/self-transfer netting, CC/OD out-of-order checks, multi-photo passbooks, PDF forensics + `L1–L4` provenance, bank-format password unlock, Aadhaar QR verify + in-process masking.
  - **Lane C (Tax/Rules):** ITR-4 exclusions + routing, 44AD digital/cash split, 87A marginal relief, firm flat rate, 234A/B/C/F, two-window + directional turnover checks, CBDT validation gates, D11/D14 drafts + 4 FY-end voice questions, projected BS.
  - **Lane D (Identity/Security):** multi-profile + PIN lock, Sahayak mode + agent throttle, `/s/{token}` `wa.me` session confirm, `consents`, PII-free DPDP logging, field encryption, LLM/OCR PII tokenisation, `/sim/filing` scoping + `/admin` SSO/audit.
  - **Lane E (Integrations):** ERI spec-mock, AA sandbox client, GST/Udyam/UDIN/MCA live-with-fallback adapters, WAIT template scheduler, `Live`/`Sandbox`/`Spec-mock` badges.
  - **Lane F (Web):** `/try` cheap-phone UX (iOS Safari + Android WebView), `/s/{token}` & `/sim/filing` with `"Suno"`, lender handoff view with `L1–L4` provenance badges, `/admin` dashboard.
  - **Lane G (QA/Demo):** golden-path E2E test, all persona tests, `trust_line` + label CI, judge script.
- **H20–H48 Integration, Freeze & Rehearsal:**
  - `H20–H22` **Integration 1:** Golden path passes end-to-end **on real WhatsApp** (Dada ji, Hindi, passbook → ITR-4 draft → read-back → lender handoff).
  - `H22–H36` **Depth:** All 6 languages, all personas, edge cases.
  - `H36–H40` **Integration 2 + Bug Bash** → `H40` (or `deadline - 8h`) **Feature Freeze**.
  - `H40–H46` Deploy, polish, backup video of real WhatsApp + `/try`, finalize judge script.
  - `H46–H48` Rehearse twice on cheap Android + iOS Safari.

---

## 11. Additional Acceptance Examples (Extending Section 5)

| Given | Observable outcome |
|---|---|
| A new user sends a Hindi voice note as their first message | Auto-detect path replies with one message containing `greeting` + `trust_line` + Hindi confirmation `[Haan]` `[Bhasha badlo]`, then S0 in ≤ `rules.flow.s0_max_messages` messages. |
| A user sends a Print-to-PDF bank statement where balance math reconciles and no tampering is found | Tagged `L3 (unverified_reprint)` for draft analysis + `W_PDF_UNVERIFIED_REPRINT` (`INFORM`); blocked from lender handoff until `L1` or `L2` is supplied. |
| A user sends an edited bank PDF where one row breaks `prev_bal ± amt == bal` | Neutral verification error (`messages.pdf_tamper_neutral_fail`) emitted; figures never feed ITR or trigger `W_BOUNCES`/`WAIT`; case flagged internally without exposing detection heuristics. |
| A tailor has a CC/OD account in `Dr` balance with monthly `"INT"` debits and regular credits | Negative balance is never flagged; sanctioned limit counts as existing running debt in Q4/D12; SMA-1/SMA-2 alerts fire only on RBI out-of-order criteria (`W_CC_OD_OUT_OF_ORDER`). |
| A proprietor snaps multiple passbook/bill photos + 1 Hindi voice note in a burst | Media downloads immediately; single batch closes after `rules.flow.burst_batch_silence_seconds`; voice caption attaches; 1 grouped read-back flags blurry pages without interrupting per photo. |
| Two brothers share one phone (`wa_id`) and apply for separate businesses | Two PIN-locked `profiles` exist under `wa_id`, each pointing to its own `(case_id, pan)`; `"Kiske liye loan hai?"` runs before sensitive read-backs. |
| An unregistered `wa_id` uploads more than `rules.security.max_unrelated_pans_unregistered` unrelated PANs and mentions a fee | Account throttled, sensitive outputs hidden, instructed to register as Sahayak or have borrowers message from their own phones. |
| A judge opens `/try` on iOS Safari or WhatsApp in-app browser | `MediaRecorder` uses `audio/mp4` fallback on Safari; WhatsApp in-app browser detects `getUserMedia` failure and shows visual Chrome/Safari switch guide + chat fallback. |

---

## 12. `H0–H3` Initial Seed Values (`data/*.json` Keys to Populate Before Lanes A–G)

> **Single-Source-of-Truth Rule:** Populate these keys into `data/*.json` during `H0–H3` contracts first. Once populated, `data/*.json` is the sole authority; code and tests must read keys via `app/content/` and never duplicate these values inline.

1. **`data/rules.json`:**
   - `itr.by_tax_year["2025-26"]` & `["2026-27"]`: `act_name` (`"Income-tax Act, 1961"` / `"Income-tax Act, 2025"`), `fy_end_date` (`"03-31"`), `itr4_due_date` (`"2026-08-31"` / `"2027-08-31"`), `belated_deadline` (`"2026-12-31"` / `"2027-12-31"`), `itr4_total_income_limit` (`5000000`), `max_house_properties` (`2`), `ltcg_112a_exempt_limit` (`125000`), `agri_income_itr4_limit` (`5000`), `mandatory_filing_triggers` (`{"turnover": 6000000, "tds_tcs": 25000, "current_deposits": 10000000, "savings_deposits": 5000000}`), `new_regime` (slabs + `basic_exemption`: `400000`, `old_regime_basic_exemption`: `250000`, `rebate_87a_max`: `60000`, `rebate_87a_income_limit`: `1200000`, `marginal_relief`: `true`, `cess`: `0.04`), `interest_and_fees` (`s234a_monthly_rate`: `0.01`, `s234b_monthly_rate`: `0.01`, `advance_tax_min_percent`: `90`, `s234c_44ad_rate`: `0.01`, `s234c_44ad_due_date`: `"03-15"`, `advance_tax_threshold`: `10000`, `s234f`), `presumptive_44ad` (`rate_digital_receipts`: `0.06`, `rate_other`: `0.08`, `due_date`: `"2026-08-31"` / `"2027-08-31"`), `presumptive_44ada` (`rate`: `0.50`).
   - `loan.projected_years_working_capital`: `1`.
   - `gst.due_dates`: `monthly_3b_day`: `20`, `qrmp_3b_days`: `[22, 24]`, `cmp08_day`: `18`, `gstr4_month_day`: `"04-30"`.
   - `checks`: `bank_vs_gst_warn_above_percent`: `25`, `bank_vs_gst_inform_below_percent`: `50`, `gst_vs_itr_warn_tolerance_percent`: `10`, `pnl_vs_itr_tolerance_rupees`: `100`, `cc_od_sma1_days`: `30`, `cc_od_sma2_days`: `60`, `cc_od_out_of_order_days`: `90`, `outlier_factor_low`: `0.1`, `outlier_factor_high`: `10`, `min_borrower_age`: `18`, `confirm_elderly_age`: `80`.
   - `flow`: `s0_max_messages`: `2`, `d4_window_months`: `6`, `bounce_wait_nudge_months`: `[3, 6]`, `burst_batch_silence_seconds`: `20`, `send_queue_spacing_seconds`: `6`, `send_queue_retry_code`: `131056`.
   - `speech`: `stt_confidence_threshold`: `0.75`, `number_words_tables` (1–99 + scale words + fractions for `hi`, `en`, `gu`, `mr`, `ta`, `te`).
   - `security`: `status_session_minutes`: `15`, `status_token_hours`: `24`, `token_entropy_bits`: `128`, `pin_digits`: `4`, `aadhaar_masked_prefix_digits`: `8`, `max_unrelated_pans_unregistered`: `3`, `audit_log_retention_days`: `365`, `dpdp_effective_date`: `"2027-05-13"`.
   - `whatsapp_limits`: add `header_footer_max_chars`: `60`, `list_body_max_chars`: `4096`.
   - `pdf_passwords.bank_formats`: consented deterministic unlock templates (e.g. SBI emailed statement: last 5 mobile digits + `DDMMYY`).
   - `ui`: `max_recording_seconds`: `60`, `min_recording_seconds`: `1`, `photo_max_long_side_px`: `2000`, `photo_jpeg_quality`: `0.8`, `min_tap_target_px`: `48`, `min_body_font_px`: `18`, `min_viewport_width_px`: `320`, `max_font_scale_percent`: `200`.
2. **`data/messages.json`:**
   - Update `trust_line` to add OTP-channel safety (`"OTP सिर्फ़ इसी चैट में, कभी कॉल पर नहीं"` / `"OTP only in this chat, never on a call"`).
   - Remove `"forward this message"` from `helper_share`.
   - Add: `lang_autodetect_confirm`, `profile_select_ask`, `role_owner_or_helper_ask`, `scam_guard_notice`, `is_this_real_flag`, `d11_voice_q1`..`d11_voice_q4`, `readback_financial_3btn`, `badlo_field_ask`, `batch_burst_summary`, `pdf_tamper_neutral_fail`, `passbook_analysis_only_aa_offer`, `silent_audio_try`, `try_mic_help_chrome_safari`, `suno_button_label`, `evc_or_itrv_fallback`.
3. **`data/warnings.json` & `data/whatsapp_templates.json`:**
   - Update `W_LOW_BANK_USE`, `W_BALANCE_SHEET_MISSING`, `W_TURNOVER_MISMATCH`, `W_GST_RETURNS_MISSING`; add `W_CC_OD_OUT_OF_ORDER`, `W_TRADE_NAME_UNLINKED`, `W_PDF_UNVERIFIED_REPRINT`, `W_ITR4_INELIGIBLE_CA`.
   - Align `WAIT` opt-in & check-in templates to `W_LOW_BANK_USE` monthly vs `W_BOUNCES`-only month-3/month-6 nudges.
