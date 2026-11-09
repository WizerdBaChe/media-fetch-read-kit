"""Tests for the queue's transfer worker (M8).

No thread is started in most of these: `dispatch` defaults to running
inline, which is the whole reason the worker posts its mutations through a
seam instead of touching the queue directly. The two tests that DO start a
thread are the ones where threading is the behaviour under test.

The cases worth having are the ones where the worker and the user disagree:
the user pauses while bytes are moving, removes the row mid-transfer, or the
adapter raises something nobody predicted. In each, the wrong outcome is
silent -- a row that reports COMPLETED after being cancelled, a `.part` file
nobody owns, a worker thread that died and left every button inert.
"""

from __future__ import annotations

import threading
import time

import pytest

from mfp.config import AppConfig
from mfp.download import ProgressEvent
from mfp.errors import LoginWallError, UpstreamStructureChange
from mfp.inputs import ParsedItem
from mfp.models import (
    ExcludedFormats,
    FetchResult,
    FetchResultBudget,
    FetchResultItem,
    Manifest,
    ManifestSource,
    MediaItem,
    Variant,
)
from mfp.queue import TaskQueue
from mfp.server.events import EventBroadcaster
from mfp.server.worker import Job, TaskWorker
from tests.unit.test_pipeline import FakeBudget

IG_URL = "https://www.instagram.com/p/ABC123/"


class RecordingBroadcaster(EventBroadcaster):
    def __init__(self) -> None:
        super().__init__()
        self.events: list[tuple[str, dict]] = []

    def publish(self, event: str, payload: dict) -> None:  # type: ignore[override]
        self.events.append((event, payload))
        super().publish(event, payload)

    def states(self) -> list[str]:
        return [p["state"] for name, p in self.events if name == "task"]


def make_manifest(items: int = 1, *, expires: str | None = None) -> Manifest:
    return Manifest(
        source=ManifestSource(
            platform="instagram",
            url=IG_URL,
            id="ABC123",
            author="someone",
            caption="a caption",
        ),
        items=[
            MediaItem(
                index=i,
                kind="image",
                variants=[
                    Variant(
                        url=f"https://cdn/{i}.jpg", ext="jpg", width=1080, expires_at=expires
                    )
                ],
            )
            for i in range(items)
        ],
    )


class ScriptedAdapter:
    name = "scripted"

    def __init__(
        self,
        *,
        manifest: Manifest | None = None,
        probe_error: Exception | None = None,
        fetch_error: Exception | None = None,
        result: FetchResult | None = None,
        on_fetch=None,
    ) -> None:
        self.manifest = manifest or make_manifest()
        self.probe_error = probe_error
        self.fetch_error = fetch_error
        self.result = result
        self.on_fetch = on_fetch
        self.probes = 0
        self.fetches = 0

    def matches(self, url: str) -> bool:
        return True

    def probe(self, url: str, ctx):
        self.probes += 1
        if self.probe_error:
            raise self.probe_error
        return self.manifest.model_copy(deep=True)

    def fetch(self, manifest, policy, ctx):
        self.fetches += 1
        if self.on_fetch is not None:
            self.on_fetch(ctx)
        if self.fetch_error:
            raise self.fetch_error
        if self.result is not None:
            return self.result
        return FetchResult(
            ok=True,
            output_root=ctx.output_root,
            items=[
                FetchResultItem(
                    index=item.index,
                    status="ok",
                    path=f"{ctx.output_root}/instagram/someone/ABC123/{item.index}.jpg",
                    bytes=2048,
                )
                for item in manifest.items
            ],
            budget=FetchResultBudget(
                platform="instagram", requests_used=1, requests_remaining=119
            ),
        )


