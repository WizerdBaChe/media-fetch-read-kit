"""Tests for `mfp.adapters.instagram.chrome` (PSM Batch 1 core §5.2-5.3, M2).

No browser is launched and no socket is opened: the launcher, the CDP
connector and the HTTP getter are all injected. That is not only about speed
-- the rules that matter most here are the lifecycle ones ("zero orphan
Chrome processes after a run", M2 acceptance), and those are precisely the
ones a live-browser test observes badly and a fake observes exactly.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mfp.adapters.instagram.chrome import (
    PID_FILE_NAME,
    ChromeSession,
    assert_no_prohibited_flags,
    browser_websocket_url,
    build_argv,
    chrome_session,
    read_devtools_port,
    reap_orphan,
    resolve_profile_dir,
    terminate,
    write_pid,
)
from mfp.config import ChromeConfig
from mfp.errors import CdpTimeoutError, ChromeDefaultProfileError, DependencyMissingError


class FakeProcess:
    def __init__(self, pid: int = 4242) -> None:
        self.pid = pid
        self.terminated = False
        self.killed = False
        self._returncode: int | None = None
        self.wait_raises = False

    def poll(self) -> int | None:
        return self._returncode

    def terminate(self) -> None:
        self.terminated = True
        self._returncode = 0

    def kill(self) -> None:
        self.killed = True
        self._returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        if self.wait_raises:
            raise TimeoutError("did not exit")
        return self._returncode or 0


class FakeConnection:
    """Replays scripted CDP replies and records what was asked."""

    def __init__(self, replies: dict[str, Any] | None = None) -> None:
        self.sent: list[tuple[str, dict[str, Any] | None, str | None]] = []
        self.closed = False
        self.waited: list[str] = []
        self.wait_raises: Exception | None = None
        self.replies: dict[str, Any] = {
            "Target.createTarget": {"targetId": "T1"},
            "Target.attachToTarget": {"sessionId": "S1"},
            "Page.enable": {},
            "Page.navigate": {"frameId": "F1"},
            "Target.closeTarget": {"success": True},
            "Runtime.evaluate": {"result": {"type": "string", "value": "<html>ok</html>"}},
            **(replies or {}),
        }

    def send(self, method, params=None, session_id=None, timeout=10.0):
        self.sent.append((method, params, session_id))
        reply = self.replies[method]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def wait_for_event(self, method, timeout=30.0):
        self.waited.append(method)
        if self.wait_raises is not None:
            raise self.wait_raises
        return {}

    def close(self) -> None:
        self.closed = True


def make_session(tmp_path: Path, connection: FakeConnection, process: FakeProcess | None = None):
    return ChromeSession(
        connection=connection,
        port=51417,
        process=process or FakeProcess(),
        pid_path=tmp_path / PID_FILE_NAME,
    )


# --- flags (PSM §5.2, normative) ---------------------------------------------


class TestArgv:
    def test_the_flag_list_matches_the_spec(self, tmp_path) -> None:
        argv = build_argv(Path("C:/chrome.exe"), tmp_path / "prof", ChromeConfig())
        assert argv[0] == str(Path("C:/chrome.exe"))
        assert argv[1] == "--remote-debugging-port=0"
        assert f"--user-data-dir={tmp_path / 'prof'}" in argv
        for flag in (
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-extensions",
            "--window-size=1280,900",
        ):
            assert flag in argv

    def test_the_port_is_never_hard_coded(self, tmp_path) -> None:
        """A fixed port collides with the user's own Chrome and buys nothing."""
        argv = build_argv(Path("C:/chrome.exe"), tmp_path, ChromeConfig())
        ports = [flag for flag in argv if flag.startswith("--remote-debugging-port")]
        assert ports == ["--remote-debugging-port=0"]

    def test_the_window_is_positioned_from_config(self, tmp_path) -> None:
        argv = build_argv(
            Path("C:/chrome.exe"), tmp_path, ChromeConfig(window_position=(-32000, -32000))
        )
        assert "--window-position=-32000,-32000" in argv

    def test_a_normal_argv_passes_the_prohibited_flag_check(self, tmp_path) -> None:
        assert_no_prohibited_flags(build_argv(Path("C:/c.exe"), tmp_path, ChromeConfig()))

    @pytest.mark.parametrize(
        "flag", ["--headless", "--headless=new", "--headless=old", "--headless-mode"]
    )
    def test_every_spelling_of_headless_is_refused(self, flag: str) -> None:
        """Headless is the fingerprint Meta blocks. Any variant defeats the
        entire acquisition strategy, so the check is on the prefix."""
        with pytest.raises(ChromeDefaultProfileError, match="headless"):
            assert_no_prohibited_flags(["chrome.exe", flag])


