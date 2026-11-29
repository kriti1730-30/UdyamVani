# UdyamVani
UdyamVani: a voice-first WhatsApp assistant for first-time small business borrowers in India. It files their ITR, tells them in advance which papers the loan needs, collects them by voice in 6 languages, and warns why and where a loan is stalling. Prototype: ITR filing is simulated.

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