@pytest.fixture
def wired(tmp_path):
    """A queue holding one PARSED task, plus a worker over a fake adapter."""
    queue = TaskQueue(tmp_path / "queue.json")
    task = queue.add(
        ParsedItem(
            platform="instagram",
            post_id="ABC123",
            canonical_url=IG_URL,
            source_url=IG_URL,
        )
    )
    broadcaster = RecordingBroadcaster()
    adapter = ScriptedAdapter()

    def build(**overrides) -> TaskWorker:
        return TaskWorker(
            queue=queue,
            config=AppConfig(
                output_root=overrides.get("output_root", str(tmp_path / "out"))
            ),
            broadcaster=broadcaster,
            state_dir=tmp_path,
            governor=FakeBudget(),  # type: ignore[arg-type]
            adapter_for=lambda platform: overrides.get("adapter", adapter),
        )

    return {
        "queue": queue,
        "task": task,
        "broadcaster": broadcaster,
        "adapter": adapter,
        "build": build,
    }


# --- the happy path ----------------------------------------------------------


def test_start_probes_and_then_transfers(wired) -> None:
    """"Make this go" is one click, not two: §4.1's `start` takes one legal
    step at a time, and the worker keeps taking them."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    assert worker.drain() == 1

    assert queue.get(task.id).state == "COMPLETED"
    assert wired["adapter"].probes == 1 and wired["adapter"].fetches == 1
    assert wired["broadcaster"].states() == ["READY", "DOWNLOADING", "COMPLETED"]


def test_probe_stops_at_ready(wired) -> None:
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")

    worker.submit(task, "probe")
    worker.drain()

    assert queue.get(task.id).state == "READY"
    assert wired["adapter"].fetches == 0


def test_a_probed_task_carries_what_the_gui_needs_to_show(wired) -> None:
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](
        adapter=ScriptedAdapter(manifest=make_manifest(items=3, expires="2030-01-01T00:00:00+00:00"))
    )
    queue.transition(task.id, "PROBING")

    worker.submit(task, "probe")
    worker.drain()

    probed = queue.get(task.id)
    assert probed.author == "someone"
    assert probed.title == "a caption"
    assert len(probed.variants) == 3
    assert probed.chosen is not None
    assert probed.expires_at == "2030-01-01T00:00:00+00:00"
    assert probed.progress.items_total == 3


def test_an_unconfirmed_captions_manifest_reaches_the_task(wired) -> None:
    """Q2: the flag is copied from the manifest that answered the probe,
    never invented at the queue layer -- the producer half of the GUI's
    notice (D-155). The wire alias is checked too: the GUI has no Manifest
    type and reads this straight off `Task`."""
    queue, task = wired["queue"], wired["task"]
    manifest = make_manifest().model_copy(update={"captions_unconfirmed": True})
    worker = wired["build"](adapter=ScriptedAdapter(manifest=manifest))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "probe")
    worker.drain()

    probed = queue.get(task.id)
    assert probed.captions_unconfirmed is True
    assert probed.model_dump(by_alias=True)["captionsUnconfirmed"] is True


def test_a_confirmed_manifest_never_sets_the_flag(wired) -> None:
    """Negative control: the ordinary manifest `make_manifest` returns is
    confirmed (`captions_unconfirmed=False`), and the task must say so."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")

    worker.submit(task, "probe")
    worker.drain()

    assert queue.get(task.id).captions_unconfirmed is False


def test_the_earliest_expiry_wins(wired) -> None:
    """A post stops being fetchable in one piece as soon as the FIRST link
    dies, so recording the latest would make EXPIRED fire too late."""
    manifest = make_manifest(items=2)
    manifest.items[0].variants[0].expires_at = "2030-06-01T00:00:00+00:00"
    manifest.items[1].variants[0].expires_at = "2030-01-01T00:00:00+00:00"

    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](adapter=ScriptedAdapter(manifest=manifest))
    queue.transition(task.id, "PROBING")
    worker.submit(task, "probe")
    worker.drain()

    assert queue.get(task.id).expires_at == "2030-01-01T00:00:00+00:00"


