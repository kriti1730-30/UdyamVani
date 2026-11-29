# Build Waves and Parallel Lanes

> **Canonical Spec:** Follow [udyamvani-canonical-spec.md](./udyamvani-canonical-spec.md) alongside `00_START_HERE.md`–`09_SOURCES.md` and `AGENTS.md`.
> **Full Scope Now (No Phase 2):** Build all features, all four business types, and all six languages behind adapters with an on-screen `Live` / `Sandbox` / `Spec-mock` badge per integration and automatic fixture fallback if a sandbox call fails during the demo. **Only Lane 0 (WhatsApp) is never mocked.**

## Schedule & Freeze Rule

- **Feature freeze:** `H40` — or **`deadline - 8 hours`** if the real submission deadline is earlier than 48 hours (`30 Nov 2026, 3:59 pm` for the `30 Nov 11:59 pm` deadline). After freeze, only fixes that make the golden path pass are merged.
- **Safety rules:**
  - Feature flag per lane (`ENABLE_LANE_<ID>`).
  - Golden-path test must pass on **every** merge to `main`; a broken golden path or persona blocks the next merge.
  - Small, clean commits per lane (commit history is judged; never squash, amend pushed commits, or force-push).

| Window | Work | Target / Gate |
|---|---|---|
| `H0–H3` | **Contracts First** (blocks everything else) | Spec, `data/*.json`, DB migrations, adapter interfaces + fixtures, persona fixtures, external signups/templates kicked off |
| `H3–H20` | **Lane 0 + Parallel Lanes A–G** (one agent per worktree/branch) | Live WhatsApp (`Lane 0`) + 7 parallel feature lanes (`A`–`G`) |
| `H20–H22` | **Integration 1** | Golden path passes end-to-end **on real WhatsApp** (Dada ji, Hindi, passbook → ITR-4 draft → read-back → lender handoff) |
| `H22–H36` | **Depth** | All 6 languages, every persona, edge cases, native-speaker review |
| `H36–H40` | **Integration 2 + Bug Bash** | Full persona & device matrix pass |
| `H40` (`deadline - 8h`) | **Feature Freeze** | Golden-path-only fixes after this point |
| `H40–H46` | **Release Prep** | Deploy to stable HTTPS host, polish, record backup video (real WhatsApp + `/try`), finalize judge script |
| `H46–H48` | **Rehearsal** | Rehearse twice end-to-end on a cheap Android phone + iOS Safari |

---

## H0–H3: Contracts First (On `main`, Blocks Lanes A–G)

1. **Canonical Spec & `data/*.json`:** Update `data/rules.json` (tax-year rules for FY 25-26 / FY 26-27, directional/two-window thresholds, STT/UI/security params, number-word tables), `data/warnings.json`, `data/messages.json`, `data/whatsapp_templates.json`, and `data/documents.json` per Section 12 of [udyamvani-canonical-spec.md](./udyamvani-canonical-spec.md).
2. **DB Migrations & Core Models (`app/db.py`, `app/models.py`):** Implement `profiles` (multi-profile per `wa_id` + `bsuid`, 4-digit PIN hash, role/Sahayak), `cases` keyed by `(case_id, pan)`, `documents`, `document_files` (`account_id`, `page_no`, `sha256`, `wa_media_id`, `source`, `superseded_by`), and `consents`.
3. **Adapter Interfaces & Fixtures:** Define swappable interfaces + labelled fallback fixtures for `ERI`, `AA`, `UIDAI QR`, `GST Search Taxpayer`, `Udyam`, `ICAI UDIN`, `MCA CIN`, `WhatsApp Flows`, and `WAIT` templates, plus `Live` / `Sandbox` / `Spec-mock` badge status reporting.
4. **Persona Fixtures:** Add fixtures covering all personas and edge cases (Dada ji passbook, partnership D7 switch, NRI partner, CC/OD account, sweep/MOD credits, tampered PDF, Sahayak helper, first-time filer).
5. **External kickoffs owned by Kriti:** Start AA sandbox signup, Meta app + test number + spare-SIM real demo number (with `UdyamVani` business profile & permanent System User token) + draft WhatsApp Flow, 6-language `WAIT`/utility template submissions.

The contract migration is in `app/contracts/migrate.py`. Adapter outcomes use `app/contracts/adapters.py` and `fixtures/integrations.json`. Persona inputs and expected outcomes are in `fixtures/personas.json`. Run `python -m pytest tests/contracts` from the repository root. A sandbox response or a local fixture does not establish provider approval. Record each external submission against its provider receipt.

