"""Plays a persona's answers through /web/message and checks the message ids that come back.

    from tests.e2e.helper import tap, upload, voice

    def test_persona_7_crop_farmer(chat):
        chat.play([
            ("namaste", ["greeting", ...]),          # typed text
            (tap("q1_sector:agriculture"), [...]),   # a tapped button or list row
            (voice("fasal ke liye"), [...]),         # a voice note
            (upload("ais.pdf", data, "application/pdf"), [...]),
        ])

Each step is (what he sends, the message ids from data/messages.json expected back, in order).
voice() sends test audio that the mock speech-to-text hears as the given words. The `chat`
fixture (tests/e2e/conftest.py) is a fresh WebChat; chat.history keeps every full reply, for
checks beyond the ids (for example each reply's "lang").
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Send:
    """What he sends in one step."""

    text: str | None = None
    reply: str | None = None
    file: tuple[str, bytes, str] | None = None  # (file name, bytes, MIME type)

    def describe(self) -> str:
        if self.reply:
            return f"tap {self.reply!r}"
        if self.file:
            name, content, mime_type = self.file
            if mime_type.startswith("audio/"):
                return f"voice {content.decode('utf-8', 'replace')!r}"
            return f"file {name!r}" + (f" with {self.text!r}" if self.text else "")
        return f"text {self.text!r}"


def text(words: str) -> Send:
    return Send(text=words)


def tap(reply_id: str) -> Send:
    """A tapped button or list row, as "<step>:<option>"."""
    return Send(reply=reply_id)


def voice(words: str) -> Send:
    """A voice note that the mock speech-to-text hears as `words`."""
    return Send(file=("voice.webm", words.encode("utf-8"), "audio/webm"))


def upload(filename: str, content: bytes, mime_type: str, caption: str | None = None) -> Send:
    """A document or photo. Use made-up files only, never a real document."""
    return Send(text=caption, file=(filename, content, mime_type))


class WebChat:
    """One person's chat through /web/message. It keeps the session between messages."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self.session: str | None = None
        self.history: list[tuple[Send, list[dict[str, Any]]]] = []

    def send(self, what: Send | str) -> list[dict[str, Any]]:
        """Send one message; returns the replies."""
        what = text(what) if isinstance(what, str) else what
        fields = {"session": self.session, "text": what.text, "reply": what.reply}
        fields = {key: value for key, value in fields.items() if value is not None}
        if what.file:
            response = self.client.post("/web/message", data=fields, files={"file": what.file})
        else:
            response = self.client.post("/web/message", json=fields)
        assert response.status_code == 200, f"{what.describe()}: HTTP {response.status_code} {response.text}"
        body = response.json()
        self.session = body["session"]
        self.history.append((what, body["messages"]))
        return body["messages"]

    def ids(self, what: Send | str) -> list[str]:
        """Send one message; returns the message ids that came back."""
        return [message["id"] for message in self.send(what)]

    def play(self, steps: Iterable[tuple[Send | str, Sequence[str]]]) -> WebChat:
        """Send each step and check that exactly the expected message ids come back, in order."""
        for number, (what, expected) in enumerate(steps, start=1):
            got = self.ids(what)
            if got != list(expected):
                raise AssertionError(
                    f"step {number}: expected {list(expected)}, got {got}\n"
                    f"conversation so far:\n{self.conversation()}"
                )
        return self

    def conversation(self) -> str:
        lines = []
        for what, replies in self.history:
            lines.append(f"  he sends {what.describe()}")
            lines.append(f"    back: {[reply['id'] for reply in replies]}")
        return "\n".join(lines)


def play(client: Any, steps: Iterable[tuple[Send | str, Sequence[str]]]) -> WebChat:
    """Play the steps in a new chat; returns the chat."""
    return WebChat(client).play(steps)
