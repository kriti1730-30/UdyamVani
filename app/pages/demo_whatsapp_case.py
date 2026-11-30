"""Make a WhatsApp case for a local demo of "continue this case here", without a WhatsApp number.

    ENABLE_LANE_A=true python -m app.pages.demo_whatsapp_case [language]

Plays Dada ji's first messages through the WhatsApp adapter with the mock channel (nothing is
sent anywhere), built from fixtures/webhook_samples.json: the language, consent, the five
questions, the start of the ITR stage and one SIMULATED paper. Prints his status link /s/{token};
open it in the browser and tap "continue this case here".
"""

from __future__ import annotations

import copy
import json
import secrets
import sys
from pathlib import Path

from sqlmodel import select

from app.channels import MockChannel
from app.config import get_settings
from app.db import init_db, session_scope
from app.models import User
from app.speech import MockTTS

SAMPLES = Path(__file__).resolve().parents[2] / "fixtures" / "webhook_samples.json"
ANSWERS = ("consent_ask:start", "mode_ask:normal", "q1_sector:service", "q2_purpose:term", "q2_readback:yes",
           "q3_amount:kishor", "q4_history:never", "q5_business_type:sole_prop", "plan_start_ask:start_itr")


def _payload(samples: dict, kind: str, wa_id: str, number: int, value: str) -> tuple[dict, dict[str, bytes]]:
    payload = copy.deepcopy(samples[kind])
    change = payload["entry"][0]["changes"][0]["value"]
    change["contacts"][0]["wa_id"] = wa_id
    message = change["messages"][0]
    message["from"] = wa_id
    message["id"] = f"wamid.DEMO_{wa_id}_{number}"
    media: dict[str, bytes] = {}
    if kind == "text":
        message["text"]["body"] = value
    elif kind == "button_reply":
        message["interactive"]["button_reply"] = {"id": value, "title": value}
    else:
        message["document"]["id"] = f"DEMO_MEDIA_{number}"
        media[f"DEMO_MEDIA_{number}"] = b"SIMULATED demo paper"
    return payload, media


def make_case(language: str = "hi") -> str:
    """Play the case and return its status token."""
    init_db()
    samples = json.loads(SAMPLES.read_text(encoding="utf-8"))
    wa_id = "9198" + "".join(secrets.choice("0123456789") for _ in range(8))
    steps = [("text", "namaste"), ("button_reply", f"language_ask:{language}")]
    steps += [("button_reply", answer) for answer in ANSWERS]
    steps += [("document_pdf", "")]
    tts = MockTTS()
    for number, (kind, value) in enumerate(steps, start=1):
        payload, media = _payload(samples, kind, wa_id, number, value)
        MockChannel(media=media).handle_webhook(payload, tts=tts)
    with session_scope() as db:
        return db.exec(select(User).where(User.wa_id == wa_id)).one().status_token


if __name__ == "__main__":
    if not get_settings().enable_lane_a:
        sys.exit("Set ENABLE_LANE_A=true: the case is played through the conversation engine.")
    token = make_case(sys.argv[1] if len(sys.argv) > 1 else "hi")
    base = get_settings().public_base_url.rstrip("/") or "http://127.0.0.1:8000"
    print(f"{base}/s/{token}")
