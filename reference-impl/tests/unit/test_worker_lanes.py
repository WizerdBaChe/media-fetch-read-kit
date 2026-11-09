"""Two lanes: a transfer must not wait behind a probe, and vice versa.

The user's report: pressing 下載 on one row while another was being analysed
left it sitting in 下載中 until the probe finished. The cause was one thread
doing both halves back to back, which coupled two kinds of work that have
different constraints -- a probe drives a browser and is paced by the budget
governor (D-33); a CDN transfer takes no budget slot at all (D-34).

What must still hold after the split:

  D-36  one transfer at a time
  D-42  every queue mutation still goes through `dispatch`
  M2    the shared browser is closed on every path out
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mfp.captions import ORIGINAL_LANG
from mfp.config import AppConfig
from mfp.inputs import ParsedItem
from mfp.models import Manifest, ManifestSource, MediaItem, Variant
from mfp.queue import Task, TaskQueue
from mfp.server.app import create_app
from mfp.server.worker import Job, TaskWorker


class Recorder:
    """An adapter that reports when each half starts and finishes."""

    def __init__(self) -> None:
        self.events: list[str] = []
        #: What `FetchContext.caption_language` said on each transfer, so a
        #: decision made in the worker can be checked where it lands.
        self.caption_languages: list[str | None] = []
        self.lock = threading.Lock()
        self.probe_gate = threading.Event()
        self.probe_gate.set()
        self.transfer_gate = threading.Event()
        self.transfer_gate.set()

    def _note(self, what: str) -> None:
        with self.lock:
            self.events.append(what)

    def matches(self, url: str) -> bool:
        return True

    def probe(self, url: str, ctx):
        self._note(f"probe:start:{url}")
        self.probe_gate.wait(timeout=5)
        self._note(f"probe:end:{url}")
        return Manifest(
            source=ManifestSource(platform="instagram", url=url, id="X"),
            items=[
                MediaItem(
                    index=0,
                    kind="image",
                    variants=[Variant(url="https://cdn.example/a.jpg", ext="jpg")],
                )
            ],
        )

    def fetch(self, manifest, policy, ctx):
        url = manifest.source.url
        with self.lock:
            self.caption_languages.append(ctx.caption_language)
        self._note(f"transfer:start:{url}")
        self.transfer_gate.wait(timeout=5)
        self._note(f"transfer:end:{url}")
        from mfp.models import FetchResult, FetchResultBudget

        # `outputRoot` and `budget` are REQUIRED, and this fixture omitted
        # both for as long as it existed. Every call raised ValidationError
        # inside `mfp-worker-transfer`; the worker's failure path caught it,
        # the notes above were already written, and the assertions -- which
        # only read the notes -- stayed green. So a test named "transfers
        # stay serial" was measuring serialisation of the FAILURE path.
        #
        # It surfaced as a `PytestUnhandledThreadExceptionWarning` that came
        # and went between runs, because whether the dying thread is noticed
        # depends on when it dies relative to teardown. A flaky WARNING was
        # the only thing this ever said out loud.
        return FetchResult(
            ok=True,
            output_root=str(ctx.output_root),
            items=[],
            posts=[],
            budget=FetchResultBudget(
                platform=manifest.source.platform,
                requests_used=0,
                requests_remaining=120,
            ),
        )


def make_worker(tmp_path: Path, adapter) -> tuple[TaskWorker, TaskQueue]:
    queue = TaskQueue(tmp_path / "queue.json")
    config = AppConfig()
    config.output_root = str(tmp_path / "out")
    worker = TaskWorker(
        queue=queue,
        config=config,
        broadcaster=_NullBroadcaster(),
        state_dir=tmp_path,
        adapter_for=lambda _platform: adapter,
    )
    return worker, queue


class _NullBroadcaster:
    def publish(self, *_args, **_kwargs) -> None:
        return None


def _task(queue: TaskQueue, url: str) -> Task:
    return queue.add(
        ParsedItem(
            platform="instagram",
            post_id=url.rstrip("/").rsplit("/", 1)[-1],
            canonical_url=url,
            source_url=url,
        )
    )


def test_an_injected_adapter_leaves_the_browser_alone(tmp_path: Path) -> None:
    """A browser this worker never handed out is not its to close."""
    worker, _queue = make_worker(tmp_path, Recorder())
    assert worker._browser is None


def test_drain_runs_both_lanes(tmp_path: Path) -> None:
    """`drain` is what 33 existing tests use to run a job to completion. The
    lanes are a threading arrangement; draining must produce the same end
    state a threaded run would."""
    adapter = Recorder()
    worker, queue = make_worker(tmp_path, adapter)
    task = _task(queue, "https://www.instagram.com/p/AAA/")
    worker.submit(task, "start")

    assert worker.drain() == 1
    assert [e for e in adapter.events if e.startswith("transfer")], adapter.events


def test_pending_counts_work_on_both_lanes(tmp_path: Path) -> None:
    """A probed job waiting for bytes is still pending. Counting only the
    probe queue would report "nothing left" with transfers still to run."""
    adapter = Recorder()
    worker, queue = make_worker(tmp_path, adapter)
    task = _task(queue, "https://www.instagram.com/p/BBB/")
    worker.submit(task, "start")
    assert worker.pending == 1

    # Run the probe half only, leaving the transfer queued.
    adapter.transfer_gate.clear()
    worker._run_guarded(worker._jobs.get_nowait())
    assert worker.pending == 1, "the queued transfer vanished from the count"


def test_a_transfer_does_not_wait_behind_the_next_probe(tmp_path: Path) -> None:
    """The reported symptom, as a test.

    Two tasks: the first is probed and its transfer queued, then the second
    probe is held open. With one lane the transfer could not start until that
    probe returned. With two, it starts while the probe is still blocked.
    """
    adapter = Recorder()
    worker, queue = make_worker(tmp_path, adapter)
    first = _task(queue, "https://www.instagram.com/p/CCC/")
    second = _task(queue, "https://www.instagram.com/p/DDD/")

    worker.start()
    deadline = threading.Event()
    try:
        # Hold the transfer from the outset, so the first one is still
        # running when the assertions below are made.
        adapter.transfer_gate.clear()
        adapter.probe_gate.set()
        worker.submit(first, "start")

        # WAIT for the first probe to finish before closing the gate. Without
        # this the two lines raced: closing it while the first probe was
        # still inside `probe_gate.wait` stranded that probe for the full
        # five seconds, so no transfer was ever queued and the poll below
        # timed out with `started` False -- one flake in 2596 tests, seen
        # only under the load of the whole suite, never in isolation.
        for _ in range(200):
            with adapter.lock:
                if f"probe:end:{first.canonical_url}" in adapter.events:
                    break
            deadline.wait(0.05)
        else:  # pragma: no cover - the machine is wedged, not the code
            pytest.fail(f"the first probe never finished: {adapter.events}")

        # Hold the NEXT probe open, then queue it.
        adapter.probe_gate.clear()
        worker.submit(second, "start")

        started = False
        for _ in range(100):
            with adapter.lock:
                started = any(e.startswith("transfer:start") for e in adapter.events)
                probing = any(e == "probe:start:https://www.instagram.com/p/DDD/"
                              for e in adapter.events)
            if started and probing:
                break
            deadline.wait(0.05)

        with adapter.lock:
            events = list(adapter.events)
        assert started, f"the transfer never began while a probe was open: {events}"
        assert "probe:end:https://www.instagram.com/p/DDD/" not in events, (
            "the second probe finished, so this proves nothing about overlap"
        )
    finally:
        adapter.probe_gate.set()
        adapter.transfer_gate.set()
        worker.stop(timeout=5)


def test_the_default_dispatch_lets_only_one_mutation_run_at_a_time(
    tmp_path: Path,
) -> None:
    """D-42's「one queue writer」, made true rather than assumed.

    Deterministic on purpose. The lane tests exercise this too, but only by
    racing: with the guard removed they failed 3 times in 10 -- which is a
    symptom, not a gate. Here two threads dispatch at once and the callable
    reports whether it ever overlapped itself, so the answer does not depend
    on how the machine felt.

    What this defends is the DEFAULT. The server binds
    `loop.call_soon_threadsafe` and gets one owning thread, which is
    stronger; anything that calls `start()` without binding one used to get
    two threads writing `queue.json` through the same `.tmp` name, and on
    Windows that is `[WinError 32]` plus a dead worker.
    """
    worker, _queue = make_worker(tmp_path, Recorder())

    inside = 0
    overlapped = False
    lock = threading.Lock()
    ready = threading.Barrier(2)

    def mutate() -> None:
        nonlocal inside, overlapped
        with lock:
            inside += 1
            if inside > 1:
                overlapped = True
        threading.Event().wait(0.05)
        with lock:
            inside -= 1

    def caller() -> None:
        ready.wait(timeout=5)
        for _ in range(10):
            worker._dispatch(mutate)

    threads = [threading.Thread(target=caller) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert not overlapped, "two queue mutations ran at once through the default dispatch"


def test_transfers_stay_serial(tmp_path: Path) -> None:
    """D-36 is unchanged: one transfer at a time, however many are queued."""
    adapter = Recorder()
    worker, queue = make_worker(tmp_path, adapter)
    tasks = [
        _task(queue, f"https://www.instagram.com/p/S{n}/") for n in range(3)
    ]

    concurrent = 0
    peak = 0
    lock = threading.Lock()
    original = adapter.fetch

    def counting_fetch(manifest, policy, ctx):
        nonlocal concurrent, peak
        with lock:
            concurrent += 1
            peak = max(peak, concurrent)
        try:
            return original(manifest, policy, ctx)
        finally:
            with lock:
                concurrent -= 1

    adapter.fetch = counting_fetch  # type: ignore[method-assign]

    worker.start()
    try:
        for task in tasks:
            worker.submit(task, "start")
        for _ in range(200):
            if len([e for e in adapter.events if e.startswith("transfer:end")]) == 3:
                break
            threading.Event().wait(0.05)
    finally:
        worker.stop(timeout=5)

    assert peak == 1, f"{peak} transfers ran at once; D-36 says one"


def test_stop_closes_the_browser_even_if_the_lane_never_ran(tmp_path: Path) -> None:
    """`stop` is belt and braces over the lane's own `finally`: a worker that
    was never started must not leave a browser behind either."""
    closed = []

    class FakeBrowser:
        def close(self) -> None:
            closed.append(True)

    worker, _queue = make_worker(tmp_path, Recorder())
    worker._browser = FakeBrowser()  # type: ignore[assignment]
    worker.stop(timeout=1)
    assert closed, "stop() did not close the browser"


# --- 一併存字幕: which language, decided where ---------------------------------
#
# The toggle is on/off and the language is always the one that was SPOKEN
# (D-156/P-49), so the whole decision is 「`ORIGINAL_LANG` or nothing」. What
# needs proving is where each half of it is read: the PIN travels with the
# job, the DEFAULT is read when the job runs, and neither may be the value
# that happened to be true when the process started.


def _job(write_subs: bool | None) -> Job:
    return Job(task_id="t1", url="https://www.instagram.com/p/AAA/", intent="start",
               write_subs=write_subs)


@pytest.mark.parametrize(
    ("pinned", "default", "expected"),
    [
        (None, False, None),          # inherits, and the setting says no
        (None, True, ORIGINAL_LANG),  # inherits, and the setting says yes
        (True, False, ORIGINAL_LANG),  # the paste asked for captions
        (False, True, None),          # the paste asked NOT to have them
    ],
)
def test_who_decides_whether_captions_are_asked_for(
    tmp_path: Path, pinned: bool | None, default: bool, expected: str | None
) -> None:
    # Four states, enumerated: the row's pin wins where it exists, and the
    # one a plain boolean could not express is the last line -- 「off for this
    # paste」 while the global setting is on.
    worker, _queue = make_worker(tmp_path, Recorder())
    worker._config_at_build.write_subs = default
    assert worker._caption_language_for(_job(pinned)) == expected


def test_the_pin_reaches_the_adapter_and_not_just_the_worker(tmp_path: Path) -> None:
    """`caption_language` is what the download path already reads as 「ask for
    captions」; a decision that never reaches the FetchContext is a setting
    with no producer (D-155)."""
    adapter = Recorder()
    worker, queue = make_worker(tmp_path, adapter)
    task = queue.add_many(
        [
            ParsedItem(
                platform="instagram",
                post_id="AAA",
                canonical_url="https://www.instagram.com/p/AAA/",
                source_url="https://www.instagram.com/p/AAA/",
            )
        ],
        write_subs=True,
    )[0]
    worker.submit(task, "start")
    worker.drain()

    assert adapter.caption_languages == [ORIGINAL_LANG], adapter.caption_languages


def test_a_changed_setting_reaches_a_running_worker(tmp_path: Path) -> None:
    """`PUT /v1/config` REBINDS `app.state.config`, so a worker holding the
    object it was constructed with reads settings that stopped being true.

    Pre-existing and not specific to captions: 品質 and 輸出資料夾 have gone
    into that same object since the settings panel shipped, which is why this
    test asserts `policy` alongside `writeSubs`.
    """
    adapter = Recorder()
    worker, queue = make_worker(tmp_path, adapter)
    app = create_app(
        queue=queue,
        config=worker._config_at_build,
        save_config=lambda _config: None,
        worker=worker,
    )

    with TestClient(app, base_url="http://127.0.0.1:47821") as client:
        body = client.get("/v1/config").json()
        body["writeSubs"] = True
        body["policy"] = "max-height:720"
        assert client.put("/v1/config", json=body).status_code == 200

        assert worker._config.write_subs is True
        assert worker._config.policy == "max-height:720"
        # And the decision that reads it, so this is not a test about an
        # attribute nobody consults.
        assert worker._caption_language_for(_job(None)) == ORIGINAL_LANG
