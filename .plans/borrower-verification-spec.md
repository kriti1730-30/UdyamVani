> **SUPERSEDED BY [udyamvani-canonical-spec.md](./udyamvani-canonical-spec.md).**
> Retained as historical draft context; its borrower-linkage, ₹30,000 deduplication, and impersonation rules are carried forward in the canonical spec.

# Borrower verification before the loan handoff

Interview design for UdyamVani. Kriti wants an applicant to register a mobile number and email with UdyamVani, connect the account to the correct borrower, and confirm the intended bank contact details before continuing to the final loan step. A trusted relative can help on a shared phone. Give the borrower a short privacy warning when they invite help. A shared device alone does not trigger a block.

## The four loan questions

Open with the greeting and then the trust line, “हम आपसे कभी पैसे नहीं माँगेंगे”. After the existing consent and language steps, the borrower describes the loan by voice or tap. Papers begin later, during ITR preparation. [User flow](../02_USER_FLOW.md)

| Intake question | How the answer is used |
|---|---|
| Q1. What does the business do? | Show all listed sectors: manufacturing, trading, service and agriculture. A borrower describing something else can explain their activity. An unmapped answer needs clarification before assigning a route. |
| Q2. What is the loan for? | Machinery or equipment points to a term loan, day-to-day business needs to working capital, and both to a composite loan. For agriculture, distinguish crop borrowing from an allied activity such as dairy. The crop route leads to Kisan Credit Card. |
| Q3. How much does the borrower need? | Read back the amount. On the Mudra route, identify the amount band: Shishu, Kishor, Tarun or Tarun Plus. Check the prior repaid Tarun condition for Tarun Plus. Above the Mudra range, use the other JanSamarth business-loan route. |
| Q4. What is the borrower's loan history? | Record first-time borrowing, a repaid loan, a running loan, or earlier trouble and what happened. Later, reconcile the answer with bank statements and applicable loan records. |

Q1–Q3 guide the JanSamarth or agricultural route. Q4 adds borrowing history. Q5 then asks the borrower to select their legal business type. The sector describes their work; the legal type determines the proof list, taxpayer and ITR form. At S2, read out the applicable papers before asking the borrower to send them at S3. [Intake catalogue](../data/intake.json) · [Business types](../data/business_types.json)

## Proof options for each of the four business types

In S3, first collect the applicant's Aadhaar and PAN. Then accept any one of the recognition options in the middle column for the type selected at Q5. In the same stage, collect the outstanding items in the bank checklist. Reuse a qualifying document already received. [Kriti's decisions](../08_DECISIONS_AND_DOUBTS.md) · [Proof and bank-set catalogue](../data/business_types.json)

