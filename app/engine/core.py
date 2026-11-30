"""Shared engine code: one turn of the conversation.

handle() finds or makes the user, turns a voice note into text with speech-to-text, runs the
handler of his stage, saves where he is, logs the turn and returns the replies: messages from
data/messages.json in his language. A stage file defines handle(turn) (and enter(turn), run when
the conversation arrives at the stage) and adds replies with turn.say(message_id) or waits for
an answer with turn.ask(message_id).

ENABLE_LANE_A switches the conversation engine on. Off, only the S0 greeting stub from the
foundation runs, exactly as before.

One engine for every channel: /web/message (app/channels/web.py) and the WhatsApp adapters
(Channel.handle_webhook) both call handle(inbound). Typed text and voice transcripts go through
the same understanding (app.nlu) in all six languages.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

from sqlmodel import Session, select

from app.channels.base import InboundMessage
from app.config import get_settings
from app.content import Message, get_content
from app.db import session_scope
from app.engine import compose as composer
from app.engine.common import Spoken, enabled, expected_answers, language_name, restore as _restore, store as _store
from app.engine import ports
from app.engine import s0_start, s1_questions, s2_plan, s3_papers, s4_checks, s5_filing, s6_loan_ready, s7_after, wait
from app.engine import state as engine_state
from app.models import BusinessDoc, Document, Event, LoanWarning, MessageLog, Profile, User, utcnow
from app.nlu import Match, Understanding, get_nlu
from app.speech import SpeechToText, Transcript, get_stt

log = logging.getLogger("app.engine")

# users.stage -> the file that handles it.
STAGES: dict[str, ModuleType] = {
    "S0": s0_start,
    "S1": s1_questions,
    "S2": s2_plan,
    "S3": s3_papers,
    "S4": s4_checks,
    "S5": s5_filing,
    "S6": s6_loan_ready,
    "S7": s7_after,
    "WAIT": wait,
}

# What he can say at any step (02_USER_FLOW.md, "How every step is delivered", point 5).
# Matched by id, so the rules fallback hears the English word; the language model hears the rest.
GLOBAL_COMMANDS = ("repeat", "slower", "status", "help", "pause", "language", "delete")
CORE_STEPS = ("language_ask", "slow_mode_offer", "delete_request_confirm")


@dataclass
class Turn:
    """One message from him, and the replies to it."""

    db: Session
    user: User
    inbound: InboundMessage
    text: str  # what he typed, or the transcript of his voice note
    transcript: Transcript | None = None
    replies: list[Message] = field(default_factory=list)
    speech: list[str] = field(default_factory=list)  # what each reply's voice note says
    redact_inbound: bool = False  # set it when his message is a password, so it is never logged
    state: engine_state.EngineState | None = None
    profile: Profile | None = None
    nlu: Understanding | None = None
    resumed: bool = False  # he came back after "later" / pause

    # His language and where he is

    @property
    def lang(self) -> str:
        """His language, or DEFAULT_LANGUAGE until he has one."""
        return self.user.language or get_settings().default_language

    @property
    def step(self) -> str | None:
        return self.state.step if self.state else None

    @property
    def data(self) -> dict[str, Any]:
        return self.state.data

    @property
    def content(self):
        return get_content()

    @property
    def is_voice(self) -> bool:
        return self.inbound.type == "audio"

    @property
    def has_file(self) -> bool:
        return self.inbound.type in ("document", "image")

    # Replies

    def say(self, message_id: str, lang: str | None = None, **values: Any) -> Message:
        """Add a reply: the message from data/messages.json in his language."""
        lang = lang or self.lang
        text_values = {k: (v.text if isinstance(v, Spoken) else v) for k, v in values.items()}
        message = self.content.message(message_id, lang, **text_values)
        if any(isinstance(v, Spoken) for v in values.values()):
            speech_values = {k: (v.speech if isinstance(v, Spoken) else v) for k, v in values.items()}
            speech = self.content.text(message_id, lang, **speech_values)
        else:
            speech = message.text
        self.replies.append(message)
        self.speech.append(speech)
        return message

    def ask(self, message_id: str, lang: str | None = None, **values: Any) -> Message:
        """Say the message and wait for its answer."""
        if self.state.step != message_id:
            self.data["misses"] = 0
        self.state.step = message_id
        self.data["ask_values"] = _store(values)
        self.data["ask_lang"] = lang
        return self.say(message_id, lang, **values)

    def reask(self) -> None:
        """Say the waiting question again, with the same values."""
        if self.state.step:
            self.say(self.state.step, self.data.get("ask_lang"), **_restore(self.data.get("ask_values", {})))

    # Understanding

    def tapped(self) -> tuple[str, str] | None:
        """(message id, option) of the button or list row he tapped."""
        reply = self.inbound.reply_id or ""
        if ":" in reply:
            message_id, _, option = reply.partition(":")
            return message_id, option
        return None

    def answer(self, message_id: str | None = None, extra: Sequence[Mapping[str, Any]] = ()) -> Match | None:
        """His answer to the step: the option he tapped, or what understanding makes of his words."""
        message_id = message_id or self.state.step
        tap = self.tapped()
        if tap is not None:
            return Match(answer_id=tap[1]) if tap[0] == message_id else None
        if not self.text.strip():
            return None
        expected = expected_answers(message_id) + list(extra)
        return (self.nlu or get_nlu()).match(message_id, expected, self.text, self.lang)

    def not_understood(self) -> None:
        """didnt_understand_1, then didnt_understand_2 with the buttons, then slow mode and a helper."""
        if self.resumed:
            self.reask()
            return
        misses = int(self.data.get("misses", 0)) + 1
        self.data["misses"] = misses
        tries = self.content.rules["flow"]["max_reask_before_buttons"]
        if misses < tries:
            self.say("didnt_understand_1")
            self.reask()
        elif misses == tries:
            self.say("didnt_understand_2")
            self.reask()
        else:
            self.say("helper_share")
            self._detour("slow_mode_offer")

    def _detour(self, message_id: str) -> None:
        """Ask a core question, then come back to the waiting step."""
        if self.state.step not in CORE_STEPS:
            self.data["return"] = {"step": self.state.step, "values": self.data.get("ask_values", {}),
                                   "lang": self.data.get("ask_lang")}
        self.ask(message_id)

    def back(self) -> None:
        """Return to the step a core question interrupted, and ask it again."""
        saved = self.data.pop("return", None) or {}
        self.state.step = saved.get("step")
        self.data["ask_values"] = saved.get("values", {})
        self.data["ask_lang"] = saved.get("lang")
        self.data["misses"] = 0
        if self.state.step:
            self.reask()
        else:
            stage_module(self.user.stage).enter(self)

    def readback(self, message_id: str, for_step: str, option: str, keep: Any = None, **values: Any) -> None:
        """Read his answer back before saving it (q2_readback, q3_readback or readback_value).
        `keep` is saved with the answer (for example the amount) until he says yes."""
        self.data["pending"] = {"step": for_step, "option": option, "value": keep,
                                "values": self.data.get("ask_values", {}), "lang": self.data.get("ask_lang")}
        self.ask(message_id, **values)

    def pending(self) -> dict[str, Any]:
        return self.data.get("pending") or {}

    def reask_pending(self) -> None:
        """He said no to a read-back: ask the original question again."""
        pending = self.data.pop("pending", None) or {}
        self.ask(pending["step"], pending.get("lang"), **_restore(pending.get("values", {})))

    # Moving on

    def go(self, stage: str) -> None:
        """Move to a stage and run its start."""
        self.user.stage = stage
        self.state.step = None
        self.event("stage_reached", stage)
        stage_module(stage).enter(self)

    def event(self, name: str, value: Any = None) -> None:
        self.db.add(Event(user_id=self.user.id, name=name, value=None if value is None else str(value)))

    # The case

    def docs(self) -> dict[str, str]:
        return self.data.setdefault("docs", {})

    def set_doc(self, code: str, status: str, **extracted: Any) -> None:
        """Record a paper's status in the checklist and in documents / business_docs."""
        self.docs()[code] = status
        if code in ("TYPE_PROOF", "BANK_SET"):
            kind = "type_proof" if code == "TYPE_PROOF" else "bank_set"
            row = self.db.exec(select(BusinessDoc).where(BusinessDoc.user_id == self.user.id,
                                                         BusinessDoc.kind == kind)).first()
            row = row or BusinessDoc(user_id=self.user.id, kind=kind, item=extracted.pop("item", kind))
            row.status = status
            row.extracted_json = extracted or row.extracted_json
            self.db.add(row)
            return
        row = self.db.exec(select(Document).where(Document.user_id == self.user.id, Document.code == code)).first()
        row = row or Document(user_id=self.user.id, code=code)
        row.status = status
        if extracted:
            row.extracted_json = extracted
        if status in ("received", "verified", "demo"):
            row.received_at = utcnow()
        self.db.add(row)

    def snapshot(self) -> ports.Snapshot:
        p = self.profile
        return ports.Snapshot(
            user_id=self.user.id, language=self.user.language, sector=p.sector, agri_purpose=p.agri_purpose,
            loan_type=p.loan_type, amount=p.amount, category=p.category, route=p.route,
            loan_history=p.loan_history, business_type=p.business_type, gst_registered=p.gst_registered,
            gst_scheme=p.gst_scheme, filed_itr_before=p.filed_itr_before, documents=dict(self.docs()),
            itr_filed=bool(self.data.get("itr_filed")), itr_verified=bool(self.data.get("itr_verified")),
            drafts_ready=bool(self.data.get("drafts_ready")),
        )

    def sync_warnings(self) -> list[LoanWarning]:
        """Ask the checks which warnings apply now; open new ones, resolve the rest. Returns the open ones."""
        catalogue = {w["id"]: w for w in self.content.warnings["warnings"]}
        hits = {h.code: h for h in ports.checks().evaluate(self.snapshot()) if h.code in catalogue}
        rows = self.db.exec(select(LoanWarning).where(LoanWarning.user_id == self.user.id,
                                                      LoanWarning.status == "open")).all()
        open_codes = {row.code for row in rows}
        for row in rows:
            if row.code not in hits:
                row.status, row.resolved_at = "resolved", utcnow()
                self.db.add(row)
        for code, hit in hits.items():
            if code not in open_codes:
                row = LoanWarning(user_id=self.user.id, code=code, bucket=catalogue[code]["bucket"],
                                  where=hit.where or catalogue[code].get("where"))
                self.db.add(row)
                rows.append(row)
                self.event("warning_raised", code)
        self.db.flush()
        return [row for row in rows if row.status == "open"]