# --- Chrome 136+ default-profile refusal (PSM §5.2) --------------------------


class TestProfileDir:
    def test_a_dedicated_profile_dir_is_accepted(self, tmp_path) -> None:
        target = tmp_path / "mfp-profile"
        assert resolve_profile_dir(ChromeConfig(profile_dir=str(target))) == target

    def test_the_default_profile_is_refused_with_the_reason(self, monkeypatch, tmp_path) -> None:
        """Chrome 136+ ignores the debugging switches for the default profile,
        so the launch looks fine and every CDP call then times out. Refusing
        up front is the difference between a message and a mystery."""
        import mfp.adapters.instagram.chrome as chrome_module

        monkeypatch.setattr(chrome_module, "is_default_chrome_profile_dir", lambda _p: True)
        with pytest.raises(ChromeDefaultProfileError) as excinfo:
            resolve_profile_dir(ChromeConfig(profile_dir=str(tmp_path)))
        assert "136" in str(excinfo.value)

    def test_a_directory_inside_the_real_profile_is_refused_too(self, monkeypatch) -> None:
        """`...\\User Data\\Default` is what people reach for when told to name
        their profile, and the equality check above let it through (measured
        2026-08-16). It is not the Chrome 136 case -- it would launch fine, and
        build a nested profile inside the user's live browser data.
        """
        import mfp.doctor as doctor_module

        real = Path(r"C:\Users\x\AppData\Local\Google\Chrome\User Data")
        monkeypatch.setattr(doctor_module, "default_chrome_profile_dir", lambda: real)
        with pytest.raises(ChromeDefaultProfileError) as excinfo:
            resolve_profile_dir(ChromeConfig(profile_dir=str(real / "Default")))
        message = str(excinfo.value)
        assert "inside" in message and "136" not in message

    def test_the_predicates_do_not_overlap(self, monkeypatch) -> None:
        """Each says one thing. The directory itself is the 136 case; only what
        is under it is the nesting case."""
        import mfp.doctor as doctor_module

        real = Path(r"C:\Users\x\AppData\Local\Google\Chrome\User Data")
        monkeypatch.setattr(doctor_module, "default_chrome_profile_dir", lambda: real)
        assert doctor_module.is_default_chrome_profile_dir(real)
        assert not doctor_module.is_inside_default_chrome_profile_dir(real)
        assert doctor_module.is_inside_default_chrome_profile_dir(real / "Default")
        assert not doctor_module.is_inside_default_chrome_profile_dir(real.parent)


# --- port discovery (PSM §5.2) ------------------------------------------------


