# Tests and demo

## Test data

- The team's own documents only, with each owner's consent; delete after the demo.
- For types the team doesn't have, use the demo-paper button (clearly labelled demo data) instead of making fake government documents.

## Personas (end to end)

[Persona fixtures](fixtures/personas.json) include the interview corrections. For Dada ji, passbook pages support the draft. Handoff requires an original bank statement or consented AA fetch and fresh borrower confirmation. For the Gujarati partnership compare full-year GST taxable turnover excluding tax to ITR. After WAIT, rerun the full S4 checks against six clean months after the last bounce.

| # | Persona | Answers | Expected |
|---|---|---|---|
| 1 | Dada ji, elderly tailor, Hindi, slow mode, noisy voice notes | Service; machine; "do lakh"; never; sole proprietorship | Kishor, term loan; plan includes the quotation. ITR stage: Aadhaar, PAN, proof: Udyam certificate; `bank_set_sole_prop` → "दूसरा नहीं है" → W_SECOND_PROOF_MISSING stays open until we file his ITR, which then counts as the second proof. D3 "नहीं भरा" → W_NO_ITR. D7 "GST नहीं है" → skip D7, D8. D9 bill photos with voice. D11/D14 "don't have" → drafts. L1 quotation. We file ITR-4 (presumptive), `itr_44ad_warning`, `itr_late_fee_info`; login check "नहीं है" → `itr_register_guide`; simulated consent, read-back, file, Aadhaar OTP. Loan-ready → JanSamarth Mudra link |
| 2 | Saree shop, two brothers, partnership, Gujarati | Trading; working capital; "aath lakh"; repaid; partnership | Tarun. Proof: partnership deed. Bank set: firm PAN, registration certificate (not registered → `firm_not_registered`), both partners' Aadhaar and PAN. D8: CGST/SGST + some IGST read back; GST turnover 12% above ITR → W_TURNOVER_MISMATCH. Unaudited balance sheet accepted. We file ITR-5. All spoken in Gujarati |
| 3 | Small manufacturer, private limited company | Manufacturing; both; "baara lakh"; never; private limited | Tarun Plus without a repaid Tarun → W_TARUN_PLUS_NOT_ELIGIBLE (inform). Proof: CIN with PTC. Bank set: COI, company PAN, MOA, AOA, Board resolution (`board_resolution_help`), two directors' KYC. `itr_filer_choice` → "मेरा CA भरेगा" → `itr_ca_files` |
| 4 | One person company, service, Tamil | Service; working capital; "naalu lakh"; never; says "one person company" | Company + `bt_opc_note`. Proof: COI showing OPC. `itr_filer_choice` → "आप भरिए, DSC है" → simulated DSC e-verification. All in Tamil |
| 5 | Engineering LLP, audited, Marathi | Manufacturing; machine; "pandhra lakh"; never; LLP | Proof: LLPIN typed. Bank set: COI, LLP agreement, LLP PAN, designated partners' KYC. Audited → `itr_filer_choice`; "DSC नहीं है" → `itr_dsc_needed` |
| 6 | Kirana owner with a running loan and bounces, Telugu | Trading; working capital; "oka lakh"; running; sole proprietorship | `q4_running_note`. D4 shows the EMI (matches) and 2 bounces → W_BOUNCES (wait) → WAIT; fast-forward 6 months → `wait_done` → fresh statement → clear → loan-ready |
| 7 | Crop farmer | Agriculture; for crops; no other business | `agri_crop_kcc` → `agri_also_business` "नहीं" → `agri_end`; no papers collected |
| 8 | Dairy farmer | Agriculture; livestock; then machine; "teen lakh" | Mudra route continues (allied activity), normal flow |
| 9 | Sweet shop under GST composition | Manufacturing; working capital; "teen lakh"; never; sole proprietorship; proof: GST registration number | D7 shows composition → `d8_ask_composition` (CMP-08, GSTR-4) |
| 10 | Judge on the browser chat | Any | `/try` on a phone browser: records a voice note, hears the reply, taps buttons, uses the demo-paper button through the papers, reaches loan-ready |

## Edge cases

- Silent / 1-second voice note → `silent_audio`.
- Amounts in each language ("dedh lakh", "ek lakh pachaas hazaar", the Gujarati/Marathi/Tamil/Telugu equivalents) → read back; correction updates.
- Mixed speech ("machine ke liye loan chahiye") → term.
- He taps sole proprietorship and sends a partnership deed → `bt_proof_wrong_type` → "हाँ, बदल दीजिए" → partnership lists.
- He says "one person company" → company + `bt_opc_note`.
- PAN sent as the second proof for a proprietor → rejected with the reason in `bank_set_sole_prop`.
- Password-protected AIS opens with the derived password; a bank statement asks for the password once and never stores it.
- Wrong paper, blurry photo, 3 failed passwords.
- Q4 "never" but EMIs in the bank statement → `running_loan_mismatch`.
- Language change in the middle → the next message in the new language; reminders in that language.
- Silent for 3 days → `pending_document`; consent not approved in 7 days → expired → resend.
- Loan approved → `deletion_notice` → 7 days (fast-forward) → deleted; "mera data mita do" → deleted at once.
- Two users at once → no mixing.

## Automated tests

- Feed fixtures/webhook_samples.json through the webhook with mock speech and channel adapters; assert the next message id and saved fields for each step. Same flows through `/web/message`.
- Unit tests: amount parser (6 languages), PAN/GSTIN/CIN/LLPIN/Udyam validators, type recognition, bank set per type, loan route (Mudra / other / KCC), warning triggers, loan-ready rule, who-files rule, reminder scheduling and the 24-hour rule, deletion triggers, translated messages within WhatsApp limits.

## Demo video for YouTube (about 4 minutes)

1. Problem in one line, Dada ji on screen. "He has never filed an ITR."
2. Phone screen: he sends a Hindi voice note. UdyamVani greets him and says "हम आपसे कभी पैसे नहीं माँगेंगे"; reply as a voice note.
3. Five questions in about 40 seconds by voice and taps; the plan with papers in advance and "if you want to apply in the next 20 days, start these today".
4. ITR stage: Aadhaar, PAN, Udyam certificate as proof, second proof; then fast-forward through prepared papers: bank health check by voice, AIS opening with the derived password, "GST नहीं है".
5. Warnings: one fix (no ITR), one inform; why, where, what to do.
6. Filing: login check and the registration guide, consent on the Filing simulation page, read-back, file, Aadhaar OTP, acknowledgement marked simulated.
7. Loan-ready: the JanSamarth link. Fast-forward a month: the monthly reminder template, tap, hear the update.
8. Switch to Gujarati (or Tamil) for one exchange; show a company's bank documents briefly (MOA, AOA, Board resolution) and "my CA will file".
9. The browser chat on a phone: the live link judges can try.
10. Close: what's real, what's simulated, and the trust promise.

## Round 2 checklist

- [ ] Public repo: README, architecture picture, how to run, `.env.example`, no keys, no real documents, no personal data, simulations labelled.
- [ ] YouTube demo (public or unlisted, as the rules allow), link in the README.
- [ ] Pitch deck.
- [ ] Live link: the browser chat on HTTPS, tested on a phone browser.
- [ ] Submit once, before 30 Nov 11:59 pm (aim for the evening, not the last minute).