def handle(inbound: InboundMessage, *, stt: SpeechToText | None = None) -> list[Message]:
    """Run one turn for a message from him and return the replies, in order."""
    if enabled():
        engine_state.ensure_table()
    with session_scope() as db:
        user = _find_or_make_user(db, inbound)
        transcript = None
        text = inbound.text or ""
        if inbound.type == "audio":
            transcript = (stt or get_stt()).transcribe(inbound.media or b"", user.language)
            text = transcript.text
        turn = Turn(db=db, user=user, inbound=inbound, text=text, transcript=transcript)
        if not enabled():
            _stage_handler(user.stage)(turn)
            replies: list[Message] = list(turn.replies)
        else:
            turn.state = engine_state.load(db, user.id)
            turn.profile = db.get(Profile, user.id) or Profile(user_id=user.id)
            turn.nlu = get_nlu()
            _run(turn)
            db.add(turn.profile)
            engine_state.save(db, turn.state)
            replies = composer.compose(composer.Said(m, s) for m, s in zip(turn.replies, turn.speech))
            turn.replies = list(replies)
        if inbound.channel == user.channel:
            # His own channel's last message (WhatsApp's 24-hour window). A WhatsApp case he
            # continues in the browser chat does not reopen the WhatsApp window.
            user.last_inbound_at = utcnow()
        db.add(user)
        _log(db, turn)
        return replies


