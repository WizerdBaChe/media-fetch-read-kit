"""Table-driven tests for `mfp.budget.FetchBudgetGovernor` (PSM Batch 1
core §7, §11): sliding-window rollover, the 80% warning, cooldown, and
state persistence across process restarts.

The clock, sleep, and jitter RNG are all injected fakes -- no test in this
file performs a real `time.sleep`.
"""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path

import pytest

from mfp.budget import FetchBudgetGovernor, shared_governor
from mfp.config import AppConfig, BudgetConfig, BudgetPlatformConfig
from mfp.errors import BudgetExhausted


class FakeClock:
    """Injectable clock: starts at a fixed epoch, advances only when told
    to (directly, or via FakeSleep recording a sleep duration)."""

    def __init__(self, start: float = 1_700_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeSleep:
    """Injectable sleep: records requested durations and advances the
    paired FakeClock instead of actually sleeping."""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)
        self.clock.advance(seconds)


def _zero_jitter(_lo: float, _hi: float) -> float:
    return 0.0


def _max_jitter(_lo: float, hi: float) -> float:
    return hi


def _make_governor(
    tmp_path,
    *,
    max_per_hour: int = 5,
    max_per_run: int = 100,
    min_interval_ms: int = 1000,
    jitter_ms: int = 0,
    cooldown_ms: int = 60_000,
    clock: FakeClock | None = None,
    sleep=None,
    rand=_zero_jitter,
    emit_event=None,
):
    clock = clock or FakeClock()
    sleep = sleep or FakeSleep(clock)
    platform_cfg = BudgetPlatformConfig(
        max_requests_per_hour=max_per_hour,
        max_requests_per_run=max_per_run,
        min_interval_ms=min_interval_ms,
        jitter_ms=jitter_ms,
        cooldown_on_block_ms=cooldown_ms,
    )
    # Configure both buckets identically so tests may use either
    # "instagram" (routed to its own bucket by BudgetConfig.for_platform)
    # or any other platform name (routed to "default") interchangeably.
    config = AppConfig(budget=BudgetConfig(instagram=platform_cfg, default=platform_cfg))
    gov = FetchBudgetGovernor(
        config,
        state_path=tmp_path / "budget-state.json",
        clock=clock,
        sleep=sleep,
        rand=rand,
        emit_event=emit_event,
    )
    return gov, clock, sleep


# --- basic acquire / per-run / per-hour caps --------------------------------


def test_acquire_first_request_never_sleeps(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path)
    gov.acquire("ytdlp")
    assert sleep.calls == []


def test_acquire_respects_min_interval_between_requests(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, min_interval_ms=2000, jitter_ms=0)
    gov.acquire("ytdlp")
    gov.acquire("ytdlp")
    assert sleep.calls == [2.0]


def test_acquire_no_sleep_when_natural_gap_already_exceeds_min_interval(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, min_interval_ms=1000, jitter_ms=0)
    gov.acquire("ytdlp")
    clock.advance(5.0)
    gov.acquire("ytdlp")
    assert sleep.calls == []


def test_acquire_applies_jitter_on_top_of_min_interval(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, min_interval_ms=1000, jitter_ms=500, rand=_max_jitter)
    gov.acquire("ytdlp")
    gov.acquire("ytdlp")
    # max jitter (500ms) is added on top of the 1000ms floor.
    assert sleep.calls == [1.5]


def test_acquire_raises_budget_exhausted_at_per_run_cap(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, max_per_run=2, max_per_hour=1000, min_interval_ms=0)
    gov.acquire("ytdlp")
    gov.acquire("ytdlp")
    with pytest.raises(BudgetExhausted) as exc_info:
        gov.acquire("ytdlp")
    assert exc_info.value.error_code == "budget_exhausted"
    assert exc_info.value.exit_code == 7


def test_acquire_raises_budget_exhausted_at_hourly_cap(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, max_per_hour=2, max_per_run=1000, min_interval_ms=0)
    gov.acquire("ytdlp")
    gov.acquire("ytdlp")
    with pytest.raises(BudgetExhausted):
        gov.acquire("ytdlp")


def test_per_run_cap_is_independent_per_platform(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, max_per_run=1, max_per_hour=1000, min_interval_ms=0)
    gov.acquire("ytdlp")
    gov.acquire("gallerydl")  # different platform, own counter
    with pytest.raises(BudgetExhausted):
        gov.acquire("ytdlp")