def test_the_part_file_is_recorded_before_bytes_move(wired) -> None:
    """INV-6 deletes `.part` on removal, and can only delete a path it was
    told about. Recording it after the transfer would be too late for
    exactly the case it exists for."""
    seen: list[str | None] = []
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](
        adapter=ScriptedAdapter(on_fetch=lambda ctx: seen.append(queue.get(task.id).part_path))
    )
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert seen and seen[0] is not None and seen[0].endswith(".part")
    assert queue.get(task.id).part_path is None, "and cleared once the file exists"
    assert queue.get(task.id).output_dir is not None


def test_a_resumed_task_probes_again_rather_than_reusing_a_dead_signature(wired) -> None:
    """A PAUSED row enters as DOWNLOADING, so there is no PROBING step to
    take -- but there is still nothing to transfer from until the post is
    re-read. `download.py` keys resume on the URL path so the `.part`
    survives the new signature."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")
    queue.transition(task.id, "READY")
    queue.transition(task.id, "DOWNLOADING")

    worker.submit(task, "start")
    worker.drain()

    assert wired["adapter"].probes == 1
    assert queue.get(task.id).state == "COMPLETED"


# --- when the user and the worker disagree -----------------------------------


def test_pausing_mid_transfer_leaves_the_row_paused(wired) -> None:
    """The user's choice outranks the worker's. Reporting COMPLETED over a
    pause is the silent overwrite this check exists to prevent."""
    queue, task = wired["queue"], wired["task"]
    cancelled = FetchResult(
        ok=False,
        output_root="out",
        items=[FetchResultItem(index=0, status="skipped")],
        budget=FetchResultBudget(platform="instagram", requests_used=1, requests_remaining=119),
        stop_reason="user_cancelled",
    )
    worker = wired["build"](adapter=ScriptedAdapter(result=cancelled))
    queue.transition(task.id, "PROBING")

    def pause(ctx) -> None:
        queue.transition(task.id, "PAUSED")
        worker.request_stop(task.id)

    worker._adapter_for = lambda platform: ScriptedAdapter(result=cancelled, on_fetch=pause)
    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).state == "PAUSED"


def test_cancelling_between_probe_and_transfer_moves_no_bytes(wired) -> None:
    queue, task = wired["queue"], wired["task"]
    adapter = ScriptedAdapter()
    worker = wired["build"](adapter=adapter)
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.request_stop(task.id)
    worker.drain()

    assert adapter.probes == 1
    assert adapter.fetches == 0, "the cancel was seen before the transfer began"


def test_a_removed_task_is_not_resurrected(wired) -> None:
    """The row is gone; writing its state back would recreate a record the
    user deleted."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")
    worker.submit(task, "start")
    queue.remove([task.id])

    worker.drain()

    assert queue.list() == []


def test_submitting_again_clears_a_previous_stop(wired) -> None:
    """Retry after a cancel must actually run, not inherit the cancel."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    worker.request_stop(task.id)

    queue.transition(task.id, "PROBING")
    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).state == "COMPLETED"


# --- failure ----------------------------------------------------------------


def test_a_probe_failure_fails_the_row_and_says_why(wired) -> None:
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](
        adapter=ScriptedAdapter(probe_error=UpstreamStructureChange("payload moved"))
    )
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    failed = queue.get(task.id)
    assert failed.state == "FAILED"
    assert failed.error_code == "upstream_structure_change"
    notices = [p for name, p in wired["broadcaster"].events if name == "notice"]
    assert notices and notices[-1]["code"] == "upstream_structure_change"
    assert notices[-1]["taskId"] == task.id


# --- M10: what the source offered that never became a quality option --------


def test_excluded_formats_are_announced_when_the_probe_lands(wired) -> None:
    """Ruled by the user: filter the defective rows out of the queue, but
    TELL them. A quiet filter is the same shape as the bug it replaces --
    a candidate list that differs from what the source said it had."""
    queue, task = wired["queue"], wired["task"]
    manifest = make_manifest()
    manifest.excluded = [
        ExcludedFormats(reason="storyboard", count=4),
        ExcludedFormats(reason="audio_only", count=6),
    ]
    worker = wired["build"](adapter=ScriptedAdapter(manifest=manifest))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    notices = [p for name, p in wired["broadcaster"].events if name == "notice"]
    announced = [n for n in notices if n["code"] == "formats_excluded"]
    assert len(announced) == 1
    assert announced[0]["level"] == "info", "a receipt, not a fault (D-61)"
    assert announced[0]["excluded"] == {"storyboard": 4, "audio_only": 6}
    assert announced[0]["taskId"] == task.id
    assert announced[0]["detail"] is None, "the server writes no prose (D-60)"


def test_a_clean_probe_announces_nothing(wired) -> None:
    """The other half of the calibration. Without this, a notice that always
    fires would pass the test above and look like it was working."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](adapter=ScriptedAdapter(manifest=make_manifest()))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    notices = [p for name, p in wired["broadcaster"].events if name == "notice"]
    assert [n for n in notices if n["code"] == "formats_excluded"] == []