class TestPortDiscovery:
    def test_reads_the_port_from_the_first_line(self, tmp_path) -> None:
        (tmp_path / "DevToolsActivePort").write_text("51417\n/devtools/browser/abc\n")
        assert read_devtools_port(tmp_path) == 51417

    def test_waits_for_a_file_that_is_not_there_yet(self, tmp_path) -> None:
        """Chrome writes it after the listener is up, which is what makes
        polling correct rather than merely convenient."""
        path = tmp_path / "DevToolsActivePort"
        now = [0.0]
        writes = [0]

        def sleep(seconds: float) -> None:
            now[0] += seconds
            writes[0] += 1
            if writes[0] == 3:
                path.write_text("9222\n/devtools/browser/x\n")

        assert read_devtools_port(tmp_path, clock=lambda: now[0], sleep=sleep) == 9222

    def test_a_half_written_file_is_retried_not_crashed(self, tmp_path) -> None:
        path = tmp_path / "DevToolsActivePort"
        path.write_text("")
        now = [0.0]

        def sleep(seconds: float) -> None:
            now[0] += seconds
            path.write_text("7000\n")

        assert read_devtools_port(tmp_path, clock=lambda: now[0], sleep=sleep) == 7000

    def test_gives_up_with_cdp_timeout_and_a_usable_hint(self, tmp_path) -> None:
        now = [0.0]

        def sleep(seconds: float) -> None:
            now[0] += seconds

        with pytest.raises(CdpTimeoutError) as excinfo:
            read_devtools_port(tmp_path, timeout_s=1.0, clock=lambda: now[0], sleep=sleep)
        assert "already running" in str(excinfo.value)


# --- orphan reaping (PSM §5.2 lifecycle, M2 acceptance) ----------------------


class TestOrphanReaping:
    def test_records_and_clears_the_pid(self, tmp_path) -> None:
        pid_path = tmp_path / PID_FILE_NAME
        write_pid(pid_path, 1234)
        assert pid_path.read_text() == "1234"

        killed: list[int] = []
        assert reap_orphan(pid_path, killer=killed.append) == 1234
        assert killed == [1234]
        assert not pid_path.exists()

    def test_no_pid_file_means_nothing_to_reap(self, tmp_path) -> None:
        assert reap_orphan(tmp_path / PID_FILE_NAME) is None

    def test_a_dead_pid_clears_the_file_instead_of_retrying_forever(self, tmp_path) -> None:
        """The recorded PID may have been reused or already gone -- failing to
        kill is the EXPECTED case, and the file must not survive it."""
        pid_path = tmp_path / PID_FILE_NAME
        write_pid(pid_path, 999_999)

        def killer(_pid: int) -> None:
            raise ProcessLookupError

        assert reap_orphan(pid_path, killer=killer) is None
        assert not pid_path.exists()

    def test_a_corrupt_pid_file_is_ignored(self, tmp_path) -> None:
        pid_path = tmp_path / PID_FILE_NAME
        pid_path.write_text("not-a-pid")
        assert reap_orphan(pid_path) is None


class TestTerminate:
    def test_asks_politely_first(self) -> None:
        process = FakeProcess()
        terminate(process)
        assert process.terminated and not process.killed

    def test_insists_when_the_process_ignores_terminate(self) -> None:
        process = FakeProcess()
        process.wait_raises = True
        terminate(process)
        assert process.killed

    def test_does_nothing_to_a_process_that_already_exited(self) -> None:
        process = FakeProcess()
        process._returncode = 0
        terminate(process)
        assert not process.terminated and not process.killed


# --- CDP session (PSM §5.3) --------------------------------------------------