# --- sliding window rollover -------------------------------------------------


def test_window_rollover_frees_up_capacity_after_one_hour(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, max_per_hour=2, max_per_run=1000, min_interval_ms=0)
    gov.acquire("ytdlp")
    gov.acquire("ytdlp")
    with pytest.raises(BudgetExhausted):
        gov.acquire("ytdlp")

    clock.advance(3601.0)  # just past the 1-hour sliding window
    gov.acquire("ytdlp")  # should succeed: old timestamps aged out

    snap = gov.snapshot("ytdlp")
    assert snap.requests_used_hour == 1


def test_snapshot_reflects_partial_window_rollover(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, max_per_hour=10, max_per_run=1000, min_interval_ms=0)
    gov.acquire("ytdlp")
    clock.advance(1800.0)  # 30 min later
    gov.acquire("ytdlp")
    clock.advance(1801.0)  # first request now just past 1h old, second is not
    snap = gov.snapshot("ytdlp")
    assert snap.requests_used_hour == 1


# --- 80% warning --------------------------------------------------------------


def test_warning_event_emitted_once_when_crossing_80_percent(tmp_path) -> None:
    events: list[dict] = []
    gov, clock, sleep = _make_governor(
        tmp_path, max_per_hour=10, max_per_run=1000, min_interval_ms=0, emit_event=events.append
    )
    # 8 requests fill the window to exactly 80% (8/10); the 9th call is the
    # first one that *observes* occupancy >= 80% on entry (occupancy is
    # evaluated from the window's state at call-start, before this call's
    # own request is counted) and is where the warning fires.
    for _ in range(9):
        gov.acquire("ytdlp")
    warning_events = [e for e in events if e["event"] == "budget_warning"]
    assert len(warning_events) == 1
    assert warning_events[0]["platform"] == "ytdlp"

    gov.acquire("ytdlp")  # still over 80%, must not re-emit
    warning_events = [e for e in events if e["event"] == "budget_warning"]
    assert len(warning_events) == 1


def test_min_interval_doubles_once_over_80_percent_warning_threshold(tmp_path) -> None:
    gov, clock, sleep = _make_governor(
        tmp_path, max_per_hour=10, max_per_run=1000, min_interval_ms=1000, jitter_ms=0
    )
    for _ in range(8):  # reach 80% occupancy (8/10)
        gov.acquire("ytdlp")
    sleep.calls.clear()
    gov.acquire("ytdlp")  # 9th request: now over warning threshold on entry
    assert sleep.calls == [2.0]  # doubled from 1000ms to 2000ms


def test_warning_clears_once_occupancy_drops_back_under_80_percent(tmp_path) -> None:
    events: list[dict] = []
    gov, clock, sleep = _make_governor(
        tmp_path, max_per_hour=10, max_per_run=1000, min_interval_ms=0, emit_event=events.append
    )
    for _ in range(9):
        gov.acquire("ytdlp")
    assert any(e["event"] == "budget_warning" for e in events)

    clock.advance(3601.0)  # window fully rolls over
    events.clear()
    gov.acquire("ytdlp")
    assert not any(e["event"] == "budget_warning" for e in events)


# --- cooldown / report_block --------------------------------------------------


def test_report_block_enters_cooldown_and_emits_event(tmp_path) -> None:
    events: list[dict] = []
    gov, clock, sleep = _make_governor(tmp_path, cooldown_ms=60_000, emit_event=events.append)
    gov.report_block("instagram")
    blocked_events = [e for e in events if e["event"] == "budget_blocked"]
    assert len(blocked_events) == 1
    assert blocked_events[0]["platform"] == "instagram"


def test_acquire_raises_budget_exhausted_while_in_cooldown(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, cooldown_ms=60_000)
    gov.report_block("instagram")
    with pytest.raises(BudgetExhausted):
        gov.acquire("instagram")


def test_acquire_succeeds_again_after_cooldown_expires(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, cooldown_ms=60_000, min_interval_ms=0)
    gov.report_block("instagram")
    clock.advance(60.0)  # exactly at the boundary
    gov.acquire("instagram")  # must not raise