def test_the_container_pairing_is_not_reported_as_an_exclusion(wired) -> None:
    """`container_mismatch` counts the duplicate renditions of the family
    that was not chosen -- the same resolutions, in a container the muxer
    cannot pair with the audio. Reporting them would make a routine pairing
    decision read as lost quality."""
    queue, task = wired["queue"], wired["task"]
    manifest = make_manifest()
    manifest.excluded = [ExcludedFormats(reason="container_mismatch", count=8)]
    worker = wired["build"](adapter=ScriptedAdapter(manifest=manifest))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    notices = [p for name, p in wired["broadcaster"].events if name == "notice"]
    assert [n for n in notices if n["code"] == "formats_excluded"] == []


def test_a_transfer_failure_carries_the_items_error_code(wired) -> None:
    queue, task = wired["queue"], wired["task"]
    partial = FetchResult(
        ok=False,
        output_root="out",
        items=[
            FetchResultItem(
                index=0,
                status="failed",
                error_code="link_expired",
                error_detail="signature dead",
            )
        ],
        budget=FetchResultBudget(platform="instagram", requests_used=1, requests_remaining=119),
    )
    worker = wired["build"](adapter=ScriptedAdapter(result=partial))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).error_code == "link_expired"


def test_a_blocked_fetch_fails_the_row(wired) -> None:
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](adapter=ScriptedAdapter(fetch_error=LoginWallError("wall")))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).state == "FAILED"
    assert queue.get(task.id).error_code == "login_wall"


def test_an_unexpected_exception_fails_the_task_not_the_worker(wired) -> None:
    """A worker that dies leaves a queue whose buttons silently stop
    working -- worse than a crash, because nothing says so."""

    class Exploding(ScriptedAdapter):
        def probe(self, url, ctx):
            raise ZeroDivisionError("something nobody predicted")

    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](adapter=Exploding())
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()  # must not raise

    assert queue.get(task.id).state == "FAILED"
    assert queue.get(task.id).error_code == "unknown_error"
    assert "ZeroDivisionError" in str(wired["broadcaster"].events[-1])


def test_an_unrecognised_url_fails_before_any_adapter(wired, tmp_path) -> None:
    queue = wired["queue"]
    task = queue.add(
        ParsedItem(
            platform="instagram",
            post_id="PROFILE",
            canonical_url="https://www.instagram.com/someuser/",
            source_url="https://www.instagram.com/someuser/",
        )
    )
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).error_code == "unsupported_url"
    assert wired["adapter"].probes == 0


def test_an_unparseable_row_policy_falls_back_to_the_default(wired) -> None:
    """A per-row override the user typed must not be able to fail the
    transfer: the global default is a defined answer."""
    queue, task = wired["queue"], wired["task"]
    queue.set_policy(task.id, "max-height:banana")
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).state == "COMPLETED"


# --- progress ---------------------------------------------------------------


