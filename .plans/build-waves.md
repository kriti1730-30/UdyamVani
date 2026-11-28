# Build waves

Full scope: all three features, all four business types, all six languages, M1 to M10.

## How this plan is set up to win

1. The demo is the acceptance test. A task is done when its personas from 07_TESTS_AND_DEMO.md pass end to end and its step of the demo video can be recorded from the real app.
2. Languages start first. Templates need one approved version per language, and every generated language needs a native speaker's check, so both start tonight.
3. The live link goes up in wave 2 and is redeployed after every merge. It is never deployed for the first time on the last day.
4. After every merge, all persona tests run on main. A broken persona blocks the next merge.
5. Code freeze on 30 Nov at 3 pm. After that: bug fixes, the demo video, the README, the pitch deck and one submission in the evening. Anything not working at the freeze stays out of the video.

| Wave | Panes | Target |
|---|---|---|
| 0 | foundation | 28 Nov evening |
| 1 | whatsapp-voice, engine, documents-checks, languages | 29 Nov morning |
| 2 | papers-warnings, itr-filing, loan-ready-reminders, browser-chat | 29 Nov night |
| 3 | golden-paths, polish | 30 Nov, until 3 pm |
| M10 | submission | 30 Nov evening (deadline 11:59 pm, one submission only) |

Each wave starts after the previous wave is merged into main and pushed. The one exception is languages, which only touches data files.

## Wave 0

### foundation (runs directly on main, no worktree)