def test_report_block_does_not_raise_itself(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path)
    gov.report_block("instagram")  # must not raise -- caller decides to abort


def test_cooldown_does_not_affect_other_platforms(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path)
    gov.report_block("instagram")
    gov.acquire("ytdlp")  # unaffected


# --- persistence across process restarts -------------------------------------


def test_state_persists_across_governor_instantiation(tmp_path) -> None:
    state_path = tmp_path / "budget-state.json"
    config = AppConfig(
        budget=BudgetConfig(
            default=BudgetPlatformConfig(
                max_requests_per_hour=10,
                max_requests_per_run=2,
                min_interval_ms=0,
                jitter_ms=0,
                cooldown_on_block_ms=60_000,
            )
        )
    )
    clock = FakeClock()
    sleep = FakeSleep(clock)

    gov1 = FetchBudgetGovernor(config, state_path=state_path, clock=clock, sleep=sleep, rand=_zero_jitter)
    gov1.acquire("ytdlp")
    gov1.acquire("ytdlp")
    with pytest.raises(BudgetExhausted):
        gov1.acquire("ytdlp")  # per-run cap (2) hit

    # New process: per-run counter resets, but the hourly window persists.
    gov2 = FetchBudgetGovernor(config, state_path=state_path, clock=clock, sleep=sleep, rand=_zero_jitter)
    snap = gov2.snapshot("ytdlp")
    assert snap.requests_used_hour == 2
    assert snap.requests_used_run == 0
    gov2.acquire("ytdlp")  # 1st of this run: per-run cap (2) allows it
    gov2.acquire("ytdlp")  # 2nd of this run: still within the per-run cap
    with pytest.raises(BudgetExhausted):
        gov2.acquire("ytdlp")  # 3rd of this run: per-run cap (2) exceeded


def test_cooldown_persists_across_governor_instantiation(tmp_path) -> None:
    state_path = tmp_path / "budget-state.json"
    config = AppConfig(
        budget=BudgetConfig(
            default=BudgetPlatformConfig(
                max_requests_per_hour=10,
                max_requests_per_run=10,
                min_interval_ms=0,
                jitter_ms=0,
                cooldown_on_block_ms=60_000,
            )
        )
    )
    clock = FakeClock()
    sleep = FakeSleep(clock)

    gov1 = FetchBudgetGovernor(config, state_path=state_path, clock=clock, sleep=sleep, rand=_zero_jitter)
    gov1.report_block("instagram")

    gov2 = FetchBudgetGovernor(config, state_path=state_path, clock=clock, sleep=sleep, rand=_zero_jitter)
    with pytest.raises(BudgetExhausted):
        gov2.acquire("instagram")


def test_corrupt_state_file_rebuilds_as_empty_window_not_unlimited(tmp_path) -> None:
    state_path = tmp_path / "budget-state.json"
    state_path.write_text("{ this is not valid json", encoding="utf-8")
    config = AppConfig(
        budget=BudgetConfig(
            default=BudgetPlatformConfig(
                max_requests_per_hour=10,
                max_requests_per_run=10,
                min_interval_ms=0,
                jitter_ms=0,
                cooldown_on_block_ms=60_000,
            )
        )
    )
    clock = FakeClock()
    sleep = FakeSleep(clock)
    gov = FetchBudgetGovernor(config, state_path=state_path, clock=clock, sleep=sleep, rand=_zero_jitter)

    snap = gov.snapshot("ytdlp")
    assert snap.requests_used_hour == 0  # rebuilt empty, not carrying stale/garbage state

    gov.acquire("ytdlp")  # governor remains usable after a corrupt file
    # And it must have overwritten the corrupt file with valid JSON.
    json.loads(state_path.read_text(encoding="utf-8"))


def test_missing_state_file_starts_with_empty_window(tmp_path) -> None:
    state_path = tmp_path / "does-not-exist" / "budget-state.json"
    gov, clock, sleep = _make_governor(tmp_path)
    gov = FetchBudgetGovernor(
        AppConfig(), state_path=state_path, clock=clock, sleep=sleep, rand=_zero_jitter
    )
    snap = gov.snapshot("ytdlp")
    assert snap.requests_used_hour == 0


# --- snapshot() shape ---------------------------------------------------------


