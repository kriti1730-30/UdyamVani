# UdyamVani: start here

UdyamVani is a voice-first WhatsApp assistant for small business owners who want a business loan. It does three things and nothing else:

1. Files his ITR (in production through the Income Tax Department's Type 2 e-Return Intermediary API; in this prototype through a simulation of that API).
2. Tells him in advance which financial documents his loan will need, and collects them one at a time with spoken instructions.
3. Warns and reminds him: why the loan is failing, where, and what to do.

Our user is Dada ji, an elderly tailor with a passbook, cash, some UPI and no ITR. He talks to UdyamVani on WhatsApp with voice notes, in Hindi or his own language (Hindi, English, Gujarati, Marathi, Tamil, Telugu), and hears voice notes back. Judges can try the same chat in a browser.

## Paste this into the build session first

> Read 00_START_HERE.md, then every file in this folder. Build UdyamVani as described, one milestone at a time, starting with M1. Anything marked "locked" is Kriti's decision: do not change it without asking me. Use the files in data/ as the single source of truth for questions, documents, business types, messages, warnings and rules; do not hard-code those in the logic and do not invent rules or messages. Mark every simulated part clearly as a simulation. Keep secrets and personal data out of the repository. After each milestone, tell me what works, how to test it, and what you need from me.

## How the files are marked

- **locked**: Kriti's decision. Keep the wording and the behaviour.
- **rule**: a law or bank rule from our research (sources in 09_SOURCES.md).
- **default**: our proposal where Kriti has not decided (only the talking-mode question is still open).

## Files

| File | What it holds |
|---|---|
| 01_ANALYSIS.md | Problem, users, numbers, scope, decision log, research facts |
| 02_USER_FLOW.md | The whole journey, stage by stage, step by step |
| 03_DOCUMENTS_AND_BUSINESS_TYPES.md | The 14 general documents, the business-type proofs and bank documents, OPC vs sole proprietorship, GST tax heads and P&L |
| 04_WHATSAPP_VOICE_TECH.md | WhatsApp audio, browser chat, six languages, speech, noise and misheard input, architecture, data model, privacy |
| 05_ITR_FILING.md | Who files, self-registration, the e-Return Intermediary flow and its simulation, tax rules and deadlines |
| 06_WARNINGS_REMINDERS.md | Three warning buckets, checks, reminders, deletion |
| 07_TESTS_AND_DEMO.md | Personas, edge cases, the demo video script |
| 08_DECISIONS_AND_DOUBTS.md | All of Kriti's answers, what is simulated, doubts to check |
| 09_SOURCES.md | Sources |
| data/*.json | Questions, documents, business types, messages (Hindi + English), warnings, rules, WhatsApp templates |
| fixtures/webhook_samples.json | Sample incoming WhatsApp payloads for tests |
| .env.example | Settings and keys |

## Real and simulated

| Part | In the prototype |
|---|---|
| WhatsApp text, buttons, lists, voice notes in and out, document and photo uploads | Real (WhatsApp Cloud API test number, up to 5 tester phones) |
| Browser chat with the same engine (record a voice note, hear the reply, tap buttons) | Real; this is the live link for judges |
| Speech-to-text and text-to-speech in 6 languages, mixed speech understood | Real (provider swappable) |
| Reading PDFs and photos, password-protected PDFs, extraction, checks, warnings | Real |
| Reminders and the 24-hour window rules | Real, with a fast-forward button for the demo |
| ITR filing through the Type 2 e-Return Intermediary API | Simulated: real access needs the department's approval as an intermediary |
| His approval on the income tax portal, Aadhaar OTP / DSC e-verification | Simulated on a plain page titled "Filing simulation" |
| His registration on the income tax portal | Real portal, done by him with our spoken steps; we never register him |
| JanSamarth and Kisan Credit Card | Real links and spoken instructions; no API |

## Stack (default)

- Python 3.11, FastAPI, Uvicorn, SQLite (SQLModel), APScheduler, Jinja2.
- ffmpeg for audio. pdfplumber and pypdf for PDFs. Pillow and an OCR engine for photos. httpx for the WhatsApp Graph API.
- Browser chat: one HTML page with the browser's MediaRecorder for voice notes, served by the same FastAPI app.
- Speech-to-text, text-to-speech, translation and language understanding behind small interfaces with mock versions, so tests run without keys.
- Run locally with an HTTPS tunnel during the build; deploy a Docker container (with ffmpeg) on a host with HTTPS for the live link. Microphone access in the browser needs HTTPS.

## Build order

| Milestone | Done when | When |
|---|---|---|
| M1 WhatsApp voice loop | A Hindi voice note to the test number gets a Hindi voice note back | 28 Nov |
| M2 Conversation engine | State machine over data/*.json; voice + text + buttons/lists; read-back; global commands; talking modes | 28 Nov |
| M3 Start and the five questions (S0-S2) | Greeting, trust line, consent, language, Q1-Q5, agriculture routing, plan with papers in advance | 28 Nov |
| M4 ITR stage papers (S3) | Aadhaar, PAN, business-type proof, bank documents for the type, the 14 documents, quotation; uploads, passwords, "don't have" paths | 29 Nov |
| M5 Checks and warnings (S4) | 6-month health check, GST/ITR/P&L/bank matching, running-loan double check, three buckets | 29 Nov |
| M6 ITR filing (S5) | Who files, login check and self-registration guide, simulated consent, read-back, file, e-verify, acknowledgement | 29 Nov |
| M7 Loan-ready, reminders, deletion (S6-S7) | JanSamarth / KCC routes, status page, reminders, wait countdown, deletion rules | 29 Nov |
| M8 Browser chat and deploy | The live link works on a phone browser with voice | 30 Nov morning |
| M9 Six languages | Gujarati, Marathi, Tamil, Telugu message files generated, checked and spoken | 30 Nov morning |
| M10 Submission | Public repo with README, demo video on YouTube, pitch deck, live link | 30 Nov evening (deadline 11:59 pm, one submission only) |

## Round 2 submission (by 30 Nov, 11:59 pm; submit once)

- Public GitHub repository: README (what it does, who it's for, how it works, how to run, what is simulated, screenshots), `.env.example`, no keys, no real documents, no personal data.
- YouTube demo video (about 4 minutes; script in 07_TESTS_AND_DEMO.md).
- Pitch deck.
- Live link (optional bonus): the browser chat.

## Definition of done

- From a registered phone, a Hindi voice note runs Dada ji's journey end to end, with voice replies at every step; the browser chat does the same for anyone.
- Each of the 4 business types gets its proof list, its bank documents and its ITR form; the 14 documents are the same for all.
- Every warning says why, where and what to do, in the right bucket.
- Reminders fire with the fast-forward button and arrive as templates when the 24-hour window is closed.
- No password is stored, no full Aadhaar number is stored, deletion works on all three triggers.

## What Kriti provides

1. Meta developer app with WhatsApp (test number), up to 5 tester phone numbers, a long-lived access token; templates submitted for approval.
2. API keys for speech-to-text, text-to-speech, translation and language understanding (covering all six languages).
3. The team's own documents for testing; a native speaker to check each of the four generated languages.
4. A host for the live link.

## Ground rules

- Every sentence comes from the message files. The language model only maps what he said to an expected answer; it never writes advice.
- Never ask for, accept or store a portal or bank password. Never register anyone on a government portal on his behalf.
- Store only the last 4 digits of Aadhaar.
- The filing simulation uses no government names, logos or look.
- Test only with the team's own data, with consent; delete it after the demo.
