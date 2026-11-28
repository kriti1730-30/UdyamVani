# Warnings, checks, reminders and deletion

## Three buckets (locked)

| Bucket | When | What we do | Message |
|---|---|---|---|
| Fix | Stalled on financial documents | We help him fix or make the document; the ITR we file | `warn_fix` |
| Wait | Poor banking history | He repays and waits about 6 months; we count down monthly | `warn_wait` |
| Inform | Any other reason | We tell him why, where, and who handles it | `warn_inform` |

Every warning says why, where and what to do. Full list with triggers: data/warnings.json.

## 6-month bank health check (D4)

For a sole proprietor, on both personal and business accounts.

| Measure | How | Warning |
|---|---|---|
| Period | The last 6 full months | W_DOC_PERIOD_OLD (fix) |
| Bounces | EMI / cheque / NACH / ECS returns | any → W_BOUNCES (wait) |
| Running loans (double check, locked) | Regular debits to a lender vs his Q4 answer | they disagree → `running_loan_mismatch`, W_RUNNING_LOAN_FOUND; a loan → D12 |
| Money coming in | Average monthly credits; UPI / NEFT / IMPS / cash | |
| Share of sales in the bank | Digital credits ÷ his stated or invoiced sales | under 30% → W_LOW_BANK_USE (wait) |
| Match with declared turnover | Bank vs GST vs ITR vs P&L | over 10% apart → W_TURNOVER_MISMATCH (fix) |

Spoken summary `d4_health_summary`; monthly during a wait `bank_share_monthly`.

## Other checks

- Business-type proof belongs to the type he tapped (W_TYPE_MISMATCH → error and switch offer).
- Bank documents for his type complete (W_SECOND_PROOF_MISSING, W_BANK_SET_INCOMPLETE, W_FIRM_NOT_REGISTERED).
- 26AS entries all in the ITR (W_TDS_NOT_CLAIMED); AIS / TIS items in the ITR (W_AIS_UNREPORTED).
- GSTR-1 vs GSTR-3B (W_GSTR1_3B_MISMATCH); every GST period filed (W_GST_RETURNS_MISSING → guide him to file with his GST practitioner).
- Name and date of birth across Aadhaar, PAN, bank (W_NAME_DOB_MISMATCH); PAN-Aadhaar link (W_PAN_INOPERATIVE).
- Balance sheet and P&L present from ₹2 lakh (W_BALANCE_SHEET_MISSING → draft); a company sending unaudited statements is accepted with an inform note (W_AUDIT_REQUIRED_NO_AUDIT).
- Route checks: crop loans (W_AGRI_CROP → Kisan Credit Card); above ₹20 lakh (W_AMOUNT_ABOVE_MUDRA); Tarun Plus without a repaid Tarun (W_TARUN_PLUS_NOT_ELIGIBLE).

## Loan-ready

Every applicable paper verified or not applicable; no fix or wait warning open; ITR filed and e-verified (or filed by his CA). Inform warnings don't block.

## Reminders (locked: monthly, and when he reaches a new stage)

| Kind | When | In the 24h window | Outside (template) |
|---|---|---|---|
| Monthly loan update | Day 1 each month after S6 | `monthly_update` | `monthly_loan_update` |
| Stage change | Entering S3, S4, S5, S6 | `stage_change` | `stage_change` |
| Pending paper | 3 days without it | the paper's ask message | `pending_document` |
| ITR consent | Day 5 of 7 | `itr_consent_reminder` | `deadline_alert` |
| E-verify | Days 20 and 27 of 30 | `itr_everify_reminder` | `deadline_alert` |
| Belated ITR | 1 Dec and 20 Dec (until 31 Dec 2026) | `itr_deadline_reminder` | `deadline_alert` |
| Wait countdown | Monthly for 6 months | `wait_countdown` + `bank_share_monthly` | `wait_countdown` |
| Wait over | Month 6 | `wait_done` | `stage_change` |
| Next year's ITR | Before the next filing season | `itr_deadline_reminder` | `deadline_alert` |

All in his language. The demo has a fast-forward button.

## After a refusal

`rejected_ask_reason` → his words or a photo of the letter → classify: missing or mismatched papers → fix; CIBIL, bounces, past default, low bank use → wait; anything else → inform (W_BANK_OTHER: why, where, who handles it).

## Deletion (locked)

| Trigger | What happens |
|---|---|
| He says the loan was approved | `sanctioned_congrats`, `deletion_notice`; 7 days later delete, `data_deleted` |
| 90 days with no message from him | Delete, `data_deleted` (template if outside the window) |
| He asks | `delete_request_confirm` → delete → `data_deleted` |

Before deleting, send him the ITR acknowledgement and his status summary. Keep only anonymous event counts. Browser demo sessions are deleted after 24 hours.
