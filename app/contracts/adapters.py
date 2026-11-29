"""Boundary for non-channel integrations. The badge describes the actual response."""
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Callable, Literal, Mapping

Mode = Literal["Live", "Sandbox", "Spec-mock"]
Payload = Mapping[str, object]
Transport = Callable[[str, Payload], Payload]
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "integrations.json"


class SandboxUnavailable(Exception):
    """The test provider is unavailable. A business refusal is a normal response."""


@dataclass(frozen=True)
class Result:
    badge: Mode
    payload: Payload


def invoke(service: str, operation: str, request: Payload, mode: Mode,
           transport: Transport | None = None) -> Result:
    """A fixture never authorises a real filing, data fetch or lender handoff."""
    fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
    fixture = fixtures[service][operation]
    if mode == "Spec-mock":
        return Result(mode, fixture)
    if mode not in ("Sandbox", "Live") or transport is None:
        raise ValueError("A configured provider is required")
    try:
        return Result(mode, transport(operation, request))
    except SandboxUnavailable:
        if mode == "Live":
            raise
        return Result("Spec-mock", fixture)