class TestFetchHtml:
    def test_walks_the_documented_step_sequence(self, tmp_path) -> None:
        connection = FakeConnection()
        html = make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")

        assert html == "<html>ok</html>"
        assert [method for method, _, _ in connection.sent] == [
            "Target.createTarget",
            "Target.attachToTarget",
            "Page.enable",
            "Page.navigate",
            "Runtime.evaluate",
            "Target.closeTarget",
        ]

    def test_a_settle_script_runs_between_load_and_the_read_and_is_awaited(
        self, tmp_path
    ) -> None:
        """X renders client-side, so `load` fires before the posts exist."""
        connection = FakeConnection()
        read = make_session(tmp_path, connection).read_page(
            "https://x.com/a/status/1", settle_js="(async()=>'done')()"
        )

        assert read.html == "<html>ok</html>" and read.settle_result == "<html>ok</html>"
        assert [method for method, _, _ in connection.sent] == [
            "Target.createTarget",
            "Target.attachToTarget",
            "Page.enable",
            "Page.navigate",
            "Runtime.evaluate",  # the settle script
            "Runtime.evaluate",  # the read
            "Target.closeTarget",
        ]
        script = connection.sent[4][1]
        assert script["expression"] == "(async()=>'done')()" and script["awaitPromise"] is True

    def test_without_a_settle_script_nothing_extra_is_sent(self, tmp_path) -> None:
        connection = FakeConnection()
        read = make_session(tmp_path, connection).read_page("https://example.com/p/X/")
        assert read.settle_result is None
        assert [method for method, _, _ in connection.sent].count("Runtime.evaluate") == 1

    def test_waits_for_load_and_nothing_more(self, tmp_path) -> None:
        """Spike-01 measured the payload present in the script tags at load,
        with zero <video> elements. Waiting for network idle would cost
        seconds per post and buy nothing."""
        connection = FakeConnection()
        make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")
        assert connection.waited == ["Page.loadEventFired"]

    def test_the_target_is_closed_even_when_evaluation_fails(self, tmp_path) -> None:
        """A tab per post, left open across a batch, is how a browser ends up
        holding a hundred pages of a rate-limited site."""
        connection = FakeConnection({"Runtime.evaluate": RuntimeError("boom")})
        with pytest.raises(RuntimeError):
            make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")
        assert ("Target.closeTarget", {"targetId": "T1"}, None) in connection.sent

    def test_a_page_load_timeout_becomes_cdp_timeout(self, tmp_path) -> None:
        """§5.3: a timeout maps to `cdp_timeout` so the strategy chain can
        fall through to the next strategy rather than aborting the run."""
        connection = FakeConnection()
        connection.wait_raises = TimeoutError("no load event")
        with pytest.raises(CdpTimeoutError, match="finish loading"):
            make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")

    def test_a_command_timeout_becomes_cdp_timeout(self, tmp_path) -> None:
        connection = FakeConnection({"Page.navigate": TimeoutError("stalled")})
        with pytest.raises(CdpTimeoutError, match="Page.navigate"):
            make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")

    def test_a_page_side_exception_is_not_returned_as_html(self, tmp_path) -> None:
        """CDP reports an evaluation exception as a NORMAL reply. Read
        unchecked, this returns None and the extractor then reports a
        structure change on a page that loaded perfectly well."""
        connection = FakeConnection(
            {"Runtime.evaluate": {"exceptionDetails": {"text": "ReferenceError"}}}
        )
        with pytest.raises(CdpTimeoutError, match="evaluation failed"):
            make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")

    def test_a_non_string_evaluation_result_is_refused(self, tmp_path) -> None:
        connection = FakeConnection({"Runtime.evaluate": {"result": {"value": None}}})
        with pytest.raises(CdpTimeoutError, match="expected a string"):
            make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")

    def test_a_missing_target_id_is_refused(self, tmp_path) -> None:
        connection = FakeConnection({"Target.createTarget": {}})
        with pytest.raises(CdpTimeoutError, match="no targetId"):
            make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")

    def test_a_missing_session_id_is_refused(self, tmp_path) -> None:
        connection = FakeConnection({"Target.attachToTarget": {}})
        with pytest.raises(CdpTimeoutError, match="no sessionId"):
            make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")

    def test_every_page_command_is_scoped_to_the_attached_session(self, tmp_path) -> None:
        connection = FakeConnection()
        make_session(tmp_path, connection).fetch_html("https://example.com/p/X/")
        scoped = {
            method: session
            for method, _, session in connection.sent
            if method in {"Page.enable", "Page.navigate", "Runtime.evaluate"}
        }
        assert set(scoped.values()) == {"S1"}