---

## H3–H20: Parallel Lanes (One Agent per Worktree / Branch)

### Lane 0: Live WhatsApp Channel (`P0` — Never Mocked)
- **Owns:** `app/channels/` (`meta`, `sandbox`, `web` parity), `app/speech/` (shared media/ffmpeg pipeline), WhatsApp Flow endpoint.
- **H0–H2 Setup:** Meta WABA + test number (max 5 dev phones) + spare-SIM real demo number so any judge can message it; permanent System User token in `.env` secrets; webhook on a stable public HTTPS host (not a laptop tunnel).
- **H2–H8 Channel Adapter (Real API):**
  - Inbound: text, voice note (`audio/ogg`), image, document/PDF, button + list replies; download media immediately; dedupe by `message_id`; store `wa_id` AND `bsuid`.
  - Outbound: text, reply buttons, list messages, OGG/Opus voice notes (`voice: true`, within `rules.whatsapp_limits.voice_note_play_icon_max_kb`), documents (drafted ITR/BS/P&L PDFs).
  - Per-user send queue (spaced per `rules.flow.send_queue_spacing_seconds`), retry `131056` with backoff, status webhooks logged.
  - Submit utility templates in all 6 languages for `> 24h` outreach.
- **H8–H16 WhatsApp Flows:** Draft-mode RSA-encrypted Flow for bank PDF password capture (publish if Meta checks pass); optional profile/consent form.
- **Rule:** `/try` uses the exact same engine via the `web` adapter — zero separate logic. Must pass Integration 1 (`H20`) on real WhatsApp.

### Lane A: Conversation Engine & NLU (`app/engine/`, `app/nlu/`, language JSONs)
- Language-first S0 (6-row native picker or auto-detect confirm) + invariant `trust_line` on every entry path and language (`greeting` + money/OTP-channel promise).
- Universal financial read-backs (`Yes` / `Badlo` / `Phir suno`) with voice in words + digits in text, natural-language & field-list `"Badlo"` correction.
- Table-driven Indian/regional number parser (`hazaar/lakh/crore`, `sava/saade/paune/dedh/dhai`, native digits) + Indian-words TTS formatter (`1–99` tables + `"rupaye"`).
- Async WhatsApp media burst buffer (silence timer, `sha256` dedupe, voice-caption attachment, grouped read-back), per-user send queue wiring, 6-language Unicode code-point CI + automatic button→list fallback.

### Lane B: Documents & Forensics (`app/documents/`)
- D4 balance-chain gate and delta-derived `Dr`/`Cr`; sweep/MOD/FD/own-transfer/disbursal/reversal netting (listed & tagged, never deleted).
- CC/OD detection (`Dr` + monthly `"INT"` + Limit/DP) and RBI SMA-1/SMA-2/90-day out-of-order checks; trade-name linking chain.
- Multi-photo passbook verification (cover + continuous pages, reject compressed summaries, trigger AA fetch offer).
- PDF tamper forensics (`%%EOF`/`xref`, `CreationDate` vs `ModDate`, `Producer`/`Creator`, fonts, text-vs-OCR, hidden text, `"Page X of Y"`, duplicate UTRs) + provenance levels `L1–L4` + neutral hard-fail without triggering `WAIT`.
- Consented bank-format PDF unlock; UIDAI Aadhaar Secure QR signature verification + in-process 8-digit & QR image masking before disk/external calls.

### Lane C: Tax & Rules (`app/checks/`, `app/engine/S4*`, `app/engine/S5*`)
- Tax-year-keyed rules (`Income-tax Act 1961` FY 25-26 vs `2025` FY 26-27); full ITR-4 exclusions & routing (44ADA stays ITR-4; commission/agency → ITR-3/5 + CA flag).
- Strict s.44AD 6%/8% due-date split (cash deposits stay 8%); belated mandatory new regime; s.87A marginal relief; firm 30% + cess; s.234A/B/C/F computation labelled `"estimate"`.
- Two-window turnover checks (FY 25-26 full statement vs D4 6-month window, whole QRMP quarters only) + directional GST-vs-ITR (`10%`) vs Bank-vs-GST (`+25%`/`<50%`) + P&L-vs-ITR parity + due-date-gated `W_GST_RETURNS_MISSING` + `W_LOW_BANK_USE` threshold fix.
- CBDT-aligned BS/P&L sum & `capital >= 0` validation gates; D11/D14 drafts from full-FY statement + 4 FY-end voice questions; projected BS; sub-`2L` pre-87A optional rule; login-before-D5/D6 order; full S4 recheck on `WAIT` exit.

