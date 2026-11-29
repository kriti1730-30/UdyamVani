"""Lane 0: the per-user send queue (spacing, 131056 retry with backoff, independent users)."""

import pytest

from app.channels.meta import MetaApiError
from app.channels.send_queue import SendQueue
from app.content import get_content


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.slept.append(round(seconds, 3))
        self.now += seconds

    def __call__(self) -> float:
        return self.now


def make_queue(clock, **kwargs) -> SendQueue:
    return SendQueue(threaded=False, sleep=clock.sleep, clock=clock, **kwargs)


def test_spacing_and_retry_code_come_from_rules_json():
    queue = SendQueue(threaded=False)
    flow = get_content().rules["flow"]
    assert queue.spacing == flow["send_queue_spacing_seconds"]
    assert queue.retry_code == flow["send_queue_retry_code"]


def test_one_users_messages_go_out_in_order_spaced_apart():
    clock = FakeClock()
    queue = make_queue(clock)
    sent = []
    for n in range(3):
        queue.submit("91a", lambda n=n: sent.append((n, clock())) or f"wamid.{n}")
    assert [n for n, _ in sent] == [0, 1, 2]
    gaps = [b - a for (_, a), (_, b) in zip(sent, sent[1:])]
    assert gaps == [queue.spacing, queue.spacing]


def test_a_rate_limit_is_retried_with_doubling_backoff():
    clock = FakeClock()
    queue = make_queue(clock, backoff_seconds=2.0, max_retries=5)
    attempts = []

    def job():
        attempts.append(clock())
        if len(attempts) < 3:
            raise MetaApiError(400, queue.retry_code)
        return "wamid.ok"

    ticket = queue.tickets[queue.submit("91a", job)]
    assert ticket.status == "sent" and ticket.message_id == "wamid.ok" and ticket.attempts == 3
    assert clock.slept == [2.0, 4.0]


def test_retries_stop_after_the_limit_and_the_queue_moves_on():
    clock = FakeClock()
    queue = make_queue(clock, backoff_seconds=1.0, max_retries=2)

    def always_limited():
        raise MetaApiError(400, queue.retry_code)

    failed = queue.tickets[queue.submit("91a", always_limited)]
    after = queue.tickets[queue.submit("91a", lambda: "wamid.next")]
    assert (failed.status, failed.attempts, failed.error_code) == ("failed", 3, queue.retry_code)
    assert after.status == "sent"


@pytest.mark.parametrize("code", [131026, 100, None])
def test_other_errors_are_not_retried(code):
    clock = FakeClock()
    queue = make_queue(clock)

    def broken():
        raise MetaApiError(400, code) if code else RuntimeError("network")

    ticket = queue.tickets[queue.submit("91a", broken)]
    assert ticket.status == "failed" and ticket.attempts == 1 and clock.slept == []


def test_users_have_separate_queues_and_spacing():
    clock = FakeClock()
    queue = make_queue(clock)
    queue.submit("91a", lambda: "a1")
    queue.submit("91b", lambda: "b1")
    assert clock.slept == []  # a different user does not wait for the first one


def test_the_threaded_queue_sends_everything():
    queue = SendQueue(spacing_seconds=0.01)
    sent = []
    for n in range(4):
        queue.submit(f"91{n % 2}", lambda n=n: sent.append(n) or str(n))
    assert queue.wait(5)
    assert sorted(sent) == [0, 1, 2, 3]
