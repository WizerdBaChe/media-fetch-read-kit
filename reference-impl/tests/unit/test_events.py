"""Tests for `mfp.server.events` (PSM Batch 2 GUI §4.4, §13)."""

from __future__ import annotations

import asyncio
import json

from mfp.server.events import (
    COALESCE_INTERVAL_S,
    MAX_QUEUED_EVENTS,
    EventBroadcaster,
    format_sse,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_format_sse_frame_shape() -> None:
    frame = format_sse("task", {"id": "t1"})
    assert frame == 'event: task\ndata: {"id":"t1"}\n\n'


def test_format_sse_keeps_cjk_readable() -> None:
    frame = format_sse("notice", {"message": "已完成"})
    assert "已完成" in frame
    assert json.loads(frame.split("data: ", 1)[1]) == {"message": "已完成"}


def test_format_sse_escapes_newlines_inside_data() -> None:
    # A raw newline in the data field would terminate the SSE frame early and
    # corrupt the stream. json.dumps must escape it, leaving exactly two
    # lines: the event line and one data line.
    frame = format_sse("notice", {"message": "line1\nline2"})
    assert frame.strip().splitlines() == [
        "event: notice",
        'data: {"message":"line1\\nline2"}',
    ]
    payload = json.loads(frame.strip().splitlines()[1].removeprefix("data: "))
    assert payload["message"] == "line1\nline2"


def test_subscribe_and_unsubscribe_track_count() -> None:
    b = EventBroadcaster()
    assert b.subscriber_count == 0
    q = b.subscribe()
    assert b.subscriber_count == 1
    b.unsubscribe(q)
    assert b.subscriber_count == 0


def test_unsubscribing_twice_is_harmless() -> None:
    b = EventBroadcaster()
    q = b.subscribe()
    b.unsubscribe(q)
    b.unsubscribe(q)
    assert b.subscriber_count == 0


def test_publish_reaches_every_subscriber() -> None:
    b = EventBroadcaster()
    a, c = b.subscribe(), b.subscribe()
    assert b.publish("notice", {"n": 1}) is True
    assert a.get_nowait() == ("notice", {"n": 1})
    assert c.get_nowait() == ("notice", {"n": 1})


def test_publish_with_no_subscribers_is_not_an_error() -> None:
    assert EventBroadcaster().publish("notice", {"n": 1}) is True


def test_task_events_coalesce_within_the_interval() -> None:
    clock = FakeClock()
    b = EventBroadcaster(clock=clock)
    q = b.subscribe()

    assert b.publish("task", {"v": 1}, coalesce_key="t1") is True
    clock.advance(COALESCE_INTERVAL_S / 2)
    assert b.publish("task", {"v": 2}, coalesce_key="t1") is False
    assert q.qsize() == 1


def test_task_events_resume_after_the_interval() -> None:
    clock = FakeClock()
    b = EventBroadcaster(clock=clock)
    q = b.subscribe()

    b.publish("task", {"v": 1}, coalesce_key="t1")
    clock.advance(COALESCE_INTERVAL_S * 2)
    assert b.publish("task", {"v": 2}, coalesce_key="t1") is True
    assert q.qsize() == 2


def test_coalescing_is_per_task_not_global() -> None:
    clock = FakeClock()
    b = EventBroadcaster(clock=clock)
    q = b.subscribe()

    assert b.publish("task", {"v": 1}, coalesce_key="t1") is True
    assert b.publish("task", {"v": 1}, coalesce_key="t2") is True
    assert q.qsize() == 2


def test_events_without_a_key_are_never_coalesced() -> None:
    # State changes, completions and errors must not be dropped: the
    # safeguard is that meaning-carrying events simply omit the key.
    clock = FakeClock()
    b = EventBroadcaster(clock=clock)
    q = b.subscribe()
    for _ in range(10):
        assert b.publish("notice", {"n": 1}) is True
    assert q.qsize() == 10


def test_forget_resets_a_tasks_rate_limit() -> None:
    clock = FakeClock()
    b = EventBroadcaster(clock=clock)
    b.subscribe()
    b.publish("task", {"v": 1}, coalesce_key="t1")
    b.forget("t1")
    assert b.publish("task", {"v": 2}, coalesce_key="t1") is True


def test_forget_on_an_unknown_key_is_harmless() -> None:
    EventBroadcaster().forget("never-seen")


def test_a_full_subscriber_queue_drops_the_oldest_event() -> None:
    b = EventBroadcaster()
    q = b.subscribe()
    for i in range(MAX_QUEUED_EVENTS + 5):
        b.publish("notice", {"n": i})

    assert q.qsize() == MAX_QUEUED_EVENTS
    # The newest values survived; the oldest were discarded.
    first = q.get_nowait()
    assert first == ("notice", {"n": 5})


# The async cases below run through `asyncio.run()` rather than
# pytest-asyncio: three tests do not justify another dev dependency, and the
# behaviour under test is the broadcaster's, not the plugin's.


def test_stream_yields_a_priming_comment_then_events() -> None:
    async def scenario() -> None:
        b = EventBroadcaster()
        q = b.subscribe()
        b.publish("notice", {"n": 1})

        agen = b.stream(q)
        assert await agen.__anext__() == ": connected\n\n"
        assert await agen.__anext__() == format_sse("notice", {"n": 1})
        await agen.aclose()

    asyncio.run(scenario())


def test_stream_unsubscribes_when_the_client_goes_away() -> None:
    async def scenario() -> None:
        b = EventBroadcaster()
        q = b.subscribe()
        agen = b.stream(q)
        await agen.__anext__()
        assert b.subscriber_count == 1

        await agen.aclose()
        assert b.subscriber_count == 0

    asyncio.run(scenario())


def test_stream_waits_rather_than_busy_looping() -> None:
    async def scenario() -> None:
        b = EventBroadcaster()
        q = b.subscribe()
        agen = b.stream(q)
        await agen.__anext__()

        pending = asyncio.ensure_future(agen.__anext__())
        await asyncio.sleep(0)
        assert not pending.done()

        b.publish("notice", {"n": 7})
        assert await pending == format_sse("notice", {"n": 7})
        await agen.aclose()

    asyncio.run(scenario())


# --- heartbeat (R5-8) --------------------------------------------------------


def test_an_idle_stream_emits_a_ping_rather_than_nothing() -> None:
    """The client cannot time out on silence it cannot observe.

    Measured 2026-08-16: with the API killed, the dev proxy logged
    ECONNRESET while the page's stream indicator stayed green past 30s.
    Liveness has to be something the client can measure, not something it
    is told about by a socket event that may never arrive.
    """

    async def scenario() -> None:
        b = EventBroadcaster()
        q = b.subscribe()
        agen = b.stream(q, heartbeat_s=0.01)
        assert await agen.__anext__() == ": connected\n\n"

        frame = await asyncio.wait_for(agen.__anext__(), timeout=2)
        assert frame.startswith("event: ping\n")
        payload = json.loads(frame.split("data: ", 1)[1].strip())
        assert isinstance(payload["t"], (int, float))
        await agen.aclose()

    asyncio.run(scenario())


def test_a_real_event_still_wins_over_the_heartbeat() -> None:
    async def scenario() -> None:
        b = EventBroadcaster()
        q = b.subscribe()
        agen = b.stream(q, heartbeat_s=30)
        await agen.__anext__()

        b.publish("notice", {"n": 1})
        assert await agen.__anext__() == format_sse("notice", {"n": 1})
        await agen.aclose()

    asyncio.run(scenario())


def test_heartbeat_does_not_end_the_stream() -> None:
    """A ping must not be mistaken for a terminal frame: the stream has to
    keep delivering real events after any number of idle periods."""

    async def scenario() -> None:
        b = EventBroadcaster()
        q = b.subscribe()
        agen = b.stream(q, heartbeat_s=0.01)
        await agen.__anext__()

        for _ in range(3):
            assert (await asyncio.wait_for(agen.__anext__(), timeout=2)).startswith(
                "event: ping"
            )

        b.publish("notice", {"n": 2})
        frames = []
        for _ in range(6):
            frame = await asyncio.wait_for(agen.__anext__(), timeout=2)
            frames.append(frame)
            if frame == format_sse("notice", {"n": 2}):
                break
        assert format_sse("notice", {"n": 2}) in frames
        assert b.subscriber_count == 1
        await agen.aclose()

    asyncio.run(scenario())