def _run(turn: Turn) -> None:
    if turn.user.language is None:
        STAGES["S0"].handle(turn)  # the language picker or the auto-detect confirmation
        return
    if turn.is_voice and not turn.text.strip():
        turn.say("silent_audio")
        turn.reask()
        return
    if turn.data.pop("paused", False):
        turn.resumed = True
    if turn.step in CORE_STEPS:
        _core_step(turn)
        return
    if _global_command(turn):
        return
    if s1_questions.changing(turn):  # he is changing one of the five answers
        s1_questions.handle(turn)
        return
    _stage_handler(turn.user.stage)(turn)


def _global_command(turn: Turn) -> bool:
    tap = turn.tapped()
    if tap and tap[0] == s1_questions.CHANGE and tap[1] in s1_questions.QUESTIONS and turn.user.stage != "S0":
        s1_questions.start_change(turn, tap[1])
        return True
    if tap and tap[0] == "language_ask":
        turn.data["return"] = {"step": turn.step, "values": turn.data.get("ask_values", {}),
                               "lang": turn.data.get("ask_lang")}
        turn.state.step = "language_ask"
        _core_step(turn)
        return True
    if tap or not turn.text.strip() or turn.has_file:
        return False
    match = (turn.nlu or get_nlu()).match("global", [{"id": c} for c in GLOBAL_COMMANDS], turn.text, turn.lang)
    if match is None or match.confidence < 1.0:  # only a clear command interrupts a step
        return False
    command = match.answer_id
    if command == "repeat":
        turn.reask()
    elif command == "slower":
        turn.user.mode = "slow"
        turn.reask()
    elif command == "help":
        turn.say("help")
        turn.reask()
    elif command == "status":
        done, total, next_name = s3_papers.progress(turn)
        warnings_count = len(turn.db.exec(select(LoanWarning).where(LoanWarning.user_id == turn.user.id,
                                                                    LoanWarning.status == "open")).all())
        turn.say("status", done=done, total=total, next=next_name, warnings_count=warnings_count)
        turn.reask()
    elif command == "pause":
        turn.say("pause")
        turn.data["paused"] = True
    elif command == "language":
        turn._detour("language_ask")
    elif command == "delete":
        turn._detour("delete_request_confirm")
    return True


