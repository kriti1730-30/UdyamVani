"""PII-free audit events for Lane B (DPDP; canonical spec 6.3).

Events carry IDs, hashes and times only: never message bodies, PAN, Aadhaar, account numbers or
passwords. They go to the "app.audit" logger until Lane D's audit store exists; Lane D can
route that logger into it without changing callers.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

log = logging.getLogger("app.audit")


def record(event: str, **fields: object) -> dict[str, object]:
    entry = {"event": event, "at": datetime.now(timezone.utc).isoformat(), **fields}
    log.info("audit %s", entry)
    return entry
