"""Tests for `mfp.serve` -- the runtime wiring behind `mfp serve` (G4, G6).

The binding refusal is the load-bearing test here. `server/security.py`
stops a *browser* reaching the API cross-site; it does nothing about another
machine on the LAN calling a 0.0.0.0-bound port directly. Since the API has
no authentication (O-3), the only defence is refusing the bind at all.

G6 adds a second load-bearing group: the queue lock. Two processes writing
one `queue.json` is corruption, and the whole point of the lock is that the
second one refuses rather than interleaving -- so the tests below assert the
refusal, the PID in the message, and the stale-lock reclaim that keeps a
hard-killed process from wedging the app permanently.

Those three were never the hard part. The hard part is the pair that pulls
against itself: an unreadable lock must not be reclaimed (that is a live
holder caught mid-create) *and* must not wedge startup (that is a dead one's
litter). Both directions have tests here, and they are the ones to read
first if this class is ever changed again.
"""

from __future__ import annotations

import io
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from mfp.config import AppConfig
from mfp.errors import QueueLocked
from mfp.serve import (
    NonLoopbackBind,
    QueueLock,
    build_app,
    check_bind,
    default_queue_lock_path,
    default_queue_path,
    own_process_started_at,
    process_is_alive,
    process_started_at,
)


class TestCheckBind:
    @pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1", "[::1]"])
    def test_loopback_addresses_are_accepted(self, host: str) -> None:
        check_bind(host)  # must not raise

    @pytest.mark.parametrize(
        "host",
        ["0.0.0.0", "192.168.1.10", "10.0.0.1", "::", "example.com", ""],
    )
    def test_non_loopback_addresses_are_refused(self, host: str) -> None:
        with pytest.raises(NonLoopbackBind) as exc:
            check_bind(host)
        assert "O-3" in str(exc.value)

    def test_the_refusal_names_the_host_so_the_message_is_actionable(self) -> None:
        with pytest.raises(NonLoopbackBind) as exc:
            check_bind("0.0.0.0")
        assert "0.0.0.0" in str(exc.value)