def _core_step(turn: Turn) -> None:
    step = turn.step
    match = turn.answer()
    if step == "language_ask":
        languages = turn.content.languages
        if match is None or match.answer_id not in languages:
            turn.not_understood()
            return
        turn.user.language = match.answer_id
        turn.event("language_changed", match.answer_id)
        turn.say("language_changed", language_name=language_name(match.answer_id))
        saved = turn.data.get("return") or {}
        saved["lang"] = None  # ask again in the new language
        turn.data["return"] = saved
        turn.back()
    elif step == "slow_mode_offer":
        if match is None:
            turn.not_understood()
            return
        if match.answer_id == "slow":
            turn.user.mode = "slow"
        turn.back()
    elif step == "delete_request_confirm":
        if match is None:
            turn.not_understood()
            return
        if match.answer_id == "yes_delete":
            lang = turn.lang
            _delete(turn)
            turn.say("data_deleted", lang=lang)
        else:
            turn.back()


def _delete(turn: Turn) -> None:
    """He asked to delete his data. Lane D owns deletion (app.deletion.delete_user); until it is
    exported, this clears what the engine keeps and starts him again from the language picker."""
    from importlib import import_module

    deletion = import_module("app.deletion")
    if callable(getattr(deletion, "delete_user", None)):
        deletion.delete_user(turn.db, turn.user.id)
    else:
        for model in (Document, BusinessDoc, LoanWarning):
            for row in turn.db.exec(select(model).where(model.user_id == turn.user.id)).all():
                turn.db.delete(row)
        turn.profile = Profile(user_id=turn.user.id)
        existing = turn.db.get(Profile, turn.user.id)
        if existing is not None:
            turn.db.delete(existing)
            turn.db.flush()
    turn.event("deleted")
    turn.user.language, turn.user.mode, turn.user.consent_at, turn.user.stage = None, None, None, "S0"
    turn.state.step = None
    turn.state.data = {}


def _find_or_make_user(db: Session, inbound: InboundMessage) -> User:
    web = inbound.channel == "web"
    key = User.web_session if web else User.wa_id
    user = db.exec(select(User).where(key == inbound.user_key)).first()
    if user is None:
        user = User(channel=inbound.channel)
        if web:
            user.web_session = inbound.user_key
        else:
            user.wa_id = inbound.user_key
        if inbound.profile_name:
            user.first_name = inbound.profile_name.split()[0]
        db.add(user)
        db.flush()
    return user


def stage_module(stage: str) -> ModuleType:
    """The stage's file; for S4 and S5 (Lane C), the labelled fixture until Lane C's file has enter()."""
    module = STAGES[stage]
    if enabled() and stage in ("S4", "S5") and not callable(getattr(module, "enter", None)):
        from app.engine import lane_c_fixture

        return lane_c_fixture.STAGES[stage]
    return module


def _stage_handler(stage: str) -> Callable[[Turn], None]:
    handler = getattr(stage_module(stage) if stage in STAGES else None, "handle", None)
    if handler is None:
        raise NotImplementedError(f"stage {stage!r} has no handler yet")
    return handler


def _log(db: Session, turn: Turn) -> None:
    inbound, transcript = turn.inbound, turn.transcript
    db.add(
        MessageLog(
            user_id=turn.user.id,
            direction="in",
            type=inbound.type,
            message_id=inbound.message_id,
            text=None if turn.redact_inbound else (inbound.text or inbound.reply_id or inbound.caption),
            transcript=None if turn.redact_inbound or transcript is None else transcript.text,
            confidence=None if transcript is None else transcript.confidence,
            language=(transcript.language if transcript else None) or turn.user.language,
        )
    )
    for reply in turn.replies:
        db.add(
            MessageLog(
                user_id=turn.user.id,
                direction="out",
                type="interactive" if reply.buttons or reply.list_menu else "text",
                message_id=reply.id,
                text=reply.text,
                language=reply.lang,
            )
        )