### Lane D: Identity & Security (`app/deletion/`, `app/pages/status*`, auth middleware)
- `wa_id` + `bsuid` → multi-profile PIN lock (resettable via ERI/AA OTP, never last-4 Aadhaar) → `(case_id, pan)` cases.
- S3A owner vs family-helper vs PAN-registered `Sahayak` mode (blind to PII drafts, owner-phone consents, PoA restriction); unregistered `> 3` unrelated PAN / fee-talk throttle + `"Is this real?"` upfront-fee flagger.
- `/s/{token}` PII-free `GET`, `wa.me` one-time confirm → 15-min device-bound session, separate revocable 128-bit view/approve tokens, `POST` approval → immutable `consents` record; updated `helper_share`.
- PII-free 1-year DPDP audit logging, encrypted doc/message storage + field-level PAN/account encryption, PII tokenisation before LLM/OCR calls, `/sim/filing` user scoping, `/admin` SSO + role + audit log.

### Lane E: Integrations (`app/itr_sim/`, `app/reminders/`, external adapters)
- ERI Type 2 spec-mock (`login`, `add_client` 7d, `get_prefill`, `validate`, `submit`, `everify` OTP/DSC/EVC, `"SIMULATED"` ack PDF).
- AA sandbox client (live consent + FI fetch → `L1` bank data) with automatic fixture fallback.
- GST Search Taxpayer, Udyam portal, ICAI Verify UDIN, MCA CIN adapters with automatic fixture fallback.
- Utility template `WAIT`/deadline scheduler (`bank_share_monthly` gated to `W_LOW_BANK_USE`; month 3 & 6 nudges for `W_BOUNCES`) + `Live`/`Sandbox`/`Spec-mock` badge status provider.

### Lane F: Web & Cheap-Phone UI (`app/pages/`, static assets, Dockerfile)
- `/try` browser chat on `web` adapter: native-script 6-language start screen, tap-to-start/stop recorder (`audio/webm;codecs=opus` + `audio/mp4`), `getUserMedia` check + Chrome/Safari 2-step guide, client EXIF/HEIC-safe resize (~2000px JPEG ~0.8) + chunked resumable upload with `message_id` dedupe.
- `/s/{token}` & `/sim/filing` with tap-triggered `"Suno"` audio player, `>= 48px` tap targets, `>= 18px` body font, 320px/200%-font-scale resilience, system Indic fonts, offline cached status.
- Lender handoff summary view showing `L1–L4` provenance badges; `/admin` dashboard with integration badges, timeline, fast-forward controls.

### Lane G: QA & Demo (`tests/e2e/`, CI checks, demo assets)
- Golden-path E2E test (Dada ji passbook → ITR-4 draft → read-back → lender handoff).
- Full persona & edge-case tests (`07_TESTS_AND_DEMO.md` + Section 11 of canonical spec) reading thresholds from `data/*.json`.
- CI gate asserting `trust_line` invariant across `entry_path × 6 languages` and WhatsApp Unicode code-point limits + staging send check.
- Demo assets: `wa.me` link + QR on slide 1, backup recording of real WhatsApp + `/try`, judge test script.

### Lane L: Languages (`data/*.json` text)
- Owns all 6-language text in `data/*.json`, including WhatsApp template text. Must pass Lane A's code-point and label-limit check.

### Shared ownership
- Template text: Lane L. Template sending and registration code: Lane 0. Code-point and label-limit CI code: Lane A.
- The turnover check stays in `app/contracts/turnover.py`. Lane C may move it into `app/checks/` with its tests.

---

## Merging a Lane

1. Verify the lane's report confirms `pytest` + golden-path pass and lists shared paths touched.
2. Run a second-opinion review on the lane branch (`"Review the changes on this branch compared with main. Do not edit files. Report actionable findings with file locations, evidence and uncertainty. Follow AGENTS.md."`).
3. Fix review findings and re-run tests.
4. Update branch from `main`, re-run tests, normal-merge (no squash) into `main`, and push.
5. Run the full golden-path and persona suite on `main` after every merge, redeploy the HTTPS host, and archive the lane worktree once merged.