class TestWebsocketUrl:
    def test_reads_the_browser_websocket_url(self) -> None:
        payload = '{"webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/browser/x"}'
        assert browser_websocket_url(9222, http_get=lambda _u: payload).endswith("/x")

    def test_asks_the_right_endpoint(self) -> None:
        seen: list[str] = []

        def http_get(url: str) -> str:
            seen.append(url)
            return '{"webSocketDebuggerUrl": "ws://x"}'

        browser_websocket_url(51417, http_get=http_get)
        assert seen == ["http://127.0.0.1:51417/json/version"]

    def test_a_reply_without_the_url_is_a_cdp_timeout_not_a_key_error(self) -> None:
        with pytest.raises(CdpTimeoutError, match="webSocketDebuggerUrl"):
            browser_websocket_url(9222, http_get=lambda _u: "{}")

    def test_a_non_json_reply_is_a_cdp_timeout(self) -> None:
        with pytest.raises(CdpTimeoutError):
            browser_websocket_url(9222, http_get=lambda _u: "<html>proxy error</html>")


# --- lifecycle (M2 acceptance: zero orphan processes) ------------------------


class TestChromeSessionLifecycle:
    @pytest.fixture
    def wired(self, tmp_path, monkeypatch):
        """A launchable Chrome whose LAUNCHER writes the port file.

        Deliberately not pre-written by the fixture. A real Chrome writes
        `DevToolsActivePort` after its listener is up, and having the double do
        the same is what lets these tests tell a fresh port file from a stale
        one -- the distinction the second-run defect turned on (2026-08-16).
        """
        import mfp.adapters.instagram.chrome as chrome_module

        executable = tmp_path / "chrome.exe"
        executable.write_text("")
        profile = tmp_path / "prof"
        profile.mkdir()
        monkeypatch.setattr(chrome_module, "find_chrome_executable", lambda _c: executable)
        monkeypatch.setattr(chrome_module, "is_default_chrome_profile_dir", lambda _p: False)
        port_file = profile / "DevToolsActivePort"

        def launcher_for(process, *, port: int = 51417, write_port: bool = True):
            def launch(_argv):
                if write_port:
                    port_file.write_text(f"{port}\n/devtools/browser/x\n")
                return process
            return launch

        return {
            "chrome": ChromeConfig(profile_dir=str(profile)),
            "state_dir": tmp_path / "state",
            "http_get": lambda url: '{"webSocketDebuggerUrl": "ws://%s/x"}' % url.split("//")[1].split("/")[0],
            "port_file": port_file,
            "launcher_for": launcher_for,
        }

    def test_yields_a_working_session_and_cleans_up_after(self, wired) -> None:
        process = FakeProcess()
        connection = FakeConnection()
        with chrome_session(
            wired["chrome"],
            state_dir=wired["state_dir"],
            launcher=wired["launcher_for"](process),
            connector=lambda _url: connection,
            http_get=wired["http_get"],
        ) as session:
            assert session.port == 51417
            assert session.fetch_html("https://example.com/p/X/") == "<html>ok</html>"
            assert (wired["state_dir"] / PID_FILE_NAME).exists()

        assert process.terminated
        assert connection.closed
        assert not (wired["state_dir"] / PID_FILE_NAME).exists()

    def test_the_browser_dies_even_when_the_body_raises(self, wired) -> None:
        """The whole reason the `finally` exists: M2's acceptance is zero
        orphan Chrome processes after a run, including a failed one."""
        process = FakeProcess()
        with pytest.raises(ValueError):
            with chrome_session(
                wired["chrome"],
                state_dir=wired["state_dir"],
                launcher=wired["launcher_for"](process),
                connector=lambda _url: FakeConnection(),
                http_get=wired["http_get"],
            ):
                raise ValueError("adapter blew up")
        assert process.terminated

    def test_the_browser_dies_when_the_connect_itself_fails(self, wired) -> None:
        """The gap between launch and connect is where an orphan is easiest
        to leave behind, because no session object exists yet to close."""
        process = FakeProcess()

        def connector(_url: str):
            raise OSError("connection refused")

        with pytest.raises(OSError):
            with chrome_session(
                wired["chrome"],
                state_dir=wired["state_dir"],
                launcher=wired["launcher_for"](process),
                connector=connector,
                http_get=wired["http_get"],
            ):
                pass
        assert process.terminated
        assert not (wired["state_dir"] / PID_FILE_NAME).exists()

    def test_the_browser_dies_when_the_port_never_appears(self, wired) -> None:
        process = FakeProcess()
        now = [0.0]
        with pytest.raises(CdpTimeoutError):
            with chrome_session(
                wired["chrome"],
                state_dir=wired["state_dir"],
                launcher=wired["launcher_for"](process, write_port=False),
                connector=lambda _url: FakeConnection(),
                http_get=wired["http_get"],
                clock=lambda: now[0],
                sleep=lambda s: now.__setitem__(0, now[0] + s),
                port_timeout_s=1.0,
            ):
                pass
        assert process.terminated

    # --- the second-run defect (2026-08-16) ----------------------------------

    def test_a_stale_port_file_is_deleted_before_the_launch(self, wired) -> None:
        """Ordering is the whole fix. Deleting it after the launch would race
        the browser writing it."""
        seen: list[bool] = []

        def launcher(_argv):
            seen.append(wired["port_file"].exists())
            wired["port_file"].write_text("51417\n/devtools/browser/x\n")
            return FakeProcess()

        wired["port_file"].write_text("59468\n/devtools/browser/dead\n")
        with chrome_session(
            wired["chrome"],
            state_dir=wired["state_dir"],
            launcher=launcher,
            connector=lambda _url: FakeConnection(),
            http_get=wired["http_get"],
        ):
            pass
        assert seen == [False]

    def test_a_port_left_by_a_dead_browser_is_not_connected_to(self, wired) -> None:
        """The reported failure, reproduced: run 1 leaves the file behind (we
        kill Chrome, so it never cleans up), run 2 reads it on its first poll
        and dials a port nothing is listening on -- `[WinError 10061]` naming
        the PREVIOUS run's port. Every second capture failed."""
        wired["port_file"].write_text("59468\n/devtools/browser/dead\n")
        dialled: list[str] = []

        with chrome_session(
            wired["chrome"],
            state_dir=wired["state_dir"],
            launcher=wired["launcher_for"](FakeProcess(), port=51417),
            connector=lambda url: dialled.append(url) or FakeConnection(),
            http_get=wired["http_get"],
        ) as session:
            assert session.port == 51417
        assert dialled == ["ws://127.0.0.1:51417/x"]

    def test_an_orphan_from_a_previous_run_is_reaped_before_launching(self, wired) -> None:
        state_dir = wired["state_dir"]
        state_dir.mkdir(parents=True, exist_ok=True)
        write_pid(state_dir / PID_FILE_NAME, 777)
        killed: list[int] = []

        import mfp.adapters.instagram.chrome as chrome_module

        original = chrome_module._default_killer
        chrome_module._default_killer = killed.append
        try:
            with chrome_session(
                wired["chrome"],
                state_dir=state_dir,
                launcher=wired["launcher_for"](FakeProcess()),
                connector=lambda _url: FakeConnection(),
                http_get=wired["http_get"],
            ):
                pass
        finally:
            chrome_module._default_killer = original
        assert killed == [777]

    def test_nothing_launches_when_chrome_is_not_installed(self, wired, monkeypatch) -> None:
        import mfp.adapters.instagram.chrome as chrome_module

        monkeypatch.setattr(chrome_module, "find_chrome_executable", lambda _c: None)
        launched: list[list[str]] = []
        with pytest.raises(DependencyMissingError):
            with chrome_session(
                wired["chrome"],
                state_dir=wired["state_dir"],
                launcher=lambda argv: launched.append(argv) or FakeProcess(),
                connector=lambda _url: FakeConnection(),
                http_get=wired["http_get"],
            ):
                pass
        assert launched == []

    def test_nothing_launches_against_the_default_profile(self, wired, monkeypatch) -> None:
        import mfp.adapters.instagram.chrome as chrome_module

        monkeypatch.setattr(chrome_module, "is_default_chrome_profile_dir", lambda _p: True)
        launched: list[list[str]] = []
        with pytest.raises(ChromeDefaultProfileError):
            with chrome_session(
                wired["chrome"],
                state_dir=wired["state_dir"],
                launcher=lambda argv: launched.append(argv) or FakeProcess(),
                connector=lambda _url: FakeConnection(),
                http_get=wired["http_get"],
            ):
                pass
        assert launched == []