def test_progress_is_broadcast_but_not_persisted(wired) -> None:
    """`queue.json` written once a second per task buys nothing: INV-4
    demotes a live task to PAUSED on load, so a persisted byte count
    describes a transfer that is no longer running."""
    queue, task = wired["queue"], wired["task"]
    writes: list[int] = []
    original_save = queue.save
    queue.save = lambda: (writes.append(1), original_save())[1]  # type: ignore[method-assign]

    def emit(ctx) -> None:
        before = len(writes)
        for done in (1024, 2048):
            ctx.on_progress(
                ProgressEvent(
                    item_index=0,
                    phase="transferring",
                    stream="media",
                    bytes_done=done,
                    bytes_total=4096,
                    bytes_per_sec=512.0,
                    eta_seconds=4.0,
                )
            )
        assert len(writes) == before, "progress must not write the queue file"

    worker = wired["build"](adapter=ScriptedAdapter(on_fetch=emit))
    queue.transition(task.id, "PROBING")
    worker.submit(task, "start")
    worker.drain()

    # The finished row also carries bytes, so select on the phase rather
    # than on "has bytes" -- otherwise this reads the completion frame.
    progressed = [
        p
        for name, p in wired["broadcaster"].events
        if name == "task" and p["progress"]["phase"] == "transferring"
    ]
    assert progressed, "and must still reach the event stream"
    assert progressed[-1]["progress"]["bytesDone"] == 2048
    assert progressed[-1]["progress"]["bytesPerSec"] == 512.0


def test_the_muxing_phase_reaches_the_wire(wired) -> None:
    """D-35: bytes never move during a mux, so a byte counter alone reaches
    100% and sits there while ffmpeg works. `phase` is what says otherwise."""
    queue, task = wired["queue"], wired["task"]

    def emit(ctx) -> None:
        ctx.on_progress(
            ProgressEvent(
                item_index=0,
                phase="muxing",
                stream="video",
                bytes_done=4096,
                bytes_total=4096,
                bytes_per_sec=0.0,
                eta_seconds=None,
            )
        )

    worker = wired["build"](adapter=ScriptedAdapter(on_fetch=emit))
    queue.transition(task.id, "PROBING")
    worker.submit(task, "start")
    worker.drain()

    phases = [
        p["progress"]["phase"] for name, p in wired["broadcaster"].events if name == "task"
    ]
    assert "muxing" in phases


def test_item_totals_survive_a_progress_update(wired) -> None:
    """`itemsTotal` is set at probe time and progress events do not carry
    it; overwriting it with None would blank the "3 of 7" the GUI shows."""
    queue, task = wired["queue"], wired["task"]

    def emit(ctx) -> None:
        ctx.on_progress(
            ProgressEvent(
                item_index=0,
                phase="transferring",
                stream="media",
                bytes_done=1,
                bytes_total=2,
                bytes_per_sec=1.0,
                eta_seconds=1.0,
            )
        )

    worker = wired["build"](
        adapter=ScriptedAdapter(manifest=make_manifest(items=3), on_fetch=emit)
    )
    queue.transition(task.id, "PROBING")
    worker.submit(task, "start")
    worker.drain()

    mid = [
        p for name, p in wired["broadcaster"].events
        if name == "task" and p["progress"]["bytesDone"] == 1
    ]
    assert mid and mid[-1]["progress"]["itemsTotal"] == 3
    assert queue.get(task.id).progress.items_done == 3


