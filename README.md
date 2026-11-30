<div align="center">

# UdyamVani · उद्यमवाणी

**A voice-first assistant that gets first-time small business borrowers in India loan-ready, in their own language.**

[**Try the live app**](https://udyamvani.onrender.com/try) · [Run it with Docker](#run-it-with-docker) · [How it works](#how-it-works)

![UdyamVani: the voice chat in Hindi on a laptop, and My loan in English on a phone](docs/udyamvani.png)

</div>

## Why

Identity proof is not what stops a small borrower. Loan applications stall on missing or messy business papers (ITR, bills, bank statements, balance sheets, quotations) and on the owner's credit and banking history. A first-time borrower finds out what was missing only after the bank says no.

UdyamVani talks him through it by voice, in his language, before he applies.

## What it does

- **Talks in six languages, by voice.** Hindi, English, Gujarati, Marathi, Tamil and Telugu. He can speak or tap, and every reply is read aloud.
- **Asks five questions and recommends the loan.** It asks about his work, the purpose, the amount, past loans and the type of business. The answers point to a Mudra category (Shishu, Kishor, Tarun or Tarun Plus) or to JanSamarth's other business schemes, with the JanSamarth link and the steps to apply there.
- **Names every paper in advance, then collects them one at a time.** For each paper it says how to get it and what to do if he doesn't have one.
- **Files the ITR** with him (simulated in this prototype).
- **Warns why and where a loan is stalling,** and what to do about it.
- **Shows the whole case.** *My progress* lists each paper with what was sent and its checks. *My loan* shows the recommendation, eligibility, when to apply, the data held and when it is deleted.

## Try it

1. Open **https://udyamvani.onrender.com/try**. It is on free hosting, so the first visit after a quiet spell can take up to a minute.
2. Pick a language. Then tap the big mic and speak, or tap the answers.
3. On each paper step, tap **Demo paper** instead of uploading a real document.
4. Open **My progress** and **My loan** from the tabs at the top.

## Run it with Docker

```
git clone https://github.com/kriti1730-30/UdyamVani.git
cd UdyamVani
docker compose up --build
```

Open **http://localhost:8000**.

- **No `.env` file or keys are needed.** Without a key, speech and understanding use built-in mocks: taps and typed answers work, but voice notes are not heard.
- **For real voice,** create a `.env` file with `SARVAM_API_KEY=...` (see `.env.example`) and run `docker compose up` again.
- **Data** (the database and uploads) stays in the `udyamvani-data` volume. `docker compose down -v` removes it.

## How it works

| Part | What it does | Code |
| --- | --- | --- |
| Browser chat and pages | Talk, My progress and My loan: server-rendered pages, with voice recorded in the browser | `app/pages` |
| Conversation engine | Stages S0 to S7: start, the five questions, the plan, papers, checks, ITR filing, loan-ready and after | `app/engine` |
| Speech | Sarvam speech-to-text and text-to-speech in six languages; ffmpeg converts voice notes | `app/speech` |
| Understanding | Maps what he said to an expected answer with a Sarvam chat model, falling back to rules | `app/nlu` |
| Checks | Each warning says why, where and what to do; the ITR rules | `app/checks` |
| Words and rules | Every question, paper, warning, threshold and message, in six languages | `data/*.json` |

The language model only maps what he says to one of the expected answers. Every sentence UdyamVani says comes from `data/messages.json`.

## What is real and what is simulated

- **Real:**
  - the conversation in six languages;
  - Sarvam speech and understanding (with a key);
  - the browser chat;
  - the JanSamarth links and apply steps;
  - the paper rules and warnings in `data/`.
- **Simulated:**
  - ITR filing and its acknowledgement (marked SIMULATED);
  - reading the papers: the demo reader accepts any file, and the paper's checks do not run;
  - anything marked Sandbox or Spec-mock on `/integrations`.
- **Not built yet:** the automatic deletion job. The deletion rules (7 days after the loan is approved, 90 days of silence, or on request) are set in `data/rules.json` and shown on *My loan*.
- **WhatsApp:** the app reads WhatsApp messages in the Cloud API format and is tested with sample webhooks. The live Meta webhook endpoint is not part of this deployment.

## Privacy

- It never asks for, accepts or stores a portal or bank password.
- It keeps only the last four Aadhaar digits. PANs and file paths are stored encrypted (`DATA_ENCRYPTION_KEY`).
- Shared status and helper links show no name, PAN, Aadhaar or file. Details appear only on *My loan* in the browser that chats in the case.

## Deploy your own

`render.yaml` is a Render Blueprint. In the Render Dashboard, choose New, then Blueprint, then this repository.

- It builds the Dockerfile (Python 3.11 with ffmpeg).
- It asks for `SARVAM_API_KEY` and `ADMIN_PASSWORD`, and generates `DATA_ENCRYPTION_KEY`.
- Settings can also be added as Render Secret Files; the app reads them from `/etc/secrets`.

Any Docker host with HTTPS also works. The browser needs HTTPS to use the microphone.

## Run without Docker (Windows)

You need Python 3.11 (`py -3.11 --version` shows it) and Git. Run the commands in PowerShell, in the repository folder.

1. Make a virtual environment and install the packages:

   ```
   py -3.11 -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

2. Copy the settings, then set `ENABLE_LANE_A=true` in `.env` to turn the conversation engine on. Without keys, the app uses the mock speech, understanding and WhatsApp providers.

   ```
   Copy-Item .env.example .env
   ```

   PANs and files are stored encrypted, so put a long random string in `DATA_ENCRYPTION_KEY`. This prints one:

   ```
   .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

3. Start the server on a free port, then open http://127.0.0.1:8001/try. The first lines of its output show whether the engine and real speech are on.

   ```
   .venv\Scripts\python -m uvicorn app.main:app --port 8001
   ```

## Tests

```
.venv\Scripts\python -m pytest
```

About 400 tests cover:
- each persona's journey through the engine;
- every page, plus speech, understanding, checks and the data files;
- every button in real Chrome. These run when Playwright and Chrome are installed.

The tests never read `.env` and need no keys.

## Built with

Python 3.11 · FastAPI · Jinja · vanilla JavaScript · SQLite (SQLModel) · Sarvam AI (saaras:v4, bulbul:v4-flash, sarvam-105b) · ffmpeg · Docker · Render

## License

[MIT](LICENSE) © 2026 Kriti Kumari