def test_snapshot_before_any_acquire_has_no_next_allowed_at(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path)
    snap = gov.snapshot("ytdlp")
    assert snap.next_allowed_at is None
    assert snap.requests_used_hour == 0
    assert snap.requests_used_run == 0
    assert snap.warning_active is False
    assert snap.cooldown_until is None


def test_snapshot_cooldown_until_is_none_after_cooldown_expires(tmp_path) -> None:
    gov, clock, sleep = _make_governor(tmp_path, cooldown_ms=1000)
    gov.report_block("instagram")
    clock.advance(1.001)
    snap = gov.snapshot("instagram")
    assert snap.cooldown_until is None


# --- one instance per process (P-85) ------------------------------------------


def _bare_worker(config, *, governor=None):
    """A `TaskWorker` built for its `_governor` and nothing else.

    Neither lane is started and the queue is never written, so the queue
    file may be a path that does not exist -- what this needs from the class
    is only which governor its constructor settled on.
    """
    from mfp.queue import TaskQueue
    from mfp.server.worker import TaskWorker

    class _NoBroadcast:
        def publish(self, *_args, **_kwargs) -> None:
            return None

    tmp = Path(tempfile.mkdtemp())
    return TaskWorker(
        queue=TaskQueue(tmp / "queue.json"),
        config=config,
        broadcaster=_NoBroadcast(),
        state_dir=tmp,
        governor=governor,
    )


class TestOneGovernorPerProcess:
    """The class has said 「One instance per process」 since it was written,
    and for a year nothing checked it -- so on 2026-09-09 a caption repair
    added a second one to the server process and no test noticed.

    Two live governors do not share an hour. Each reads the state file at
    construction and writes it back WHOLE from its own view, so the last
    writer erases the other's requests: a pacing guard that under-counts,
    which is the single failure mode D-33 says it exists to prevent.
    """

    def test_the_default_construction_of_every_caller_is_one_object(self) -> None:
        """The three modules that build a governor when none is injected --
        the queue worker, the fetch pipeline, and the caption reader.

        Asserted by identity rather than by counting constructions: what
        matters is that a slot taken on one path is VISIBLE on the others,
        and only the same object gives that.
        """
        from mfp import captions, pipeline
        from mfp.config import AppConfig

        config = AppConfig()
        worker_governor = _bare_worker(config)._governor
        pipeline_governor = pipeline.build_context(config).budget
        caption_governor = captions._default_governor()

        assert worker_governor is pipeline_governor
        assert worker_governor is caption_governor

    def test_an_injected_governor_is_still_that_caller_s_own(self, tmp_path) -> None:
        """The shared instance is a DEFAULT, not a constructor guard: every
        test in this file, and the whole injected-clock design, depends on
        being able to hand a governor in and have it stay separate."""
        from mfp.config import AppConfig

        mine, _clock, _sleep = _make_governor(tmp_path)
        worker = _bare_worker(AppConfig(), governor=mine)

        assert worker._governor is mine
        assert worker._governor is not shared_governor(AppConfig())

    def test_the_pacing_gap_holds_across_threads(self, tmp_path) -> None:
        """The reason the lock is held ACROSS the sleep.

        One governor now serves more than one thread -- the worker's probe
        lane and the transcript route are in the same process -- and the gap
        is computed from `last_request_at`. Two callers that read it before
        either writes both wait the same interval from the same instant and
        then fire together, which is one gap of pacing for two requests.

        Real clock and real sleeps, deliberately: a fake clock advanced by a
        fake sleep cannot express two threads waiting at once, and a test
        that cannot express the defect cannot rule on it. 120 ms, so the
        whole case costs about a quarter of a second.
        """
        import threading

        gov, _clock, _sleep = _make_governor(
            tmp_path, min_interval_ms=120, clock=time.time, sleep=time.sleep
        )
        gov.acquire("youtube")  # so the two below have a gap to respect

        start = threading.Barrier(2)

        def take() -> None:
            start.wait(timeout=5)
            gov.acquire("youtube")

        threads = [threading.Thread(target=take) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
            assert not thread.is_alive()

        stamps = sorted(gov._platforms["youtube"].request_timestamps)
        assert len(stamps) == 3
        assert stamps[2] - stamps[1] >= 0.108  # 120 ms, less a 10% tolerance
