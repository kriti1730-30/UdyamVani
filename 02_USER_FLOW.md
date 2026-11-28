# User flow, step by step

Message ids are in data/messages.json, warnings in data/warnings.json, document codes in data/documents.json, business types in data/business_types.json.

## How every step is delivered (voice first)

1. A voice note in his language (text-to-speech of the message), sent as a WhatsApp voice message (`voice: true`); in the browser chat, an audio bubble.
2. Right after it, the same words as text with reply buttons (up to 3) or a list (4 or more options).
3. He answers by voice, typing or tapping. A voice answer is transcribed, matched to one of the expected answers, and read back before saving when it is an amount, a number, a name, a date, or a choice that changes the path.
4. Not understood: `didnt_understand_1`; again: `didnt_understand_2` with buttons; still failing: `slow_mode_offer` and `helper_share`.
5. He can say any time: repeat, slower, where are we (`status`), help, later (`pause`), change language (`language_ask`), delete my data (`delete_request_confirm`).

## Stages

| Stage | Name | Ends when |
|---|---|---|
| S0 | Start | Greeted, trust line said, consent given, language and talking mode set |
| S1 | Five questions | Q1-Q5 answered and confirmed; loan route decided |
| S2 | Plan, told in advance | He has heard every paper he will need and taps to start |
| S3 | ITR stage: papers | Aadhaar, PAN, business-type proof, bank documents for his type, the 14 documents, the quotation if needed |
| S4 | Checks and warnings | Health check and matching done; warnings told |
| S5 | ITR stage: filing | ITR filed and e-verified (simulated), or filed by his CA |
| S6 | Loan-ready | No blocking warning left; JanSamarth link sent |
| S7 | After | Reminders, outcome, wait countdown, deletion |
| WAIT | Banking-history wait | 6 months pass; fresh statement rechecked |

## S0 Start

| Step | He hears / sees | We save | Next |
|---|---|---|---|
| 0.1 | Any first message from a new number | `wa_id`, first name, language detected from his message | 0.2 |
| 0.2 | `greeting`, then `trust_line` (once, here only), then `welcome`, then `trust_promise` | | 0.3 |
| 0.3 | `consent_ask` [हाँ, शुरू करें] [पहले समझाइए] [बाद में] | `consent_at` | explain: `explain_more`, back to 0.3; later: `later_ok` |
| 0.4 | `language_confirm` [हाँ] [भाषा बदलें]; change → `language_ask` (6 languages) | `language` | 0.5 |
| 0.5 | `mode_ask` [जल्दी-जल्दी] [बोलकर, आराम से] [धीरे, एक-एक कदम], then `lang_note` | `mode` | S1 |

## S1 Five questions

| Step | He hears / sees | Read-back | We save | Branches |
|---|---|---|---|---|
| 1.1 | `q1_sector` (list of 4) | if voice | `sector` | agriculture → 1.2a |
| 1.2 | `q2_purpose` [मशीन या सामान] [माल और रोज़ का खर्च] [दोनों] | `q2_readback` | `loan_type` | term / composite: the quotation L1 will be needed |
| 1.2a | Agriculture: `q2_purpose_agri` [फ़सल के लिए] [पशुपालन, मछली आदि] [दोनों] | if voice | `agri_purpose` | crop: `agri_crop_kcc` (W_AGRI_CROP), then `agri_also_business`: no → `agri_end` (end, no papers); yes → 1.2. Allied: → 1.2 (Mudra covers it). Both: `agri_crop_kcc`, then 1.2 for the allied part |
| 1.3 | `q3_amount` (voice; list as fallback) | `q3_readback` | `amount`, `category` | above ₹20 lakh: `q3_above_mudra`, route = other JanSamarth business loans, continue. Tarun Plus: `q3_tarun_plus_info` |
| 1.4 | `q4_history` (list: never / repaid / running now / had trouble) | if voice | `loan_history` | running: `q4_running_note`; trouble: `q4_trouble_followup`; repaid, running, trouble → D12 will be collected |
| 1.5 | `q5_business_type` (list: sole proprietorship, private limited, LLP, partnership); just a tap, no papers | if voice | `business_type` | if he says "one person company": company + `bt_opc_note` |

## S2 Plan, told in advance

