# WhatsApp, browser chat, voice and the technical design

## WhatsApp Cloud API setup (test number)

1. Meta developer account → create an app → add WhatsApp. Meta gives a test business number.
2. Add up to 5 tester phone numbers and verify each.
3. Create a long-lived access token (system user token).
4. Webhook: `https://<public-host>/webhook`, a verify token, subscribe to `messages`. During the build, expose the local app with an HTTPS tunnel.
5. `GRAPH_API_VERSION` from `.env` (docs examples currently use v27.0).
6. Display name "UdyamVani" for a real launch needs business verification; the test number is enough for the demo.

Security: `GET /webhook` answers `hub.challenge` when `hub.verify_token` matches. `POST /webhook` checks `X-Hub-Signature-256` (HMAC-SHA256 of the raw body with the app secret). Reply 200 fast; process in the background; de-duplicate by message id.

## Incoming WhatsApp messages

| `type` | Read | Notes |
|---|---|---|
| `audio` | `audio.id`, `mime_type` (e.g. `audio/ogg; codecs=opus`), `voice` | `voice: true` = recorded voice note |
| `text` | `text.body` | |
| `interactive` | `button_reply.id/title` or `list_reply.id/title` | ids as `<step>:<option>`, e.g. `q4_history:running` |
| `document` | `document.id`, `mime_type`, `filename`, `caption` | PDFs |
| `image` | `image.id`, `mime_type`, `caption` | photos |
| statuses | `statuses[].status` | log only |

Media: `GET https://graph.facebook.com/{version}/{media-id}` with the token returns a `url`; `GET` it with the same token. If a download fails, fetch a fresh URL.

## Outgoing WhatsApp messages

Every step: voice note first, then text with buttons or a list (an interactive message cannot carry audio).

1. Text-to-speech of the message in his language (speed by mode: quick 1.0, normal 0.95, slow 0.85 to start with).
2. `ffmpeg -y -i tts.wav -ac 1 -ar 48000 -c:a libopus -b:a 24k -application voip out.ogg` (Ogg/Opus, mono).
3. Under 512 KB so the play icon shows; split longer messages.
4. Upload `POST /{version}/{phone-number-id}/media` (multipart `file`, `type=audio/ogg`, `messaging_product=whatsapp`) → media id.
5. Send `{"messaging_product":"whatsapp","to":"<wa_id>","type":"audio","audio":{"id":"<media-id>","voice":true}}`.

Buttons: max 3, title max 20 characters, body max 1024. Lists: max 10 rows, row title 24, description 72, button 20. Documents back to him (status PDF, acknowledgement, draft balance sheet): `type: document`.

24-hour window: free-form messages only within 24 hours of his last message. Outside it, approved utility templates (data/whatsapp_templates.json), each with a quick reply; his tap reopens the window, then the voice note. Submit templates in all six languages before the demo.

Fallback if the Meta setup is blocked: a provider's WhatsApp sandbox (e.g. Twilio); render options as numbered text. Keep a channel adapter interface.

## Browser chat (the live link)

- `/try`: one mobile-friendly page that looks like a chat. Bubbles for text, an audio player for each voice reply, tappable buttons and lists, a mic button and a file button.
- Voice: the browser's MediaRecorder records (webm/opus); upload to `POST /web/message`; the server converts with ffmpeg and runs the same engine; the response returns the next messages (text, audio URL, buttons/list). The page plays the audio automatically after the first tap (browsers block autoplay before a user gesture).
- Uses a `web` channel adapter next to `meta` and `sandbox`, so every flow, check and message is the same as on WhatsApp.
- Demo safety: `web_demo_banner` at the top; on each paper step a `web_demo_paper_button` fills clearly labelled demo data so judges can go through the whole journey without real papers; web sessions and their data are deleted after 24 hours; basic rate limiting.
- Needs HTTPS (microphone permission). Deploy the Docker container on a host with HTTPS and ffmpeg.

## Six languages (locked)

Hindi, English, Gujarati, Marathi, Tamil, Telugu.

- Detect the language of his first voice note or text; confirm with `language_confirm`; he can change any time (`language_ask`). Reply in his chosen language.
- data/messages.json holds Hindi and English. At build time, generate `messages_gu.json`, `messages_mr.json`, `messages_ta.json`, `messages_te.json` once from them (keeping ids, placeholders and button / list ids), then have a native speaker check each. Validate WhatsApp limits after translation; shorten where a button or row title is too long. Never translate at run time.
- Speech-to-text and text-to-speech must cover all six languages, including mixed speech (for example Gujarati with English words).
- Templates: one approved version per language.
- If a string is missing in a language, fall back to Hindi, then English, and log it.

## Speech and understanding

Requirements:

