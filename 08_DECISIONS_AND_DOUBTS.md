# Decisions and doubts

## Kriti's answers (28 Nov)

| Topic | Decision |
|---|---|
| The 13 documents | General documents, the same for every business type; P&L added as a separate 14th |
| Business type | A tap as the fifth question, right after Q4; no proof at that point |
| Where the proof is asked | In the ITR stage: Aadhaar, then PAN, then the document proving the business type |
| Proof documents | The business's own (firm's deed / PAN / GST / registration; LLP's COI / agreement / LLPIN; company's COI / CIN / PAN / MOA and AOA together). Only for recognising the type; one per type is enough to identify |
| Bank's extra proof | Collected right there in the ITR stage, not just told: a second proof for a proprietor; the full set for a firm, LLP or company |
| AOA | Collect both MOA and AOA from every company |
| Business PAN-related records | Accept his own PAN or an ITR showing business income |
| Tap and document disagree | Show an error; say which type the document belongs to; offer to switch with a yes button |
| Balance sheet | Audited is not mandatory: audited, unaudited CA-signed, or unaudited unsigned are all accepted |
| P&L | A separate 14th document |
| Filing scope | Prototype works for all four types. Proprietors and unaudited firms: we file. Companies and audited firms: their choice, their CA or us with their DSC |
| Agriculture | Not just Mudra: route by the purpose of the loan; crop loans go to Kisan Credit Card |
| Machine quotation | Told in advance and collected |
| Running loans | Asked in Q4 and double-checked against EMIs in the bank statement |
| Partners' / directors' KYC and Board resolution | Told in advance and collected |
| First-time filers | He registers himself on the income tax portal with our steps; we never register him (no automated bot behaviour) |
| Missing GST returns | Guide him to file them with his GST practitioner |
| Deletion | 7 days after he says the loan was approved, or after 90 days of silence (and whenever he asks) |
| Languages | Hindi, English, Gujarati, Marathi, Tamil, Telugu, with mixed speech |
| Timing line | Fixed: "if you want to apply in the next 20 days, start these today" |
| Trust line | At the very start: greeting, then "हम आपसे कभी पैसे नहीं माँगेंगे" |
| Name | UdyamVani |
| Live link | A browser version of the same chat: record a voice note, hear the reply |
| Round 2 | Own idea; one submission by 30 Nov 11:59 pm: public GitHub repo, YouTube demo, pitch deck, live link optional bonus |

## Still open

| # | Question | Default used |
|---|---|---|
| 17 | Talking modes for the three age groups: ask "how do you like to talk?" at the start, or start normal and slow down when he struggles? | Ask at the start, and offer slow mode after repeated trouble |

## Not real in two days

- ITR filing through the Type 2 API (needs ERI registration and approval): simulated with the same steps.
- His approval of our request on the portal and Aadhaar OTP / DSC e-verification: simulated on the Filing simulation page.
- Bank statements through the Account Aggregator system (the receiving side must be RBI / SEBI / IRDAI / PFRDA regulated): PDF uploads instead.
- JanSamarth and Kisan Credit Card: links and spoken instructions; no API.
- WhatsApp: the test number reaches only the testers added in the app; templates need approval; a real launch needs business verification. The browser chat covers judges.

## Doubts to check during the build

- Entity PDF passwords (firm / company ITR acknowledgement, AIS): expected PAN + date of incorporation; confirm on the first real file.
- PAN-Aadhaar link status: no public API used; ask him, or show the portal's "Link Aadhaar Status" steps.
- Extraction quality on handwritten bill photos: the voice-caption read-back is the safety net.
- Speech accuracy in all six languages on noisy voice notes: test before choosing a provider.
- Translations of the four generated languages: a native speaker checks each before the demo.
- The name UdyamVani shares "Udyam" with the government's Udyam registration portal. Kriti to decide whether the greeting, the status page and the deck should say plainly that UdyamVani is not a government service (not added yet).

## Not in the prototype (later)

- Real ERI integration and audit trail.
- CA marketplace for audits and DSC.
- Projected balance sheet and project report generator.
- More languages and dialect testing.
- A bank-side view, with his consent.