> Wave 0, foundation. Read AGENTS.md and every spec file first. Build only the foundation, nothing from M1 onward:
> - the code layout in AGENTS.md with the default stack from 00_START_HERE.md (Python 3.11, FastAPI, Uvicorn, SQLModel on SQLite, APScheduler, Jinja2) and a requirements.txt;
> - settings read from .env, with the names in .env.example;
> - the data model from the "Data model" section of 04_WHATSAPP_VOICE_TECH.md;
> - one loader for data/*.json that every module uses, with the language fallback from 04 (Hindi, then English, logged);
> - interfaces with mock versions for speech-to-text, text-to-speech, translation, understanding and the WhatsApp channel;
> - the /web/message endpoint, connected to an engine stub that answers with the greeting message from data/messages.json;
> - app/engine/ split into one file per stage (S0 to S7 and WAIT), empty except the S0 stub;
> - pytest, with one test that feeds a message from fixtures/webhook_samples.json through the mocks, and a tests/e2e/ helper that plays a persona's answers through /web/message and checks the message ids that come back;
> - README.md with only a "How to run on Windows" section for now: virtual environment, install, start the server on a chosen port, run the tests.
>
> Commit on main after each working step. When the tests pass and the server starts, give me two one-line Windows commands: one that sets up a fresh worktree, and one that starts the server.

## Wave 1

### languages (start tonight; data files only)

> Wave 1, task M9 Six languages, generation step. You own data/messages_gu.json, data/messages_mr.json, data/messages_ta.json, data/messages_te.json, the translated templates, and a test that validates them. Follow "Six languages (locked)" in 04_WHATSAPP_VOICE_TECH.md and the _about note in data/whatsapp_templates.json. First translate the WhatsApp templates into en, gu, mr, ta and te from the Hindi versions, keeping names, placeholders and button text short, so Kriti can submit all six languages for approval today. Then generate the four message files once from data/messages.json, keeping every id, placeholder and button and list id, and check them against WhatsApp's limits, shortening where a button or row title is too long. Do not change any Hindi or English text. Finish with a checklist for each native speaker: every message, its Hindi source and its translation.

### whatsapp-voice

> Wave 1, task M1 WhatsApp voice loop. You own app/channels/ (meta and sandbox adapters) and app/speech/, plus their tests. Build M1 as 04_WHATSAPP_VOICE_TECH.md describes: webhook verification and signature check; incoming text, buttons, lists, voice notes, documents and photos; media download; audio conversion with ffmpeg; outgoing messages and voice notes; real speech-to-text and text-to-speech providers for all six languages, including mixed speech, behind the existing interfaces, with the mocks still used when no key is set. Done when a Hindi voice note to the test number gets a Hindi voice note back. You are the only task that runs the public tunnel. Do not change app/engine/.

### engine

> Wave 1, tasks M2 Conversation engine and M3 Start and the five questions (S0-S2). You own app/engine/ (S0, S1, S2 and the shared engine code) and app/nlu/, plus their tests. Follow 02_USER_FLOW.md and 04_WHATSAPP_VOICE_TECH.md: the state machine over data/*.json; voice, text, buttons and lists; read-back; global commands; talking modes; language detection and change; the amount parser in all six languages; then S0, S1 and S2 exactly as written, including agriculture routing and the plan with papers in advance. Personas 7 and 8 must pass end to end, and personas 1 to 6 and 9 must pass up to the end of S2. Do not change app/channels/ or app/speech/.

### documents-checks

> Wave 1, building blocks for M4 and M5, with no conversation wiring. You own app/documents/ and app/checks/, plus their tests. From 03_DOCUMENTS_AND_BUSINESS_TYPES.md, the "Reading documents" section of 04_WHATSAPP_VOICE_TECH.md and 06_WARNINGS_REMINDERS.md, build functions with unit tests for all four business types: reading PDFs and photos; password-protected PDFs (never store the password); extraction; PAN, GSTIN, CIN, LLPIN and Udyam validators; type recognition from any one document, including OPC versus sole proprietorship; the bank documents per type; the 6-month bank health check; GST, ITR, P&L and bank matching; the running-loan double check; the three warning buckets from data/warnings.json. Cover the document cases in personas 1 to 6 and 9. Use made-up sample files only. Do not change app/engine/.

## Wave 2

### papers-warnings

> Wave 2, tasks M4 ITR stage papers (S3) and M5 Checks and warnings (S4). You own the S3 and S4 stage files in app/engine/, plus their tests. Connect the existing app/documents/ and app/checks/ functions into the conversation exactly as 02_USER_FLOW.md describes, for all four business types: Aadhaar, PAN, business-type proof, bank documents for the type, the 14 documents, quotation; uploads, passwords and "don't have" paths; then the checks and the three buckets. Personas 1, 2, 3, 4, 5, 6 and 9 must pass through S4. In app/documents/ and app/checks/, fix bugs only, and report each fix.

### itr-filing

> Wave 2, task M6 ITR filing (S5). You own app/itr_sim/, the S5 stage file in app/engine/, the /sim/filing page in app/pages/, plus their tests. Follow 05_ITR_FILING.md: which form, who files, login check and self-registration guide, simulated consent, read-back, file, e-verify (Aadhaar OTP and DSC), acknowledgement. The page is titled "Filing simulation" and uses no government names, logos or look. Never ask for or store a portal password. The filing paths of personas 1, 2, 3, 4 and 5 must pass.

### loan-ready-reminders

> Wave 2, task M7 Loan-ready, reminders, deletion (S6-S7). You own app/reminders/, app/deletion/, the S6, S7 and WAIT stage files in app/engine/, the /s/{token} status page in app/pages/, plus their tests. Follow 02_USER_FLOW.md and 06_WARNINGS_REMINDERS.md: JanSamarth and KCC routes, the status page, reminders, the 24-hour window with templates from data/whatsapp_templates.json, the fast-forward button for the demo, the wait countdown, and deletion on all three triggers. Personas 1 and 6 must pass to the end, including WAIT and the fast-forward.

### browser-chat

> Wave 2, task M8 Browser chat and deploy. You own the /try page in app/pages/, its static files, and the Dockerfile. Build the browser chat as 04_WHATSAPP_VOICE_TECH.md and the "Our site" section of 02_USER_FLOW.md describe: one mobile-friendly chat page with the browser's MediaRecorder for voice notes, reply audio, tap buttons and lists, file upload, the web demo banner and the demo-paper button, served by the same app through /web/message. Write a Dockerfile with ffmpeg, deploy it to the host Kriti gives you over HTTPS, and write down the one command that redeploys main. Persona 10 must pass on a phone browser.

## Wave 3

### golden-paths

> Wave 3, golden paths. Run all ten personas from 07_TESTS_AND_DEMO.md end to end on main, each in its own language, plus the edge cases in 07. Fix what breaks with the smallest change, and report each fix with the persona it fixed. Then check that every demo video step in 07 can be recorded from the app. List anything that still fails.

### polish

> Wave 3, polish. You own the templates and static files of /try and /s/{token}. Make both feel finished on a cheap phone for a first-time user: spacing, tap targets, loading and recording states, audio playback, error states. Change no messages or flow. Every persona test must still pass.

## M10 submission (Kriti)

Follow the "Round 2 checklist" in 07_TESTS_AND_DEMO.md: README with the architecture picture and what is simulated, the demo video from the script in 07, the pitch deck, the live link tested on a phone, one submission in the evening.

## Merging a pane

1. The pane's report says the tests pass. Read its list of shared paths touched.
2. Get a second opinion. In the same pane, open a tab with the other agent and paste: "Review the changes on this branch compared with main. Do not edit files. Report actionable findings with file locations, evidence and uncertainty. Follow AGENTS.md."
3. Paste the findings into the building tab. Let it fix them and re-run the tests.
4. Bring the branch up to date with main and run the tests again. Then merge it into main as a normal merge, not a squash, and push. Merge one pane at a time, so the history shows each piece of work.
5. Run all persona tests on main after every merge, and redeploy the live link once it exists. Archive the pane once it is merged.