| Legal business type | Options for recognizing the type (choose one) | UdyamVani's bank checklist | ITR path in the prototype |
|---|---|---|---|
| Sole proprietorship | Udyam certificate, GST registration number, shop and establishment licence, or business PAN-related records (owner's PAN or a full ITR showing business income) | Two distinct business-activity proofs from Udyam certificate, GST certificate, shop licence and full ITR showing business income. Count each eligible proof already on file once. | ITR-4 if eligible for presumptive filing, otherwise ITR-3 |
| Partnership firm | Partnership deed, firm's PAN card, firm's GST certificate, or firm's registration certificate | Deed, firm PAN, registration certificate if registered, and each partner's Aadhaar and PAN. Record unregistered status when applicable. | ITR-5, or ITR-4 if eligible for presumptive filing |
| LLP | Certificate of incorporation, LLP agreement, or LLP identification number (LLPIN) | Incorporation certificate, LLP agreement, LLP PAN, and each designated partner's Aadhaar and PAN | ITR-5 |
| Private limited company, including OPC | Certificate of incorporation, corporate identity number (CIN), company PAN if applicable, or memorandum and articles of association (MOA and AOA together) | Incorporation certificate, company PAN, both MOA and AOA, board resolution to borrow, and each director's Aadhaar and PAN | ITR-6 |

For example, a proprietor who sends an Udyam certificate has supplied one eligible bank proof. A shop licence can complete the pair. A proprietor who uses their own PAN for recognition still needs two eligible business-activity proofs. Re-uploading Udyam or sending the same GST registration as a number and a certificate counts once. If the second proof will come from filing, keep that item open until the full return showing business income is available. In a demo, simulated evidence can close only the simulated checklist.

RBI's two-document provision concerns evidence of a sole proprietor's business activity for bank KYC. The bank may exercise discretion to accept one after additional verification. UdyamVani prepares the two-proof checklist. Firms and companies have their own prescribed sets, and the prototype's LLP set is listed above. [RBI commercial-bank KYC directions, paragraphs 30–34](https://rbi.org.in/Scripts/NotificationPreVersion.aspx?Histid=319&id=13141)

## Whose PAN to use

Keep a personal identity for the applicant and a tax identity for the borrowing business. Identify the party a field describes before comparing its value.

| Borrower | Applicant identity (D1 and D2) | Taxpayer for business papers and ITR | Evidence connecting the two |
|---|---|---|---|
| Sole proprietor | Owner's Aadhaar and individual PAN | The same individual PAN | Link the owner to the trade name using the accepted business proof. Reuse the owner PAN. |
| Partnership firm | Applying partner's personal identity | Firm's PAN | Match the firm named in the deed and firm PAN. Check the applicant's role and authority for this application. |
| LLP | Applying representative's personal identity | LLP's PAN | Link the LLP name and LLPIN to its incorporation papers or agreement and PAN. Check the representative's role and authority. |
| Private limited company, including OPC | Applying representative's personal identity | Company's PAN | Link the company name and CIN to its incorporation papers and PAN. Check who the borrowing resolution authorizes. |

An individual PAN has holder code P, a company has C, and firms and LLPs share F. Use the code to catch inconsistencies. The business proof distinguishes a firm from an LLP. Where an accepted record supplies a business PAN, record which document and field supplied it and corroborate it against the bank-set PAN when that arrives. Partners' and directors' personal PANs belong to their individual KYC records. [Income Tax Department PAN guide](https://www.incometaxindia.gov.in/documents/d/guest/1-permanent-account-number-pan-pdf)

## Sequence and release conditions

| Step | What the borrower does | What the service may do |
|---|---|---|
| 1. Loan intake and plan | Answer Q1–Q4 and choose the business type at Q5. | Route the loan and explain the applicable papers in advance. Keep portal contact registration and proof of access separate from the intake answers. |
| 2. Applicant and business | In the first paper steps, provide D1, D2, business-type proof and the relevant bank set. | Check the applicant's name and available birth details. Establish the taxpayer PAN and the applicant's relationship to it. A missing bank-set item can remain open under its existing help path. A missing business PAN holds work that depends on it. |
| 3. Document and contact checks | Continue one paper at a time. Register a mobile and email with UdyamVani and demonstrate access to each before loan confirmation. | Once the expected PAN is established, release each dependent comparison as its other inputs arrive. Check the owner's or representative's portal mobile against a trustworthy record attributable to that person wherever available. Record the evidence and outcome for mobile and email separately. |
| 4. Approval | In the signed-in portal, review the business, amount, purpose and the masked mobile and email intended for the bank. Confirm, correct or decline. | Offer approval only after borrower identity, contact linkage, representative authority where relevant, and existing readiness checks pass. Proposed default is one approval in the portal. Neither newly entered contact receives an actionable loan link. |
| 5. Handoff | Open JanSamarth and apply there personally. | Release the application-specific next step. The prototype records preparation and handoff. Bank submission, receipt of contacts, sanction and disbursal require their own evidence. The ERI filing simulation has separate consent and e-verification. |

**Work that can overlap.** After collection consent, file readability, orientation, page counts, duplicate detection, document classification and OCR of already supplied files can run independently. Treat extracted fields as provisional. For example, the app may spot a missing statement page while the business PAN is unresolved. Financial figures may enter a turnover comparison or a return only after the subject, period and required identifiers have been checked. Independent checks may run concurrently once their inputs pass. On a PAN correction, recheck every dependent paper and derived total before resuming. A late result for the previous PAN cannot advance the case.

**The ITR-stage papers.** The original 13 general document types appear as D1–D13 in the matrix below. The decision log adds the profit and loss account as D14. For a first-time filer, follow the existing help path for the missing previous ITR. Apply the GST and prior-loan conditions to the relevant documents. L1 is a separate supplier quotation for machinery or composite borrowing. [Collection catalogue](../data/documents.json) · [Kriti's decisions](../08_DECISIONS_AND_DOUBTS.md)

## Document matching matrix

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

## When the same ₹30,000 appears in two accounts

**Final decision for the prototype.** A voice explanation identifies the entries to investigate. Before using a disputed credit for an ITR, corroborate the underlying sale and any claimed own-account transfer separately. The procedure below is UdyamVani's evidence standard. Its accounting basis is that revenue from tailoring arises from the work sold and that moving the same money between accounts generates no further sale. [ICAI AS 9, paragraph 4.1](https://kb.icai.org/pdfs/69237asb55316-as9.pdf) · [ICAI AS 3, paragraph 7](https://indasaccess.icai.org/Volume-III/AS/asb.html?a=106)

| Entry in the tailor's records | Evidence to check | Effect on the return |
|---|---|---|
| Customer → personal account, ₹30,000 credit | Link the posted incoming payment to a dated invoice, handwritten bill-book entry, sales ledger or other contemporaneous order and payment record. Use the customer or order, amount, dates and work supplied to distinguish it from an advance, loan or collection for an earlier sale. | Count the underlying sale once in its proper period. If it is already in the sales ledger or a previous period's turnover, link the payment to that entry. |
| Personal account, ₹30,000 debit → shop account, ₹30,000 credit | Establish that both accounts belong to this proprietor. Trace the settled outgoing debit to the incoming credit using the transferred amount, compatible posting dates and the same bank or network reference where available. The original customer payment is a separate transaction with its own reference. | Retain both bank entries for the account balances. The internal transfer contributes ₹0 to sales and ₹0 to the digital-sales numerator. |

**When one line is unreadable.** Start with the records already supplied. Ask for just the missing evidence, such as a clearer passbook page with the relevant line and account identifiable, a fresh statement extract, or a bank-issued transaction advice. A posted entry plus bank confirmation tracing the completed transfer between the two identified accounts can settle the question if the opposite line is unavailable. For NEFT, the borrower's bank can trace a transfer using the transaction reference, amount, date and counterparty details. For UPI, inspect the completed transaction details and check any reversal. Equal amounts on the same day, a payer-entered remark or a pending screenshot leave the transfer unresolved. If records conflict or appear edited, use the document-review path below. [RBI NEFT FAQ, questions 15 and 19](https://www.rbi.org.in/scripts/FAQView.aspx?Id=60) · [NPCI UPI FAQ](https://www.npci.org.in/what-we-do/upi/faqs)

**When only one check passes.** Keep each supported result. A proved sale can stay in the draft while the second credit awaits classification. A proved own-account transfer can be excluded from sales while the original customer receipt awaits evidence. Keep unresolved entries visible with their amount and the specific evidence needed. Continue independent preparation and hold simulated submission if the open item could change turnover, its filing period or the receipt-mode split. If the borrower cannot get a clearer record, their CA can reconcile it before submission. Recompute affected figures and read them back when evidence changes. A retry or replacement file must reuse the same transaction.

**Payment mode and banking checks.** Use how and when the customer actually paid for the applicable ITR receipt category. For example, a documented cash sale deposited into the bank later stays a cash sale. Match only comparable periods when calculating digital sales share or comparing bank, GST and ITR turnover. Withhold a dependent warning while the disputed classification could change its outcome. The evidence rule applies to disputed credits and preserves the existing handwritten-bill path. [CBDT ITR-4 validation rules for AY 2026–27, Schedule BP](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%204_Validation%20Rules_AY%202026-27.pdf)

## Handling missing evidence, edited files and impersonation

- **Someone registers using Meena's papers.** An OTP sent to the contact entered during signup proves someone controls that contact. Even the Income Tax Department's public PAN verification service accepts an accessible mobile number. Matching PAN, name and birth date across uploaded papers leaves open who is using the account. A valid lender handoff requires an independently established link between Meena or her authorized representative and the portal account. [Income Tax Department Verify PAN FAQ](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/verify-your-pan)
- **The contact is absent, stale or shared.** Treat a readable applicant phone or email in the correct party's record as corroboration. Distinguish a proprietor's number from a CA's email, a supplier's number or the firm's switchboard. Accept independently checked evidence, such as an issuer-authenticated record that binds the relevant contact to the right person together with proof of current control, or a documented identity and authority check through an independently established channel. A PDF edited to repeat the signup values cannot satisfy this condition. If no such check is available, keep the personalized handoff pending and let the borrower access generic instructions and a correction path. Demonstrate successful linkage with explicitly simulated records in the public demo.
- **An uploaded PDF or photo looks wrong.** Check completeness and document type first. Compare the text layer with visible fields when they disagree, reconcile totals, and check an issuer signature when the format supports one and the verifier is available. Record what was actually checked. Readable text, consistent figures and a password that opens the file cannot establish issuer authenticity or the presenter's authority. Ask for a fresh issuer copy or review when necessary. Avoid accusing someone over a blurred digit, transliteration, married name or ordinary unsigned statement.
- **A clear identifier belongs to another party.** First check whether the field is a customer, supplier, director or borrower field. If the borrower field still conflicts, exclude the document and its figures. Give a correction path without exposing the other person's PAN, contacts or figures. Apply the existing business-type switch only to a classification error within the same borrower's case.
- **Approval or contacts change.** A shareable status link can carry progress only within its existing purpose. Require authenticated access for identity evidence and loan consent. Bind the approval to the borrower, entity, loan amount, purpose and selected contact details. Changing any of them invalidates approval. A new contact must prove control and pass its applicable linkage check before use. Decline, expiry or loss of access leaves the handoff pending. Record approval once even after a retry.

## Acceptance examples

| Given | Observable outcome |
|---|---|
| A daughter helps upload her father's own papers on their shared phone | Show the trusted-helper warning. The phone arrangement alone leaves the usual flow available. Final approval still belongs to the borrower. |
| A stranger registers both of their own contacts and uploads a consistent bundle of Meena's genuine papers | Contact possession and document consistency can both pass. Borrower-to-account linkage remains unresolved. Neither contact gets loan details or a confirmation link. |
| A partner supplies her personal PAN for D2 and a different firm PAN for the firm's AIS | Compare each PAN to its own subject. Match the firm through the deed and establish the partner's authority before approval. |
| A legitimate cash bill has no PAN, or a purchase bill clearly displays the supplier's GSTIN | Check the buyer and transaction evidence. Keep uncertainty visible. A supplier's identifier cannot cause a borrower-PAN mismatch. |
| An altered bank statement passes basic name and PAN checks but balances fail to reconcile | Hold its figures for a corrected copy or review. The borrower can continue independent steps. The statement cannot trigger a bank-history warning or feed the return while unresolved. |
| A ₹30,000 tailoring sale for this period is corroborated and the debit to the proprietor's other account matches its ₹30,000 credit | Turnover attributable to the example is ₹30,000. The second credit adds ₹0. Reprocessing either statement gives the same total. |
| A ₹30,000 sale is corroborated, but two transfers of the same amount could explain the shop credit | Keep the sale once. Leave the shop credit unresolved and ask for transaction-level evidence before finalizing the affected return. |
| The two own-account transfer entries reconcile, but the earlier customer credit has no corroborating sales record | Exclude the internal transfer from sales. Keep the earlier credit open for classification. |
| A cheap phone loses its connection immediately after a bill upload or approval tap | On reopening, show the last server-confirmed step and whether the item was received. Recognize a retry of that submission. A separately photographed possible duplicate goes to review before totals change. |

**Delivery scope.** This is a design for review. The existing web demo keeps its demo-paper flow. Production contact binding needs a specified evidence source or review process. New borrower-facing wording, including the helper warning and consent text, needs approval for the message catalogue. [Flow](../02_USER_FLOW.md) · [Technical design](../04_WHATSAPP_VOICE_TECH.md) · [ITR simulation](../05_ITR_FILING.md)