| Step | He hears / sees | Notes |
|---|---|---|
| 2.1 | `plan_summary` (Mudra) or `plan_summary_other` (above ₹20 lakh) | category and loan type |
| 2.2 | `plan_docs_list` | The 14 documents in order (D7-D8 marked "if you have GST", D12 included if Q4 is not "never") |
| 2.3 | `plan_business_docs` | The bank documents for his type from business_types.json `bank_set` (for example, for a company: COI, company PAN, MOA, AOA, Board resolution, each director's Aadhaar and PAN) |
| 2.4 | `plan_quotation` | Only for term / composite loans |
| 2.5 | `plan_timing` | "If you want to apply in the next 20 days, start these today": Aadhaar, PAN, business proof, previous ITR, bank statements |
| 2.6 | `plan_bank_will_ask` | Inform-only items from documents.json `bank_also_asks_inform_only` |
| 2.7 | `plan_start_ask` [शुरू करें] [बाद में] | later: `pause`; the pending reminder nudges him after 3 days |

## S3 ITR stage: papers

Order (locked): Aadhaar, PAN, one business-type proof, the bank documents for his type, then D3 to D14, then L1.

### 3A Identity (the person's own)

| Step | He hears / sees | On a file | If "I don't have it" |
|---|---|---|---|
| 3.0 | `itr_stage_intro` | | |
| 3.1 | `d1_ask` [कैसे निकालें?] [मेरे पास नहीं है] | Masked e-Aadhaar PDF (password: first 4 letters of name in capitals + year of birth) or photo; keep last 4 digits; `d1_received` | `d1_dont_have` |
| 3.2 | `d2_ask` | e-PAN PDF or photo; PAN format, 4th letter, name and date of birth vs Aadhaar (W_NAME_DOB_MISMATCH), link status (W_PAN_INOPERATIVE); `d2_received` | `d2_dont_have` (Instant e-PAN) |

### 3B Business type: one proof, then the bank documents (the business's own)

| Step | He hears / sees | Then |
|---|---|---|
| 3.3 | `bt_proof_ask_<type>` (his type's list + "none") | He taps which one he has → `bt_proof_send` |
| 3.4 | He sends the file, or says / types the number (GSTIN, CIN, LLPIN, Udyam number) | Recognise the document and its type. Matches: `bt_proof_ok` (with the ITR form). Belongs to another type: `bt_proof_wrong_type` [हाँ, बदल दीजिए] [नहीं, दूसरा भेजूँगा]; yes switches the type and continues with that type's lists |
| 3.5 | "None of these": sole proprietor `bt_none_sole_prop` (help him register on Udyam, free); others `bt_none_other` | Resume at 3.3 |
| 3.6 | Bank documents for his type, collected right here: sole proprietor `bank_set_sole_prop` (a second proof; his PAN doesn't count); partnership `bank_set_partnership`; LLP `bank_set_llp`; company `bank_set_company` | Then item by item with `bank_set_next_item`, skipping what he already sent; partners / designated partners / directors with `kyc_person_ask` (Aadhaar + PAN each, [सब भेज दिए] when done); Board resolution with `board_resolution_help` if he doesn't have it; unregistered firm: `firm_not_registered` (W_FIRM_NOT_REGISTERED). Missing items: W_SECOND_PROOF_MISSING / W_BANK_SET_INCOMPLETE |
| 3.7 | `bank_set_done` | 3C |

### 3C The 14 documents (same list for every type; the business's own)

Loop for each of D3 ... D14:

1. Applies? D7-D8 only if he has GST; D12 only if Q4 is not "never" (or EMIs appear in D4). Not needed: `skip_not_needed`.
2. Ask: the document's `ask` message with [कैसे निकालें?] and the "don't have" button.
3. [कैसे निकालें?]: the `how` message; slow mode sends one step per voice note and waits for "हो गया".
4. On a file: download; PDF encrypted → try the derived password (rules.json `pdf_passwords`), else `doc_password_ask` (3 tries, never stored).
5. Recognise it; wrong one: `doc_wrong`; unreadable: `doc_unreadable`.
6. Extract the fields; run the checks; raise warnings at once (short form).
7. `<doc>_received` + `doc_received_progress`; then `next_doc_advance` for the next paper.
8. "Don't have": the document's help path, then the next document; it stays open on his checklist.

Specific branches:

- D3 "didn't file": `d3_dont_have`; firm / LLP / company also W_ENTITY_NOT_FILED. We file in S5.
- D4: a sole proprietor sends both personal and business account statements (`d4_whose_sole_prop`); others the business's current account (`d4_whose_entity`). Run the health check, play `d4_health_summary`. Double check loans: EMIs vs Q4 → `running_loan_mismatch` if they disagree.
- D6: AIS and TIS together; if TIS arrives here, D13 is done.
- D7 "GST नहीं है": `d7_no_gst` (W_GST_NOT_REGISTERED), skip D7 and D8. Composition registration → D8 as `d8_ask_composition`.
- D8: after extraction `d8_received` (CGST, SGST, IGST) and, the first time, `d8_tax_heads_explain`. Missing returns: `d8_dont_have` (guide him to file with his GST practitioner).
- D9, D10: many photos, each read back (`d9_received`, `d10_received`), [सारे भेज दिए] closes.
- D11: `d11_ask` (audited or unaudited, CA-signed or not, all accepted; if the P&L comes with it, D14 is done). "Don't have": `d11_dont_have` → draft balance sheet and P&L marked "draft, not audited".
- D12: `d12_ask` for each earlier or running loan; check overdue / NPA, EMI vs bank, Tarun repaid for Tarun Plus.
- D14: `d14_ask` unless it came with D11.

### 3D Loan documents

- L1 (term / composite loans): `l1_ask`; `l1_received`; "don't have": `l1_dont_have`.

## S4 Checks and warnings

1. `checks_intro`.
2. Each open warning by bucket: fix `warn_fix`, wait `warn_wait`, inform `warn_inform`, with why / where / fix. Slow mode: one per message.
3. None: `all_clear`.
4. A wait warning: S5 still runs if the ITR is needed, then WAIT.

## S5 ITR stage: filing

| Step | He hears / sees | What happens |
|---|---|---|
| 5.1 | `itr_intro` with the form; sole proprietor and partnership: `itr_books_ask` (presumptive ITR-4 or not) | |
| 5.2 | Company, or audited firm / LLP: `itr_filer_choice` [मेरा CA भरेगा] [आप भरिए, DSC है] [DSC नहीं है] | CA files: `itr_ca_files`, send his checklist PDF; wait for the acknowledgement as D3 next year and continue to S6. No DSC: `itr_dsc_needed`, W_DSC_NEEDED. We file: 5.3 |
| 5.3 | `itr_login_check` [हाँ, है] [नहीं है] [पता नहीं] | No / not sure: individual `itr_register_guide` (he registers himself, step by step); firm / LLP / company `itr_register_entity`; then `itr_register_done_ask` |
| 5.4 | `itr_consent_ask` [अनुरोध भेजिए] [बाद में] | Simulated add client with PAN and date of birth / incorporation |
| 5.5 | `itr_consent_sent` | "Filing simulation" page shows the request with Approve. Day 5: `itr_consent_reminder`; day 7: `itr_consent_expired`, resend |
| 5.6 | `itr_consent_approved` | Prefill (simulated) + his papers; reconcile 26AS, AIS/TIS, GST, P&L, bank |
| 5.7 | Presumptive: `itr_44ad_warning`; belated year: `itr_late_fee_info` | |
| 5.8 | `itr_summary_readback` [हाँ, भर दीजिए] [पहले बदलना है] | "Change": he says what is wrong; back to that figure |
| 5.9 | `itr_filed` | Validate and submit (simulated) |
| 5.10 | `itr_everify_ask` (Aadhaar OTP on the simulation page) or `itr_everify_dsc` | Reminders day 20 and 27: `itr_everify_reminder` |
| 5.11 | `itr_verified` + acknowledgement PDF marked "SIMULATED" | Kept as next year's D3; sent to him |

## S6 Loan-ready

Loan-ready when every applicable paper is verified or not applicable, no fix or wait warning is open, and the ITR (if needed) is filed and verified.

| Step | He hears / sees |
|---|---|
| 6.1 | Mudra: `loan_ready` with the Mudra page; above ₹20 lakh: `loan_ready_other` |
| 6.2 | `status_link` |
| 6.3 | `ask_applied` [अप्लाई कर दिया] [अभी नहीं] [मदद चाहिए]; applied: `applied_ok`; help: `helper_share`, repeat 6.1 slowly |

## S7 After

| Trigger | He hears / sees |
|---|---|
| Day 1 of each month | Template `monthly_loan_update` → tap → `monthly_update` [लोन मिल गया] [अभी रुका है] [मना हो गया] |
| Loan approved | `sanctioned_congrats`, `deletion_notice`; delete 7 days later → `data_deleted` |
| Pending | `pending_where`; classify into a bucket |
| Refused | `rejected_ask_reason`; classify; bucket message |
| New stage reached | `stage_change` (template outside the window) |
| Paper pending 3 days | Template `pending_document` |
| Deadlines | Belated ITR (1 and 20 Dec), consent day 5, e-verify days 20 and 27 |
| 90 days of silence | Delete → `data_deleted` |
| He asks to delete | `delete_request_confirm` → delete → `data_deleted` |

## WAIT

Entered from W_BOUNCES, W_PAST_LOAN_TROUBLE or W_LOW_BANK_USE: `warn_wait` once, then monthly `wait_countdown` (+ `bank_share_monthly` if he sends that month's statement); month 6: `wait_done` → fresh statement → recheck → S6.

## Our site

- `/s/{token}` status page (his language): stage, checklist (done / pending / not needed / help path), open warnings with why-where-fix, next step, loan link. First name only.
- `/try` browser chat (live link for judges): same engine, record and play voice, buttons, file upload, `web_demo_banner`, a `web_demo_paper_button` on each paper step that fills clearly labelled demo data; sessions deleted after 24 hours.
- `/sim/filing` "Filing simulation": pending requests with Approve, the OTP, the simulated acknowledgement. No government names or logos.
- `/admin` dashboard: users, timeline with transcripts, papers and extracted fields, warnings, ITR state, reminders, fast-forward one month, approve consent, reset user.
