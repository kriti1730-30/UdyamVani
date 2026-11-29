"""Boundary for non-channel integrations. The badge describes the actual response."""
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Callable, Literal, Mapping

Mode = Literal["Live", "Sandbox", "Spec-mock"]
Payload = Mapping[str, object]
Transport = Callable[[str, Payload], Payload]
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "integrations.json"
PUBLIC_LOOKUPS = {"gst", "udyam", "udin", "mca"}


class ProviderUnavailable(Exception):
    """Provider outage. Refusals and negative lookup results are normal responses."""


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
    except ProviderUnavailable:
        if mode == "Live" and service not in PUBLIC_LOOKUPS:
            raise
        return Result("Spec-mock", fixture)