class TestDefaultQueuePath:
    def test_queue_file_sits_beside_config_in_appdata(self) -> None:
        path = default_queue_path()
        assert path.name == "queue.json"
        assert path.parent.name == "media-fetch-pipeline"

    def test_the_lock_sits_beside_the_queue_it_protects(self) -> None:
        assert default_queue_lock_path() == default_queue_path().with_name("queue.lock")

    def test_redirecting_the_queue_moves_the_lock_with_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A lock guarding a different file than the one being written is
        worse than no lock at all."""
        monkeypatch.setattr("mfp.serve.default_queue_path", lambda: tmp_path / "queue.json")
        assert default_queue_lock_path() == tmp_path / "queue.lock"


class TestBuildApp:
    def test_builds_against_the_supplied_paths_and_creates_the_parent_dir(
        self, tmp_path: Path
    ) -> None:
        queue_path = tmp_path / "nested" / "queue.json"
        app = build_app(config=AppConfig(), queue_path=queue_path)

        assert queue_path.parent.is_dir()
        assert app.state.queue is not None
        assert app.state.config.serve.port == 47821

    def test_an_existing_queue_file_is_loaded_rather_than_replaced(
        self, tmp_path: Path
    ) -> None:
        queue_path = tmp_path / "queue.json"
        queue_path.write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "tasks": [
                        {
                            "id": "t1",
                            "state": "PARSED",
                            "platform": "instagram",
                            "postId": "ABC",
                            "canonicalUrl": "https://www.instagram.com/p/ABC/",
                            "sourceUrl": "https://www.instagram.com/p/ABC/",
                            "createdAt": "2026-08-12T00:00:00+00:00",
                            "updatedAt": "2026-08-12T00:00:00+00:00",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        app = build_app(config=AppConfig(), queue_path=queue_path)
        assert [t.id for t in app.state.queue.list()] == ["t1"]

    def test_saving_config_through_the_app_writes_through_to_disk(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        written: list[AppConfig] = []
        monkeypatch.setattr("mfp.serve.save_config", lambda cfg: written.append(cfg))

        app = build_app(config=AppConfig(), queue_path=tmp_path / "queue.json")
        updated = AppConfig(output_root="D:/elsewhere")
        app.state.save_config(updated)

        assert written == [updated]

    def test_config_defaults_to_the_users_real_config_when_not_supplied(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        sentinel = AppConfig(output_root="D:/from-load-config")
        monkeypatch.setattr("mfp.serve.load_config", lambda: sentinel)

        app = build_app(queue_path=tmp_path / "queue.json")
        assert app.state.config.output_root == "D:/from-load-config"

    def test_gui_dist_is_passed_through_to_the_factory(self, tmp_path: Path) -> None:
        dist = tmp_path / "dist"
        dist.mkdir()
        (dist / "index.html").write_text("<div id='root'></div>", encoding="utf-8")

        app = build_app(
            config=AppConfig(), queue_path=tmp_path / "queue.json", gui_dist=dist
        )
        assert any(getattr(route, "name", None) == "gui" for route in app.routes)


# --- G6 §5.1 single-queue-writer lock ---------------------------------------


class TestProcessIsAlive:
    def test_this_process_is_alive(self) -> None:
        assert process_is_alive(os.getpid()) is True

    @pytest.mark.parametrize("pid", [0, -1])
    def test_a_nonsense_pid_is_not_alive(self, pid: int) -> None:
        assert process_is_alive(pid) is False

    def test_an_unopenable_pid_is_not_alive(self) -> None:
        """999999 is not a live PID on Windows; OpenProcess fails with
        ERROR_INVALID_PARAMETER, which is a definite 'no such process'."""
        assert process_is_alive(999_999) is False

    def test_an_exited_child_is_not_alive_even_though_its_handle_opens(self) -> None:
        """The branch that matters most. A process object outlives the
        process while any handle to it is open, so 'OpenProcess succeeded'
        is NOT 'still running' -- reading the exit code is what separates
        them, and getting this wrong would make every stale lock look live.
        """
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        try:
            assert process_is_alive(child.pid) is False
        finally:
            child.__exit__(None, None, None)

    def test_a_process_we_may_not_open_counts_as_alive(self) -> None:
        """PID 4 is the Windows System process: it exists, and OpenProcess
        refuses with ERROR_ACCESS_DENIED. The safe answer when the question
        cannot be answered is 'do not steal the lock'."""
        assert process_is_alive(4) is True


class TestProcessStartedAt:
    """The identity half. `process_is_alive` answers "is a process wearing
    this number"; only these can answer "is it the same one"."""

    def test_this_process_has_a_plausible_birth_instant(self) -> None:
        born = own_process_started_at()
        assert born is not None
        assert born.tzinfo is not None
        # Started, and started in the past. Both halves matter: a zero
        # FILETIME would satisfy neither and must not read as an answer.
        assert datetime(2020, 1, 1, tzinfo=timezone.utc) < born
        assert born <= datetime.now(timezone.utc)

    def test_two_children_born_apart_do_not_share_a_birth_instant(self) -> None:
        """The positive control. A field that returned the same value for
        every process would satisfy every other test here and detect no
        recycle at all."""
        first = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2)"])
        time.sleep(0.2)
        second = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2)"])
        try:
            born_first = process_started_at(first.pid)
            born_second = process_started_at(second.pid)
            assert born_first is not None and born_second is not None
            assert born_first < born_second
        finally:
            for child in (first, second):
                child.kill()
                child.wait()
                child.__exit__(None, None, None)

    @pytest.mark.parametrize("pid", [0, -1, 999_999])
    def test_a_pid_with_no_process_has_no_birth_instant(self, pid: int) -> None:
        assert process_started_at(pid) is None


