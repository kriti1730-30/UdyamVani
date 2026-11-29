"""Per-user send queue (canonical spec 8.1, "Per-User Send Queue").

Each user has one queue: messages to him go out one at a time, in order, spaced
rules.flow.send_queue_spacing_seconds apart, so he never gets a burst. A send that fails with
Meta's error rules.flow.send_queue_retry_code (131056, too many messages to one user) is retried
with exponential backoff. Other failures are logged and the queue moves on.

Different users are independent: each has its own worker thread, started when a message is
queued and stopped when his queue is empty. Tests use threaded=False, which runs each send at
once in the caller's thread and waits with the given sleep function.
"""

from __future__ import annotations

import itertools
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from app.content import get_content

log = logging.getLogger("app.channels.send_queue")

Job = Callable[[], str]  # sends one message and returns the channel's message id


@dataclass
class Ticket:
    id: str
    user: str
    kind: str
    status: str = "queued"  # queued, sent or failed
    message_id: str | None = None  # the wamid once sent
    attempts: int = 0
    error_code: int | None = None
    done: threading.Event = field(default_factory=threading.Event)


@dataclass
class _UserQueue:
    jobs: deque[tuple[Ticket, Job]] = field(default_factory=deque)
    running: bool = False
    last_sent: float | None = None


class SendQueue:
    def __init__(
        self,
        *,
        spacing_seconds: float | None = None,
        retry_code: int | None = None,
        max_retries: int = 5,
        backoff_seconds: float = 4.0,
        threaded: bool = True,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        flow = get_content().rules["flow"]
        self.spacing = float(flow["send_queue_spacing_seconds"] if spacing_seconds is None else spacing_seconds)
        self.retry_code = int(flow["send_queue_retry_code"] if retry_code is None else retry_code)
        self.max_retries = max_retries
        self.backoff = backoff_seconds
        self.threaded = threaded
        self.sleep = sleep
        self.clock = clock
        self._users: dict[str, _UserQueue] = {}
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self.tickets: dict[str, Ticket] = {}

    def submit(self, user: str, job: Job, kind: str = "message") -> str:
        """Queue one send for this user; returns the ticket id."""
        ticket = Ticket(id=f"q{next(self._ids)}", user=user, kind=kind)
        self.tickets[ticket.id] = ticket
        if len(self.tickets) > 5000:
            for old in list(self.tickets)[:1000]:
                if self.tickets[old].done.is_set():
                    del self.tickets[old]
        with self._lock:
            queue = self._users.setdefault(user, _UserQueue())
            queue.jobs.append((ticket, job))
            start = not queue.running
            queue.running = True
        if start:
            if self.threaded:
                threading.Thread(target=self._drain, args=(user,), daemon=True, name="send-queue").start()
            else:
                self._drain(user)
        return ticket.id

    def wait(self, timeout: float = 60.0) -> bool:
        """Wait until every queued send has finished. True if they all did."""
        deadline = time.monotonic() + timeout
        for ticket in list(self.tickets.values()):
            if not ticket.done.wait(max(0.0, deadline - time.monotonic())):
                return False
        return True

    def _drain(self, user: str) -> None:
        while True:
            with self._lock:
                queue = self._users[user]
                if not queue.jobs:
                    queue.running = False
                    return
                ticket, job = queue.jobs.popleft()
            if queue.last_sent is not None:
                wait = queue.last_sent + self.spacing - self.clock()
                if wait > 0:
                    self.sleep(wait)
            self._run(ticket, job)
            queue.last_sent = self.clock()

    def _run(self, ticket: Ticket, job: Job) -> None:
        delay = self.backoff
        while True:
            ticket.attempts += 1
            try:
                ticket.message_id = job()
                ticket.status = "sent"
                log.info("sent %s %s as %s", ticket.kind, ticket.id, ticket.message_id)
                break
            except Exception as exc:  # noqa: BLE001 - one failed send must not stop his queue
                code = getattr(exc, "code", None)
                ticket.error_code = code
                if code == self.retry_code and ticket.attempts <= self.max_retries:
                    log.warning("rate limited (%s) on %s; retry in %.1f s", code, ticket.id, delay)
                    self.sleep(delay)
                    delay *= 2
                    continue
                ticket.status = "failed"
                log.error("send %s %s failed: %s", ticket.kind, ticket.id, type(exc).__name__ if code is None else code)
                break
        ticket.done.set()


_queue: SendQueue | None = None


def get_send_queue() -> SendQueue:
    """The process-wide queue used by the live meta channel."""
    global _queue
    if _queue is None:
        from app.channels.settings import get_lane_settings

        lane = get_lane_settings()
        _queue = SendQueue(max_retries=lane.send_queue_max_retries, backoff_seconds=lane.send_queue_backoff_seconds)
    return _queue
