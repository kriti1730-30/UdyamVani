# UdyamVani
UdyamVani: a voice-first WhatsApp assistant for first-time small business borrowers in India. It files their ITR, tells them in advance which papers the loan needs, collects them by voice in 6 languages, and warns why and where a loan is stalling. Prototype: ITR filing is simulated.

## Live link

**https://udyamvani.onrender.com/try**

This is the browser chat, running the same engine as WhatsApp:

- Pick a language, then tap or speak your answers. Sarvam hears your voice notes and reads every reply aloud.
- Use **Demo paper** on each paper step instead of real documents.
- **My progress** shows the papers and their checks. **My loan** shows the recommended JanSamarth scheme, eligibility, when to apply, the data held and when it is deleted.

It is hosted on Render's free plan. After a quiet spell, the first visit can take up to a minute to wake up.

## Run with Docker Compose

You need Docker with Compose v2. From the repository folder:

```
cp .env.example .env
docker compose up --build
```

On Windows PowerShell, use `Copy-Item .env.example .env` for the first line. Then open **http://localhost:8000/try**.

- Compose turns the conversation engine on.
- The database and uploads are kept in the `udyamvani-data` volume. `docker compose down -v` removes them.
- With empty keys, speech and understanding run on mocks: taps and typed answers work, but voice notes are not heard.
- For real voice in all six languages, set `SARVAM_API_KEY` in `.env` and run `docker compose up` again.

## Deploy your own

`render.yaml` is a Render Blueprint. In the Render Dashboard, choose New, then Blueprint, then this repository.

It builds the Dockerfile (Python 3.11 with ffmpeg). It asks for `SARVAM_API_KEY` and `ADMIN_PASSWORD`, and generates `DATA_ENCRYPTION_KEY`.

Any Docker host with HTTPS also works. The browser needs HTTPS to use the microphone.

## What is real and what is simulated

- **Real:**
  - the conversation in 6 languages;
  - Sarvam speech-to-text, text-to-speech and understanding (with a key);
  - the browser chat;
  - the JanSamarth links and apply steps;
  - the warnings and the paper rules from `data/`.
- **Simulated:**
  - ITR filing and its acknowledgement (marked SIMULATED);
  - reading the papers: the demo reader accepts any file, and the paper's checks do not run;
  - anything marked Sandbox or Spec-mock on `/integrations`.
- **WhatsApp:** the app reads WhatsApp messages in the Cloud API format and is tested with sample webhooks (`fixtures/webhook_samples.json`). The live Meta webhook endpoint is not part of this deployment.

## How to run on Windows

You need Python 3.11 (`py -3.11 --version` shows it) and Git. Run the commands in PowerShell, in the repository folder.

1. Make a virtual environment:

   ```
   py -3.11 -m venv .venv
   ```

2. Install the packages:

   ```
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

3. Copy the settings. Without keys, the app uses the mock speech, understanding and WhatsApp providers.

   ```
   Copy-Item .env.example .env
   ```

   PANs and files are stored encrypted, so put a long random string in `DATA_ENCRYPTION_KEY`. This prints one:

   ```
   .venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. Start the server on a port of your choice, for example 8001. Each worktree needs its own port; in a Pane terminal, use `--port $env:PANE_PORT`.

   ```
   .venv\Scripts\python -m uvicorn app.main:app --port 8001
   ```

   The browser chat and the tests talk to it at `POST /web/message`.

5. Run the tests. They never read `.env`, need no keys and use only the mocks.

   ```
   .venv\Scripts\python -m pytest
   ```