class TestQueueLock:
    def test_acquiring_writes_the_pid_and_creates_the_parent_directory(
        self, tmp_path: Path
    ) -> None:
        lock_path = tmp_path / "nested" / "queue.lock"
        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            assert lock_path.is_file()
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()
        assert not lock_path.exists()

    def test_a_second_holder_is_refused_and_the_message_names_the_pid(
        self, tmp_path: Path
    ) -> None:
        lock_path = tmp_path / "queue.lock"
        first = QueueLock(lock_path)
        first.acquire()
        try:
            second = QueueLock(lock_path, is_alive=lambda _pid: True)
            with pytest.raises(QueueLocked) as exc:
                second.acquire()
            assert str(os.getpid()) in str(exc.value)
            assert exc.value.context["pid"] == os.getpid()
        finally:
            first.release()

    def test_a_stale_lock_from_a_dead_process_is_reclaimed(self, tmp_path: Path) -> None:
        """Otherwise one hard kill wedges the app forever, and the user has
        to delete a file nobody ever told them about."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(json.dumps({"pid": 999_999}), encoding="utf-8")

        lock = QueueLock(lock_path, is_alive=lambda _pid: False)
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()

    def test_a_lock_whose_pid_the_os_has_recycled_is_reclaimed(
        self, tmp_path: Path
    ) -> None:
        """The field failure, reproduced (2026-08-30).

        A sidecar was killed at 03:04:56 leaving a lock naming PID 35532.
        The next day at 03:04:48 Windows handed 35532 to `dllhost.exe`, so
        `process_is_alive` answered True forever and the GUI refused to
        start with "another media-fetch-pipeline process (PID 35532) is
        already serving this queue" -- naming a Windows COM surrogate.

        The number alone cannot tell those apart. The creation time can:
        this process was born a day AFTER the lock was written, so it is
        not the writer.
        """
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(
            json.dumps(
                {
                    "pid": 35532,
                    "startedAt": "2026-08-28T19:04:56.498730+00:00",
                    "processStartedAt": "2026-08-28T19:04:50+00:00",
                }
            ),
            encoding="utf-8",
        )
        squatter_born = datetime(2026, 8, 29, 19, 4, 48, tzinfo=timezone.utc)

        lock = QueueLock(
            lock_path,
            is_alive=lambda _pid: True,
            started_at=lambda _pid: squatter_born,
        )
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()

    def test_a_recycled_pid_is_caught_on_a_lock_written_before_the_fix(
        self, tmp_path: Path
    ) -> None:
        """Locks already on disk carry no `processStartedAt`, and the wedge
        they cause is the one users are living with. `startedAt` still
        settles it: the writer existed before it wrote."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(
            json.dumps({"pid": 35532, "startedAt": "2026-08-28T19:04:56.498730+00:00"}),
            encoding="utf-8",
        )
        squatter_born = datetime(2026, 8, 29, 19, 4, 48, tzinfo=timezone.utc)

        lock = QueueLock(
            lock_path,
            is_alive=lambda _pid: True,
            started_at=lambda _pid: squatter_born,
        )
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()

    def test_the_process_that_actually_wrote_the_lock_is_still_refused(
        self, tmp_path: Path
    ) -> None:
        """The other direction, and the one that matters more: loosening the
        liveness check must not let a second writer in. Same PID, same birth
        instant -- that is the holder, and it keeps the queue."""
        lock_path = tmp_path / "queue.lock"
        born = datetime(2026, 8, 29, 19, 4, 48, tzinfo=timezone.utc)
        lock_path.write_text(
            json.dumps(
                {
                    "pid": 35532,
                    "startedAt": "2026-08-29T19:05:00+00:00",
                    "processStartedAt": born.isoformat(),
                }
            ),
            encoding="utf-8",
        )

        with pytest.raises(QueueLocked) as exc:
            QueueLock(
                lock_path,
                is_alive=lambda _pid: True,
                started_at=lambda _pid: born,
            ).acquire()

        assert exc.value.context["pid"] == 35532

    def test_a_holder_whose_birth_cannot_be_read_is_never_reclaimed(
        self, tmp_path: Path
    ) -> None:
        """`GetProcessTimes` can refuse. When it does, the identity question
        is unanswerable -- and a lock you cannot prove is dead is one you
        must not take."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(
            json.dumps({"pid": 4242, "startedAt": "2026-08-29T19:05:00+00:00"}),
            encoding="utf-8",
        )

        with pytest.raises(QueueLocked) as exc:
            QueueLock(
                lock_path,
                is_alive=lambda _pid: True,
                started_at=lambda _pid: None,
            ).acquire()

        assert exc.value.context["pid"] == 4242

    def test_the_lock_records_the_holders_birth_not_just_its_number(
        self, tmp_path: Path
    ) -> None:
        """Without this field the next reader is back to inferring identity
        from `startedAt`, which only works one way round."""
        lock_path = tmp_path / "queue.lock"
        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            holder = lock.read_holder()
            assert holder["processStartedAt"] == own_process_started_at().isoformat()
        finally:
            lock.release()

    def test_a_corrupt_lock_file_is_reclaimed_rather_than_wedging_startup(
        self, tmp_path: Path
    ) -> None:
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text("not json at all", encoding="utf-8")

        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()

    def test_a_lock_naming_a_non_integer_pid_is_reclaimed(self, tmp_path: Path) -> None:
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(json.dumps({"pid": "yesterday"}), encoding="utf-8")

        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()

    def test_a_zero_byte_lock_is_refused_rather_than_reclaimed(
        self, tmp_path: Path
    ) -> None:
        """The TOCTOU regression, and the reason for everything below it.

        `O_EXCL` puts the name on disk before the payload can be written
        into it, so the process that *loses* the create can observe a
        zero-byte file. Reading that as "names nobody, therefore stale"
        reclaimed a lock a live process was holding, and both went on to
        write the same `queue.json`.
        """
        lock_path = tmp_path / "queue.lock"
        lock_path.write_bytes(b"")

        def _never_asked(pid: int) -> bool:
            raise AssertionError(f"there is no PID here to probe, yet {pid} was")

        with pytest.raises(QueueLocked) as exc:
            QueueLock(lock_path, is_alive=_never_asked).acquire()

        assert "starting up" in str(exc.value)
        # Untouched: whoever is mid-create still owns this name.
        assert lock_path.read_bytes() == b""

    def test_an_empty_lock_that_fills_in_names_the_holder_that_wrote_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Believing the first read is what made the window fatal. A reader
        that catches the file empty must look again -- and then refuse by
        PID, which is the message the user can act on."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(json.dumps({"pid": 4242}), encoding="utf-8")

        real_read_bytes = Path.read_bytes
        looks: list[None] = []

        def _empty_on_the_first_look(self: Path) -> bytes:
            looks.append(None)
            return b"" if len(looks) == 1 else real_read_bytes(self)

        monkeypatch.setattr(Path, "read_bytes", _empty_on_the_first_look)

        with pytest.raises(QueueLocked) as exc:
            QueueLock(lock_path, is_alive=lambda _pid: True).acquire()

        assert exc.value.context["pid"] == 4242
        assert len(looks) > 1, "the empty read was believed instead of re-read"

    def test_a_zero_byte_lock_left_behind_long_ago_is_still_reclaimed(
        self, tmp_path: Path
    ) -> None:
        """The other half of the rule: patience for a create in flight must
        not become a permanent wedge. Nothing is still mid-write ten minutes
        later, so an empty file that old is garbage, not a holder."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_bytes(b"")
        long_ago = time.time() - 600
        os.utime(lock_path, (long_ago, long_ago))

        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()

    def test_a_lock_that_cannot_be_read_is_never_reclaimed_however_old(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Age settles an *empty* file because emptiness is a claim about
        its content. A file that will not open makes no claim at all -- it
        may be a perfectly good lock a scanner has open for a moment -- so
        the same age proves nothing and must not license a reclaim."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
        long_ago = time.time() - 600
        os.utime(lock_path, (long_ago, long_ago))

        def _in_use(_self: Path) -> bytes:
            raise PermissionError(13, "in use by another process")

        monkeypatch.setattr(Path, "read_bytes", _in_use)

        with pytest.raises(QueueLocked) as exc:
            QueueLock(lock_path, is_alive=lambda _pid: True).acquire()

        assert "cannot be read" in str(exc.value)
        assert "delete the file" in str(exc.value), "the one refusal a user must clear by hand"
        assert lock_path.is_file()

    def test_the_lock_name_never_appears_on_disk_without_its_payload(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The fix at its source rather than at the reader: whatever a
        concurrent process manages to see under this name, it is never a
        file with no PID in it."""
        lock_path = tmp_path / "queue.lock"
        real_write = os.write
        seen: list[int | None] = []

        def _note_what_a_reader_would_see(fd: int, data: bytes) -> int:
            seen.append(lock_path.stat().st_size if lock_path.exists() else None)
            return real_write(fd, data)

        monkeypatch.setattr(os, "write", _note_what_a_reader_would_see)

        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            assert seen, "no payload was written at all"
            assert 0 not in seen, "the lock name existed, empty, mid-write"
            assert lock.read_holder()["pid"] == os.getpid()
            assert not list(tmp_path.glob("*.tmp")), "staged file left behind"
        finally:
            lock.release()

    def test_a_filesystem_without_hard_links_still_gets_a_lock(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """FAT/exFAT and some network shares cannot link. Refusing to start
        there would be a worse bug than the write window it reopens -- which
        is the window the tolerant reader exists to cover."""

        def _unsupported(_src: object, _dst: object) -> None:
            raise OSError(1, "Incorrect function")

        monkeypatch.setattr(os, "link", _unsupported)

        lock_path = tmp_path / "queue.lock"
        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
            assert not list(tmp_path.glob("*.tmp")), "staged file left behind"
        finally:
            lock.release()

    def test_a_lock_released_while_we_were_looking_is_taken_not_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Losing the create and then finding no file at all means the
        holder let go in between. That is a lock to take -- but unlinking a
        file that is already gone used to report `could not reclaim` and
        exit 1 instead."""
        lock_path = tmp_path / "queue.lock"
        real_open = os.open
        calls: list[None] = []

        def _taken_on_the_first_try(path: object, flags: int, *args: object) -> int:
            calls.append(None)
            if len(calls) == 1:
                raise FileExistsError(17, "File exists")
            return real_open(path, flags, *args)

        monkeypatch.setattr(os, "open", _taken_on_the_first_try)

        lock = QueueLock(lock_path)
        lock.acquire()
        try:
            assert lock.read_holder()["pid"] == os.getpid()
        finally:
            lock.release()

    def test_losing_the_reclaim_race_refuses_rather_than_retrying(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Two processes reclaiming the same stale lock: one must lose.
        Retrying is how they both end up believing they won."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(json.dumps({"pid": 999_999}), encoding="utf-8")
        lock = QueueLock(lock_path, is_alive=lambda _pid: False)

        def _always_taken(*_args: object, **_kwargs: object) -> int:
            raise FileExistsError(17, "File exists")

        monkeypatch.setattr(os, "open", _always_taken)

        with pytest.raises(QueueLocked) as exc:
            lock.acquire()
        assert "race" in str(exc.value)

    def test_an_unremovable_stale_lock_refuses_instead_of_pretending(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """If the stale file cannot be deleted -- held open by a virus
        scanner, say -- proceeding anyway would mean serving with no lock at
        all while believing we hold one."""
        lock_path = tmp_path / "queue.lock"
        lock_path.write_text(json.dumps({"pid": 999_999}), encoding="utf-8")

        def _refuse(_self: Path, **_kwargs: object) -> None:
            raise PermissionError(13, "in use by another process")

        monkeypatch.setattr(Path, "unlink", _refuse)

        with pytest.raises(QueueLocked, match="reclaim"):
            QueueLock(lock_path, is_alive=lambda _pid: False).acquire()

    def test_read_holder_returns_none_when_there_is_no_lock_file(
        self, tmp_path: Path
    ) -> None:
        assert QueueLock(tmp_path / "absent.lock").read_holder() is None

    def test_release_is_a_no_op_when_the_lock_was_never_taken(self, tmp_path: Path) -> None:
        QueueLock(tmp_path / "queue.lock").release()  # must not raise

    def test_release_survives_the_lock_file_vanishing_under_it(
        self, tmp_path: Path
    ) -> None:
        """A clean shutdown must not turn into a crash report because
        something else removed the file first."""
        lock_path = tmp_path / "queue.lock"
        lock = QueueLock(lock_path)
        lock.acquire()
        lock_path.unlink()
        lock.release()  # must not raise


# --- G6 §4.1/§7.2/§7.3 handshake, socket, parent-death watch ----------------


class TestEmitReady:
    def test_exactly_one_json_line_with_the_port_and_pid(self) -> None:
        stream = io.StringIO()
        from mfp.serve import READY_API_VERSION, emit_ready

        emit_ready(51877, stream=stream)

        lines = stream.getvalue().splitlines()
        assert len(lines) == 1
        assert json.loads(lines[0]) == {
            "event": "ready",
            "port": 51877,
            "apiVersion": READY_API_VERSION,
            "pid": os.getpid(),
        }

    def test_defaults_to_stdout(self, capsys: pytest.CaptureFixture[str]) -> None:
        from mfp.serve import emit_ready

        emit_ready(1234)
        assert json.loads(capsys.readouterr().out)["port"] == 1234


class TestBindSocket:
    def test_port_zero_binds_a_real_port_that_accepts_a_connection(self) -> None:
        from mfp.serve import bind_socket

        sock = bind_socket("127.0.0.1", 0)
        try:
            port = sock.getsockname()[1]
            assert port != 0
            # Bound is not the same as listening. The ready line goes out
            # right after this, so a shell that connects immediately must
            # not be refused.
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                pass
        finally:
            sock.close()

    def test_an_ipv6_loopback_host_binds_on_the_ipv6_family(self) -> None:
        from mfp.serve import bind_socket

        sock = bind_socket("[::1]", 0)
        try:
            assert sock.family == socket.AF_INET6
        finally:
            sock.close()

    def test_a_port_already_in_use_raises_rather_than_stealing_the_listener(self) -> None:
        """The Windows reason `SO_REUSEADDR` is deliberately NOT set: with
        it, this second bind would SUCCEED and quietly hijack the live
        listener instead of failing honestly."""
        from mfp.serve import bind_socket

        first = bind_socket("127.0.0.1", 0)
        try:
            with pytest.raises(OSError):
                bind_socket("127.0.0.1", first.getsockname()[1])
        finally:
            first.close()


class TestStdinEofWatcher:
    def test_eof_exits_the_process_immediately(self) -> None:
        from mfp.serve import _watch_stdin_eof

        exits: list[int] = []

        class _Stdin:
            def __init__(self) -> None:
                self.buffer = self
                self._chunks = [b"x", b""]

            def read(self, _n: int) -> bytes:
                return self._chunks.pop(0)

        _watch_stdin_eof(exit_fn=exits.append, stdin=_Stdin())
        assert exits == [0]

    def test_a_stdin_that_raises_is_treated_as_eof(self) -> None:
        """A detached stdin raises instead of returning b''. Either way the
        parent is unreachable, which is the whole signal."""
        from mfp.serve import _watch_stdin_eof

        exits: list[int] = []

        class _Broken:
            @property
            def buffer(self):
                raise ValueError("I/O operation on closed file")

        _watch_stdin_eof(exit_fn=exits.append, stdin=_Broken())
        assert exits == [0]

    def test_the_watcher_thread_is_a_daemon(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A non-daemon watcher would itself keep the process alive, which
        is the exact opposite of what it is for."""
        import mfp.serve as serve_module

        monkeypatch.setattr(serve_module, "_watch_stdin_eof", lambda: time.sleep(5))
        thread = serve_module.start_stdin_eof_watcher()
        assert thread.daemon is True


# --- run() ------------------------------------------------------------------


class _FakeServer:
    """Stands in for `uvicorn.Server`, recording what it was handed."""

    instances: list["_FakeServer"] = []

    def __init__(self, config) -> None:
        self.config = config
        self.sockets = None
        self.bound_ports: list[int] = []
        _FakeServer.instances.append(self)

    def run(self, sockets=None) -> None:
        self.sockets = sockets
        # Read the port here, while the socket is still open: `run()` closes
        # it on the way out, and a closed socket cannot answer.
        self.bound_ports = [sock.getsockname()[1] for sock in sockets or []]


@pytest.fixture
def fake_uvicorn(monkeypatch: pytest.MonkeyPatch):
    import uvicorn

    _FakeServer.instances.clear()
    monkeypatch.setattr(uvicorn, "Server", _FakeServer)
    return _FakeServer


@pytest.fixture
def isolated_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the queue -- and therefore the lock -- at a temp dir, so no
    test can take the real `%APPDATA%` lock out from under a running app."""
    monkeypatch.setattr("mfp.serve.default_queue_path", lambda: tmp_path / "queue.json")
    monkeypatch.setattr("mfp.serve.load_config", AppConfig)
    return tmp_path


class TestRun:
    def test_run_refuses_before_opening_a_socket(
        self, monkeypatch: pytest.MonkeyPatch, isolated_state: Path
    ) -> None:
        """The check must happen before the socket exists, not after."""
        import mfp.serve as serve_module

        def _explode(*args: object, **kwargs: object) -> None:  # pragma: no cover
            raise AssertionError("bind_socket must not be reached")

        monkeypatch.setattr(serve_module, "bind_socket", _explode)

        from mfp.serve import run

        with pytest.raises(NonLoopbackBind):
            run(host="0.0.0.0")

    def test_a_bare_run_binds_the_configured_port_and_prints_nothing(
        self, fake_uvicorn, isolated_state: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from mfp.serve import run

        assert run(port=0) == 0

        server = fake_uvicorn.instances[0]
        assert server.sockets is not None and len(server.sockets) == 1
        assert capsys.readouterr().out == ""

    def test_ready_json_reports_the_port_the_os_actually_chose(
        self, fake_uvicorn, isolated_state: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """`--port 0` is worthless unless the caller learns the answer."""
        from mfp.serve import run

        run(port=0, ready_json=True)

        payload = json.loads(capsys.readouterr().out)
        assert payload["event"] == "ready"
        assert payload["port"] > 0
        assert payload["port"] == fake_uvicorn.instances[0].bound_ports[0]

    def test_the_ready_line_is_emitted_after_the_bind_and_before_serving(
        self, fake_uvicorn, isolated_state: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Emitting before the bind would announce a port that might fail to
        bind; emitting after `run()` is impossible, because it blocks."""
        import mfp.serve as serve_module

        order: list[str] = []
        real_bind = serve_module.bind_socket

        def _bind(host: str, port: int):
            order.append("bind")
            return real_bind(host, port)

        monkeypatch.setattr(serve_module, "bind_socket", _bind)
        monkeypatch.setattr(
            serve_module, "emit_ready", lambda port, **kw: order.append("ready")
        )
        monkeypatch.setattr(_FakeServer, "run", lambda self, sockets=None: order.append("serve"))

        serve_module.run(port=0, ready_json=True)
        assert order == ["bind", "ready", "serve"]

    def test_explicit_arguments_win_over_config(
        self, fake_uvicorn, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        import mfp.serve as serve_module

        monkeypatch.setattr(
            serve_module,
            "load_config",
            lambda: AppConfig.model_validate({"serve": {"host": "127.0.0.1", "port": 1}}),
        )
        monkeypatch.setattr(serve_module, "default_queue_path", lambda: tmp_path / "queue.json")

        bound: list[tuple[str, int]] = []
        real_bind = serve_module.bind_socket

        def _record(host: str, port: int):
            bound.append((host, port))
            return real_bind(host, 0)  # never actually take port 2

        monkeypatch.setattr(serve_module, "bind_socket", _record)

        serve_module.run(host="localhost", port=2)
        assert bound == [("localhost", 2)]

    def test_exit_on_stdin_eof_starts_the_watcher_only_when_asked(
        self, fake_uvicorn, isolated_state: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import mfp.serve as serve_module

        started: list[int] = []
        monkeypatch.setattr(
            serve_module, "start_stdin_eof_watcher", lambda: started.append(1)
        )

        serve_module.run(port=0)
        assert started == []

        serve_module.run(port=0, exit_on_stdin_eof=True)
        assert started == [1]

    def test_gui_dist_reaches_the_app_factory(
        self, fake_uvicorn, isolated_state: Path, tmp_path: Path
    ) -> None:
        dist = tmp_path / "dist"
        dist.mkdir()
        (dist / "index.html").write_text("<div id='root'></div>", encoding="utf-8")

        from mfp.serve import run

        run(port=0, gui_dist=str(dist))
        app = fake_uvicorn.instances[0].config.app
        assert any(getattr(route, "name", None) == "gui" for route in app.routes)

    def test_a_missing_gui_dist_is_a_startup_error_not_a_blank_window(
        self, fake_uvicorn, isolated_state: Path, tmp_path: Path
    ) -> None:
        from mfp.serve import run

        with pytest.raises(ValueError, match="index.html"):
            run(port=0, gui_dist=str(tmp_path / "nowhere"))

    def test_the_queue_lock_is_released_when_serving_ends(
        self, fake_uvicorn, isolated_state: Path
    ) -> None:
        from mfp.serve import run

        run(port=0)
        assert not (isolated_state / "queue.lock").exists()

    def test_the_queue_lock_is_released_even_when_startup_explodes(
        self, fake_uvicorn, isolated_state: Path, tmp_path: Path
    ) -> None:
        """Otherwise one bad `--gui-dist` leaves a lock behind and the next
        launch reports a phantom second instance."""
        from mfp.serve import run

        with pytest.raises(ValueError):
            run(port=0, gui_dist=str(tmp_path / "nowhere"))
        assert not (isolated_state / "queue.lock").exists()

    def test_a_second_serve_on_the_same_queue_refuses_by_name(
        self, fake_uvicorn, isolated_state: Path
    ) -> None:
        """§11.1: 'second serve on the same queue exits with queue_locked
        naming the PID'. The holder recorded here is this very test process,
        so the liveness probe is the real one, not a stub."""
        from mfp.serve import run

        (isolated_state / "queue.lock").write_text(
            json.dumps({"pid": os.getpid()}), encoding="utf-8"
        )

        with pytest.raises(QueueLocked) as exc:
            run(port=0)
        assert exc.value.error_code == "queue_locked"
        assert str(os.getpid()) in str(exc.value)
        # And the incumbent's lock is still there: a refused start must not
        # remove the lock it just lost to.
        assert (isolated_state / "queue.lock").is_file()