# --- best-effort paths: these must never turn into the visible failure -------


class TestNeverCrashesOnCleanup:
    def test_an_unwritable_pid_path_does_not_stop_the_run(self, tmp_path) -> None:
        """Failing to RECORD the pid is not a reason to refuse to launch."""
        blocker = tmp_path / "blocker"
        blocker.write_text("")  # a file where a directory is needed
        write_pid(blocker / "sub" / PID_FILE_NAME, 1)  # must not raise

    def test_an_undeletable_pid_file_does_not_stop_cleanup(self, tmp_path, monkeypatch) -> None:
        path = tmp_path / PID_FILE_NAME
        path.write_text("1")

        def boom(*_a, **_k):
            raise OSError("locked")

        monkeypatch.setattr(Path, "unlink", boom)
        from mfp.adapters.instagram.chrome import clear_pid

        clear_pid(path)  # must not raise

    def test_an_undeletable_port_file_does_not_stop_the_launch(self, tmp_path, monkeypatch) -> None:
        """A locked `DevToolsActivePort` means a live Chrome owns the profile.
        Refusing to start would be worse than the port poll timing out, which
        already says exactly that."""
        from mfp.adapters.instagram.chrome import clear_devtools_port

        (tmp_path / "DevToolsActivePort").write_text("1234\n")

        def boom(*_a, **_k):
            raise OSError("locked by another process")

        monkeypatch.setattr(Path, "unlink", boom)
        clear_devtools_port(tmp_path)  # must not raise

    def test_a_process_that_cannot_be_killed_is_given_up_on(self) -> None:
        class Stubborn(FakeProcess):
            def terminate(self) -> None:
                raise OSError("access denied")

            def kill(self) -> None:
                raise OSError("access denied")

        terminate(Stubborn())  # must not raise

    def test_a_failing_close_target_does_not_mask_the_html(self, tmp_path) -> None:
        connection = FakeConnection({"Target.closeTarget": RuntimeError("gone")})
        assert make_session(tmp_path, connection).fetch_html("https://x/p/A/") == "<html>ok</html>"

    def test_a_failing_connection_close_still_terminates_the_browser(self, tmp_path) -> None:
        class BadClose(FakeConnection):
            def close(self) -> None:
                raise OSError("socket already gone")

        process = FakeProcess()
        make_session(tmp_path, BadClose(), process).close()
        assert process.terminated

    def test_a_cdp_timeout_from_the_transport_is_passed_through_unchanged(self, tmp_path) -> None:
        """It already carries the right errorCode; re-wrapping would lose the
        transport's own message."""
        original = CdpTimeoutError("websocket read timed out")
        connection = FakeConnection({"Page.navigate": original})
        with pytest.raises(CdpTimeoutError) as excinfo:
            make_session(tmp_path, connection).fetch_html("https://x/p/A/")
        assert excinfo.value is original

    def test_a_cdp_timeout_while_waiting_for_load_is_passed_through(self, tmp_path) -> None:
        original = CdpTimeoutError("event wait aborted")
        connection = FakeConnection()
        connection.wait_raises = original
        with pytest.raises(CdpTimeoutError) as excinfo:
            make_session(tmp_path, connection).fetch_html("https://x/p/A/")
        assert excinfo.value is original

    def test_the_default_killer_sends_a_signal_to_the_named_pid(self, monkeypatch) -> None:
        import mfp.adapters.instagram.chrome as chrome_module

        seen: list[tuple[int, int]] = []
        monkeypatch.setattr(chrome_module.os, "kill", lambda pid, sig: seen.append((pid, sig)))
        chrome_module._default_killer(4242)
        assert seen == [(4242, chrome_module.signal.SIGTERM)]