- Speech-to-text: the six languages and mixed speech in one sentence; phone audio with shop noise; numbers and amounts; a confidence score; under about 3 seconds for a 15-second note. Test 2-3 providers on 20 real noisy voice notes from the team before choosing.
- Text-to-speech: natural voices in all six languages, adjustable speed, reads English words like PAN, GST, ITR correctly.
- Understanding: a language model called with the current step, the expected answers (from data/*.json) and the transcript; returns JSON `{answer_id, value, confidence}` or `unknown`. Keyword rules as fallback. It never writes replies.

Interfaces: `stt.transcribe(wav, lang_hint)`, `tts.speak(text, lang, rate)`, `nlu.match(step, expected, transcript, lang)`, `translate.build(messages, lang)` (build time only), each with a mock.

### Noise, accents, mixed languages and misheard input

- When unsure, ask again in simpler words (`didnt_understand_1`); after two tries, buttons (`didnt_understand_2`).
- Mixed speech and regional accents are expected; PAN, GST, ITR, Aadhaar are the same words in every language.
- Amounts: "dedh lakh", "1.5 lakh", "150000", "ek lakh pachaas hazaar" (and the same in the other five languages) → ₹1,50,000, always read back; a correction ("nahi, do lakh") updates and reads back again.
- PAN, GSTIN, CIN, LLPIN and Udyam numbers come from documents, not voice; if spoken, read back character by character and validate the format.
- Wrong document: `doc_wrong`. Silent or cut-off voice note: `silent_audio`.

Format checks: PAN `^[A-Z]{5}[0-9]{4}[A-Z]$`; GSTIN `^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`; CIN `^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$`; LLPIN `^[A-Z]{3}-[0-9]{4}$`; Udyam `^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$`.

## Reading documents

1. Download; detect by MIME and content.
2. PDF: encrypted → derived password from PAN and date of birth (rules.json), else ask him (3 tries); never store. Extract text and tables with pdfplumber.
3. Images: deskew, OCR in the six languages + English.
4. Recognise by titles and number patterns: Form 26AS / Annual Tax Statement, Annual Information Statement, Taxpayer Information Summary, Income Tax Return acknowledgement, Form GST REG-06, GSTR-3B, GSTR-1, CMP-08, GSTR-4, Udyam Registration Certificate, Certificate of Incorporation, LLP Agreement, Memorandum of Association, Articles of Association, Partnership Deed, Board resolution, bank statement headers, quotation.
5. Extract the fields in documents.json; keep extracted values, not more.
6. Build extractors on the team's own documents; keep a manual "confirm fields" fallback in the dashboard.

## Architecture

```
WhatsApp Cloud API ──webhook──┐        Browser /try ──/web/message──┐
                              │                                      │
                     channel adapters (meta | sandbox | web)
                              │
        conversation engine (state machine over data/*.json, 6 languages)
       ┌──────────┬───────────┬──────────────┬────────────┬──────────┬───────────┐
     stt/tts     nlu      documents       checks &     itr_sim    reminders   deletion
   (+ffmpeg)            (fetch, pdf,      warnings   (ERI-like)  (scheduler,   (rules)
                         recognise,                              templates)
                         extract)
                              │
         SQLite: users, profile, documents, business_docs, warnings, itr, reminders, events
                              │
       pages: /s/{token} status · /try browser chat · /sim/filing · /admin
```

## Data model

| Table | Fields |
|---|---|
| users | id, channel, wa_id or web_session, first_name, language, mode, consent_at, status_token, stage, created_at, last_inbound_at, loan_approved_at, deleted_at |
| profile | user_id, sector, agri_purpose, loan_type, amount, category, route (mudra / other / kcc), loan_history, business_type, business_pan (encrypted), gst_registered, gst_scheme, presumptive, filed_itr_before, audited, who_files |
| documents | id, user_id, code (D1-D14, L1), status (pending / received / verified / rejected / not_applicable / dont_have / help_in_progress / demo), file_path (encrypted), extracted_json, checks_json, received_at |
| business_docs | id, user_id, kind (type_proof / bank_set), item (e.g. moa, aoa, board_resolution, partner_kyc), person_index, status, file_path, extracted_json |
| warnings | id, user_id, code, bucket, where, status, created_at, resolved_at |
| itr | user_id, ay, form, who_files, login_status, client_status, requested_at, approved_at, prefill_json, return_json, ack_no, filed_at, everify_due, verified_at |
| reminders | id, user_id, kind, due_at, sent_at, template_name, language |
| messages_log | id, user_id, direction, type, message_id, text, transcript, confidence, language, created_at |
| events | id, user_id, name, value, created_at |

Events (for the impact numbers): consent_given, question_answered, route_decided, paper_received, paper_dont_have, warning_raised, loan_ready, itr_filed, itr_verified, reminder_sent, reapplied_after_wait, misheard_corrected, language_changed, deleted.

## Privacy and trust

- Greeting, then the trust line "हम आपसे कभी पैसे नहीं माँगेंगे", once at the start of the conversation (locked).
- Never ask for or store a portal or bank password (`never_password`). He logs in and registers himself.
- Aadhaar: last 4 digits only. Files and PANs encrypted at rest.
- Deletion (locked): 7 days after he says the loan was approved (`deletion_notice`, then `data_deleted`), after 90 days of silence, or whenever he asks. Send the ITR acknowledgement first. Keep only anonymous event counts. Browser demo sessions: 24 hours.
- Never share with a third party; he applies on JanSamarth himself.
- Consent notice at S0 in plain words (India's Digital Personal Data Protection Act, 2023 and its 2025 Rules, phased in over 18 months from November 2025).