def test_items_done_advances_while_the_byte_counter_restarts(wired) -> None:
    """Each item has its own pump, so `bytesDone` resets at every carousel
    slot -- measured live as 456991, 0, 405220, 0, ... A row whose bar
    restarts seven times against a counter stuck at zero is
    indistinguishable from a transfer going in circles."""
    queue, task = wired["queue"], wired["task"]

    def emit(ctx) -> None:
        for index in (2, 5, 6):  # sparse, as `--select` makes them
            ctx.on_progress(
                ProgressEvent(
                    item_index=index,
                    phase="transferring",
                    stream="media",
                    bytes_done=10,
                    bytes_total=100,
                    bytes_per_sec=5.0,
                    eta_seconds=18.0,
                )
            )

    worker = wired["build"](
        adapter=ScriptedAdapter(manifest=make_manifest(items=7), on_fetch=emit)
    )
    queue.transition(task.id, "PROBING")
    worker.submit(task, "start")
    worker.drain()

    counts = [
        p["progress"]["itemsDone"]
        for name, p in wired["broadcaster"].events
        if name == "task" and p["progress"]["phase"] == "transferring"
    ]
    assert counts == [0, 1, 2], "counted, not read off the sparse item index"


# --- threading --------------------------------------------------------------


def test_jobs_run_one_at_a_time(wired) -> None:
    """D-36. Two overlapping transfers would make `bytesPerSec` mean nothing
    and double the traffic the governor is pacing."""
    overlapping: list[bool] = []
    active = threading.Event()

    def slow(ctx) -> None:
        overlapping.append(active.is_set())
        active.set()
        time.sleep(0.05)
        active.clear()

    queue, task = wired["queue"], wired["task"]
    second = queue.add(
        ParsedItem(
            platform="instagram",
            post_id="DEF456",
            canonical_url="https://www.instagram.com/p/DEF456/",
            source_url="https://www.instagram.com/p/DEF456/",
        )
    )
    worker = wired["build"](adapter=ScriptedAdapter(on_fetch=slow))
    queue.transition(task.id, "PROBING")
    queue.transition(second.id, "PROBING")

    worker.start()
    worker.submit(task, "start")
    worker.submit(second, "start")
    deadline = time.monotonic() + 5
    while worker.pending and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.2)
    worker.stop()

    assert overlapping == [False, False]


def test_the_thread_stops_cleanly(wired) -> None:
    worker = wired["build"]()
    worker.start()
    worker.start()  # idempotent
    worker.stop()
    worker.stop()  # and safe twice


def test_dispatch_cannot_be_rebound_under_a_running_thread(wired) -> None:
    """A rebind after start() would leave the running thread posting through
    the old dispatch -- two writers, which is the thing this design forbids."""
    worker = wired["build"]()
    worker.start()
    try:
        with pytest.raises(RuntimeError):
            worker.bind_dispatch(lambda run: run())
    finally:
        worker.stop()


def test_dispatch_is_where_every_mutation_goes(wired) -> None:
    """The seam itself: if a mutation ever bypassed `dispatch`, this test is
    the one that notices."""
    posted: list[object] = []
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    worker.bind_dispatch(lambda run: (posted.append(run), run())[1])
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    # ready, downloading, finish -- every state change went through the seam.
    assert len(posted) >= 3


def test_drain_returns_the_number_of_jobs_it_ran(wired) -> None:
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    assert worker.drain() == 0
    queue.transition(task.id, "PROBING")
    worker.submit(task, "probe")
    assert worker.drain() == 1


