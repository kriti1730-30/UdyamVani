# Instructions for every coding agent on UdyamVani

## Start here

Read `00_START_HERE.md`, every root spec file, and the canonical update spec [.plans/udyamvani-canonical-spec.md](.plans/udyamvani-canonical-spec.md) (which supersedes [.plans/borrower-verification-spec.md](.plans/borrower-verification-spec.md)). Build UdyamVani to full scope as specified, starting with `H0–H3` contracts first. Anything marked "locked" is Kriti's decision: do not change it without asking me. Use the files in `data/` as the single source of truth for questions, documents, business types, messages, warnings, tax-year rules, thresholds, and limits; do not hard-code numbers or strings in code or invent rules/messages. Every external integration except Lane 0 (WhatsApp) sits behind an adapter with an on-screen `Live` / `Sandbox` / `Spec-mock` badge and automatic fixture fallback on sandbox failure. Keep secrets and personal data out of the repository. After each lane/milestone, tell me what works, how to test it, and what you need from me.

Use [.plans/interview-decisions.md](.plans/interview-decisions.md) to resolve older text. Apply each selected option together with its corrections. Later answers and the Round 5 scope addendum take precedence.

The Ground rules in 00_START_HERE.md apply to every task.

## Working in parallel

Several agents build at the same time, each in its own git worktree and branch. Your task names the milestones and folders you own. Build only those, in the order 00_START_HERE.md lists them. The waves and tasks are in .plans/build-waves.md.

## Code layout

The layout follows the Architecture section of 04_WHATSAPP_VOICE_TECH.md. Each folder has one owner at a time, so parallel work does not collide.

| Path | Holds | Owner |
|---|---|---|
| app/main.py | FastAPI app and route wiring | shared |
| app/config.py | Settings read from .env (names in .env.example) | shared |
| app/db.py, app/models.py | SQLite data model (04, "Data model") | shared |
| app/content/ | Loader for data/*.json | shared |
| app/channels/ | Channel adapters: meta, sandbox, web | one task |
| app/engine/ | Conversation engine, one file per stage: S0 to S7 and WAIT | one task per stage file |
| app/speech/ | Speech-to-text, text-to-speech, translation, ffmpeg audio | one task |
| app/nlu/ | Mapping what he said to an expected answer | one task |
| app/documents/ | Fetching, PDF and photo reading, recognising, extracting | one task |
| app/checks/ | Checks and warnings | one task |
| app/itr_sim/ | ITR filing simulation | one task |
| app/reminders/ | Scheduler and templates | one task |
| app/deletion/ | Deletion rules | one task |
| app/pages/ | /s/{token} status, /try browser chat, /sim/filing, /admin | one task per page |
| tests/ | One folder per app folder | goes with its app folder |
| tests/e2e/ | The persona journeys from 07_TESTS_AND_DEMO.md, run through /web/message with the mocks | every task adds the personas it names |

## Rules for parallel work

1. Work only in your own worktree and branch (one lane per worktree). Do not merge into main, push or deploy unless your task says so.
2. Edit only the paths your lane/task owns, plus their tests. Shared paths take small, additive changes only behind feature flags; list every shared-path change in your report.
3. Do not change `data/*.json` outside the `H0–H3` contracts lane or the `languages` task unless your task explicitly says so. If a message or rule seems missing, ask; do not write one.
4. Only **Lane 0 (WhatsApp)** is never mocked in live runs (offline unit/E2E tests still use `fixtures/webhook_samples.json`). All other integrations (ERI, AA, UIDAI QR, GST, Udyam, UDIN, MCA, WhatsApp Flows, STT/TTS/NLU/Translate) run behind adapters with `Live` / `Sandbox` / `Spec-mock` badges and automatic fixture fallback. Run `pytest` and get it green before you report.
5. Only **Lane 0** (`app/channels/` meta adapter) receives live WhatsApp webhooks on the stable public HTTPS host. Every other lane tests through `/web/message` and `fixtures/webhook_samples.json`.
6. Start the server on a free port. Another worktree may already use the default port.
7. Never commit .env, the database, files/ or any real document. Test documents stay outside the repository.
8. Development runs on Windows; the live link runs in a Linux Docker container. Use pathlib for paths. Keep shell scripts and the Dockerfile with LF line endings (.gitattributes handles this).
9. End every task with a report: what works, how to test it, shared paths touched, and what you need from Kriti.
10. A task is done only when the personas it names (07_TESTS_AND_DEMO.md, "Personas") pass as tests in tests/e2e/, and every persona test that passed on main before still passes.
11. The commit history is judged. Commit after each working step, with a short message that says what changed, for example "Add Hindi voice-note reply". Never squash, never amend a pushed commit, never force-push.
