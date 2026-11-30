"""Build data/messages_gu.json, messages_mr.json, messages_ta.json and messages_te.json.

Run once, offline from the server. A second run skips strings already translated.
The first run records the message ids it saw; a later run prints any ids added since.

    .venv\\Scripts\\python.exe scripts\\build_translations.py
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.content import Content  # noqa: E402
from app.speech.sarvam_translate import SarvamTranslator, limits_from_rules  # noqa: E402

DATA = ROOT / "data"
LANGS = ("gu", "mr", "ta", "te")
SNAPSHOT = ROOT / "files" / "translation_ids_first.json"
REPORT = ROOT / "translations_report.md"

log = logging.getLogger("build_translations")


def _ids(messages: dict) -> list[str]:
    return sorted(key for key in messages if isinstance(key, str) and not key.startswith("_"))


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _check(messages: dict, built: dict, lang: str, limits) -> None:
    import re

    placeholder = re.compile(r"\{[A-Za-z0-9_]+\}")
    caps = {"text": limits.body, "button": limits.button, "list_button": limits.list_button, "row": limits.row, "desc": limits.desc}
    for message_id in _ids(messages):
        source = messages[message_id]
        item = built[message_id]
        text = item.get(lang) or ""
        if text and set(placeholder.findall(source.get("hi") or source.get("en") or "")) != set(placeholder.findall(text)):
            raise SystemExit(f"{message_id} lost a placeholder in {lang}")
        if text and len(text) > caps["text"]:
            raise SystemExit(f"{message_id} {lang} text is over {caps['text']}")
        for button in item.get("buttons") or []:
            if len(button.get(lang) or "") > caps["button"]:
                raise SystemExit(f"{message_id} button {button.get('id')} is over {caps['button']}")
        menu = item.get("list") or {}
        title = (menu.get("button") or {}).get(lang) or ""
        if title and len(title) > caps["list_button"]:
            raise SystemExit(f"{message_id} list button is over {caps['list_button']}")
        for row in menu.get("rows") or []:
            if len(row.get(lang) or "") > caps["row"]:
                raise SystemExit(f"{message_id} row {row.get('id')} is over {caps['row']}")
            desc = row.get(f"{lang}_desc") or ""
            if len(desc) > caps["desc"]:
                raise SystemExit(f"{message_id} row {row.get('id')} description is over {caps['desc']}")


def _report(flagged: list[dict], added: list[str]) -> None:
    lines = [
        "# Translation check",
        "",
        "Built from data/messages.json with sarvam-translate:v1 (formal).",
        "A native speaker should read every item below. Ids and placeholders were kept.",
        "Strings already written in data/messages.json were copied, not translated again.",
        "",
        "## Message ids added after the first run",
        "",
    ]
    lines.extend(f"- {item}" for item in added)
    if not added:
        lines.append("- None.")
    lines.extend(["", "## Flagged or shortened strings", ""])
    if not flagged:
        lines.append("None.")
    else:
        for item in flagged:
            text = (item.get("text") or "").replace("\n", " ")
            lines.append(f"- {item.get('lang')}: {item.get('where')} — {item.get('reason')}")
            if text:
                lines.append(f"  {text}")
    lines.append("")
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    if not settings.sarvam_api_key and not settings.translate_api_key:
        print("SARVAM_API_KEY is not set")
        return 1
    messages = json.loads((DATA / "messages.json").read_text(encoding="utf-8"))
    rules = json.loads((DATA / "rules.json").read_text(encoding="utf-8"))
    limits = limits_from_rules(rules)
    current = _ids(messages)
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    if not SNAPSHOT.is_file():
        SNAPSHOT.write_text(json.dumps(current), encoding="utf-8")
    first = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    added = [item for item in current if item not in first]

    translator = SarvamTranslator(
        settings.translate_api_key or settings.sarvam_api_key,
        model=(settings.sarvam_translate_model or "").strip() or "sarvam-translate:v1",
        files_dir=settings.files_dir,
        limits=limits,
        workers=1,
        pace_seconds=0.8,
    )
    for lang in LANGS:
        built = translator.build(messages, lang)
        _check(messages, built, lang, limits)
        target = DATA / f"messages_{lang}.json"
        temporary = target.with_suffix(".json.tmp")
        _write(temporary, built)
        temporary.replace(target)
        print(f"wrote {target.name}")

    content = Content(DATA)
    for lang in LANGS:
        greeting = content.message("greeting", lang)
        consent = content.message("consent_ask", lang)
        if not greeting.text or not consent.buttons:
            raise SystemExit(f"{lang} did not load")
        print(f"loaded {lang} greeting={greeting.text[:40]!r} buttons={len(consent.buttons)}")

    _report(translator.flagged, added)
    print(f"flagged {len(translator.flagged)}")
    print("ids added since the first run:", ", ".join(added) if added else "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