def test_drain_stops_at_the_shutdown_sentinel(wired) -> None:
    """`stop()` queues a sentinel. A `drain()` that ran past it would work
    through jobs the caller has just asked the worker to abandon."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"]()
    queue.transition(task.id, "PROBING")
    worker.stop()
    worker.submit(task, "start")

    assert worker.drain() == 0
    assert queue.get(task.id).state == "PROBING"


def test_an_unresolvable_path_is_left_for_the_transfer_to_report(wired, tmp_path) -> None:
    """Failing here would file a path error as a worker fault, losing the
    `path_too_long` code the transfer itself would have given it."""
    manifest = make_manifest()
    manifest.source.author = "a" * 300
    adapter = ScriptedAdapter(manifest=manifest)

    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](
        adapter=adapter, output_root=str(tmp_path / ("d" * 120))
    )
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).part_path is None
    assert adapter.fetches == 1, "the transfer still runs, and reports its own error"


def test_progress_for_a_removed_row_is_dropped(wired) -> None:
    """A late progress frame must not recreate a record the user deleted."""
    queue, task = wired["queue"], wired["task"]

    def remove_then_report(ctx) -> None:
        queue.remove([task.id])
        ctx.on_progress(
            ProgressEvent(
                item_index=0,
                phase="transferring",
                stream="media",
                bytes_done=1,
                bytes_total=2,
                bytes_per_sec=1.0,
                eta_seconds=1.0,
            )
        )

    worker = wired["build"](adapter=ScriptedAdapter(on_fetch=remove_then_report))
    queue.transition(task.id, "PROBING")
    worker.submit(task, "start")
    worker.drain()

    assert queue.list() == []


def test_a_completed_row_remembers_how_big_the_download_was(wired) -> None:
    """Measured on a live fetch: the last DOWNLOADING frame said
    10278051/10278051 and the COMPLETED frame that replaced it said 0/None.
    The finished row is the one a user actually looks at."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](adapter=ScriptedAdapter(manifest=make_manifest(items=2)))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    progress = queue.get(task.id).progress
    assert progress.items_done == 2 and progress.items_total == 2
    assert progress.bytes_done == 4096  # 2 items x 2048 from the fake result
    assert progress.bytes_total == 4096


def test_a_finished_row_with_no_bytes_reports_no_total(wired) -> None:
    """`bytesTotal: 0` would render as a 0-of-0 bar. Null renders as "—",
    which is what "nothing was transferred" actually looks like."""
    from mfp.models import FetchResultBudget as _Budget

    queue, task = wired["queue"], wired["task"]
    empty = FetchResult(
        ok=True,
        output_root="out",
        items=[FetchResultItem(index=0, status="ok", path="out/a.jpg", bytes=None)],
        budget=_Budget(platform="instagram", requests_used=1, requests_remaining=119),
    )
    worker = wired["build"](adapter=ScriptedAdapter(result=empty))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert queue.get(task.id).progress.bytes_total is None


def test_pausing_during_a_transfer_reaches_the_running_transfer(wired) -> None:
    """The defect this exists for: `ctx.cancel` snapshotted at job start
    makes Pause a button that recolours the row and lets the download run to
    completion. `standard_fetch` reads `lambda: ctx.cancel` on every chunk,
    so someone has to set it."""
    queue, task = wired["queue"], wired["task"]
    observed: list[bool] = []
    worker_box: list[TaskWorker] = []

    def midway(ctx) -> None:
        observed.append(ctx.cancel)          # before
        worker_box[0].request_stop(task.id)
        observed.append(ctx.cancel)          # after -- must have flipped

    worker = wired["build"](adapter=ScriptedAdapter(on_fetch=midway))
    worker_box.append(worker)
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert observed == [False, True]


def test_the_active_slot_is_released_even_when_the_transfer_raises(wired) -> None:
    """A leaked slot would make the NEXT job's pause flip a dead context."""
    queue, task = wired["queue"], wired["task"]
    worker = wired["build"](adapter=ScriptedAdapter(fetch_error=LoginWallError("wall")))
    queue.transition(task.id, "PROBING")

    worker.submit(task, "start")
    worker.drain()

    assert worker._active is None


def test_a_stop_requested_before_the_transfer_starts_is_seen_by_it(wired) -> None:
    """The stop can land between `_mark_downloading` and the first byte."""
    queue, task = wired["queue"], wired["task"]
    seen: list[bool] = []
    worker = wired["build"](adapter=ScriptedAdapter(on_fetch=lambda ctx: seen.append(ctx.cancel)))
    queue.transition(task.id, "PROBING")
    queue.transition(task.id, "READY")
    queue.transition(task.id, "DOWNLOADING")

    worker.submit(task, "start")
    worker._cancelled.add(task.id)  # as `request_stop` would, with no active job yet
    worker.drain()

    assert seen == [], "the job stops before the transfer rather than starting it"
