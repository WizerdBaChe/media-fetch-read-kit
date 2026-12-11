"""Tests for `mfp.capture` and `mfp.cdp` (M2).

The browser is faked; what is being checked is the batch behaviour that
decides whether a capture session is worth anything: one browser for the
whole run, a failure on one URL not costing the other eight, provenance
written beside every fixture, and — most importantly — a fixture that
extracted nothing being *named* rather than averaged into a success rate.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mfp.capture import CaptureResult, capture_urls, fixture_name, summarize
from mfp.adapters.instagram.cdp import WebsocketCdpConnection
from mfp.config import AppConfig, ChromeConfig
from mfp.errors import CdpTimeoutError
from tests.unit.test_chrome import FakeConnection, FakeProcess

IG = "https://www.instagram.com/p/DemoPostA01/"
IG2 = "https://www.instagram.com/reel/DemoPostB02/"
CDN = "https://scontent-lax3-1.cdninstagram.com"
SIG = "oh=00_AYA&oe=6A7D6456&_nc_cat=110"


def page_with_media(count: int = 2) -> str:
    payload = {
        "data": {
            "carousel_media": [
                {
                    "media_type": 1,
                    "image_versions2": {
                        "candidates": [{"url": f"{CDN}/i{i}.jpg?{SIG}", "width": 1440}]
                    },
                }
                for i in range(count)
            ]
        }
    }
    return f"<html><script>{json.dumps(payload)}</script></html>"


class ScriptedConnection(FakeConnection):
    """Returns a different page per navigation, or raises for a named URL."""

    def __init__(self, pages: dict[str, str | Exception]) -> None:
        super().__init__()
        self.pages = pages
        self.current: str | None = None

    def send(self, method, params=None, session_id=None, timeout=10.0):
        if method == "Page.navigate":
            self.current = (params or {}).get("url")
        if method == "Runtime.evaluate":
            page = self.pages.get(self.current or "", "<html></html>")
            if isinstance(page, Exception):
                raise page
            return {"result": {"value": page}}
        return super().send(method, params, session_id, timeout)


@pytest.fixture
def wired(tmp_path, monkeypatch):
    import mfp.adapters.instagram.chrome as chrome_module

    executable = tmp_path / "chrome.exe"
    executable.write_text("")
    profile = tmp_path / "prof"
    profile.mkdir()
    monkeypatch.setattr(chrome_module, "find_chrome_executable", lambda _c: executable)
    monkeypatch.setattr(chrome_module, "is_default_chrome_profile_dir", lambda _p: False)
    return {
        "config": AppConfig(chrome=ChromeConfig(profile_dir=str(profile))),
        "state_dir": tmp_path / "state",
        "fixture_root": tmp_path / "fixtures",
        "http_get": lambda _u: '{"webSocketDebuggerUrl": "ws://127.0.0.1:51417/x"}',
        # The launch writes it, as a real Chrome does. The session now deletes
        # any leftover before launching, so a fixture-written one would never
        # be seen (2026-08-16: that leftover was the second-run failure).
        "port_file": profile / "DevToolsActivePort",
    }


def run_capture(wired, pages, launches=None, **kwargs):
    connection = ScriptedConnection(pages)
    launched = launches if launches is not None else []

    def launcher(argv):
        launched.append(argv)
        wired["port_file"].write_text("51417\n/devtools/browser/x\n")
        return FakeProcess()

    return capture_urls(
        list(pages),
        wired["config"],
        fixture_root=wired["fixture_root"],
        state_dir=wired["state_dir"],
        connector=lambda _url: connection,
        http_get=wired["http_get"],
        launcher=launcher,
        **kwargs,
    )


class TestFixtureName:
    def test_uses_the_shortcode(self) -> None:
        assert fixture_name(IG).startswith("DemoPostA01-")

    def test_handles_reels_threads_and_share_links(self) -> None:
        assert fixture_name(IG2).startswith("DemoPostB02-")
        assert fixture_name("https://www.threads.com/@a/post/DQabc").startswith("DQabc-")
        assert fixture_name("https://www.threads.com/share/AB12/").startswith("AB12-")

    def test_the_digest_keeps_two_platforms_from_colliding(self) -> None:
        """Shortcode alphabets overlap across platforms, and a collision here
        silently overwrites the other platform's fixture."""
        a = fixture_name("https://www.instagram.com/p/SAME/")
        b = fixture_name("https://www.threads.com/post/SAME/")
        assert a != b and a.split("-")[0] == b.split("-")[0]

    def test_a_url_with_no_shortcode_still_produces_a_name(self) -> None:
        assert fixture_name("https://example.com/").startswith("page-")


class TestCapture:
    def test_writes_the_html_and_its_provenance(self, wired) -> None:
        results = run_capture(wired, {IG: page_with_media(3)})
        assert len(results) == 1
        result = results[0]

        assert result.ok and result.item_count == 3
        assert result.html_path is not None and result.html_path.read_text(encoding="utf-8")

        meta = json.loads(result.meta_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
        assert meta["url"] == IG
        assert meta["itemCount"] == 3
        assert meta["kinds"] == ["image", "image"] + ["image"]

    def test_one_browser_serves_the_whole_batch(self, wired) -> None:
        """Launching per URL would multiply the 4-6s startup measured in
        spike-02 §1 by the number of posts, for nothing."""
        launches: list[list[str]] = []
        run_capture(
            wired,
            {IG: page_with_media(), IG2: page_with_media(), "https://x/p/C/": page_with_media()},
            launches=launches,
        )
        assert len(launches) == 1

    def test_a_failure_on_one_url_does_not_abandon_the_rest(self, wired) -> None:
        """Eight fixtures and a named failure beats nothing and a traceback."""
        results = run_capture(
            wired,
            {
                IG: page_with_media(),
                IG2: CdpTimeoutError("page never loaded"),
                "https://x/p/C/": page_with_media(),
            },
        )
        assert [r.ok for r in results] == [True, False, True]
        assert "page never loaded" in (results[1].error or "")

    def test_a_page_that_extracted_nothing_is_recorded_as_zero_not_dropped(self, wired) -> None:
        """The zero is the whole reason to run the extractor at capture time:
        a fixture nobody checked is a fixture nobody can trust.

        The raw page is still written, because it is the only thing that can
        explain the zero -- but no committed fixture is produced from it. An
        empty fixture would pass forever while testing nothing.
        """
        results = run_capture(wired, {IG: "<html><body>no payload</body></html>"})
        assert results[0].ok
        assert results[0].item_count == 0
        assert results[0].html_path is None
        raw = wired["fixture_root"] / "_raw" / "instagram" / f"{results[0].name}.html"
        assert raw.is_file()

    def test_the_committed_copy_is_redacted_and_the_raw_one_is_not(self, wired) -> None:
        """Q3: the raw page is somebody's post, so only the scrubbed copy goes
        where git can see it."""
        page = page_with_media().replace(
            '"media_type": 1', '"username": "real_person", "media_type": 1', 1
        )
        results = run_capture(wired, {IG: page})
        committed = results[0].html_path.read_text(encoding="utf-8")  # type: ignore[union-attr]
        raw = (wired["fixture_root"] / "_raw" / "instagram" / f"{results[0].name}.html").read_text(
            encoding="utf-8"
        )

        assert "real_person" in raw
        assert "real_person" not in committed
        assert results[0].redaction_ok

    def test_the_meta_records_that_the_redaction_was_checked(self, wired) -> None:
        results = run_capture(wired, {IG: page_with_media(3)})
        meta = json.loads(results[0].meta_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
        assert meta["redaction"]["committed"] is True
        assert meta["redaction"]["itemsBeforeAfter"] == [3, 3]
        assert meta["redaction"]["urlsRewritten"] > 0

    def test_the_meta_records_the_leak_count_not_just_the_shape(self, wired) -> None:
        """`secretsLeaked` is the half of the check that decides whether the
        file may be in git. It was absent from this meta while the two
        committed fixtures carried it from a one-off audit -- so a re-capture
        would have quietly dropped the evidence and nothing would have gone
        red (2026-08-16)."""
        results = run_capture(wired, {IG: page_with_media(3)})
        meta = json.loads(results[0].meta_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
        assert meta["redaction"]["secretsLeaked"] == 0

    def test_a_second_capture_run_against_the_same_profile_still_works(self, wired) -> None:
        """Measured on the real thing (2026-08-16): run 1 succeeded, run 2 died
        with `[WinError 10061]` on the port run 1 had used. Chrome's
        `DevToolsActivePort` outlives a killed browser, and port discovery
        cannot tell a stale file from a fresh one.

        At the batch level rather than only in `chrome_session`, because this
        is the shape the user hit: two `mfp capture` invocations in a row."""
        first = run_capture(wired, {IG: page_with_media(2)})
        assert wired["port_file"].exists(), "the browser wrote it and nothing cleaned it up"
        second = run_capture(wired, {IG2: page_with_media(3)})
        assert [r.ok for r in first] == [True]
        assert [r.ok for r in second] == [True]
        assert second[0].item_count == 3

    def test_a_login_wall_is_recorded_in_the_meta(self, wired) -> None:
        """D-2 says never log in, so a login wall is the signal that the
        logged-out path has stopped working -- it has to be visible."""
        page = '<html><form action="/accounts/login"><input name="password"></form></html>'
        results = run_capture(wired, {IG: page})
        meta = json.loads(results[0].meta_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
        assert meta["hasLoginForm"] is True

    def test_fixtures_land_under_the_platform_directory(self, wired) -> None:
        run_capture(wired, {IG: page_with_media()}, platform="threads")
        assert list((wired["fixture_root"] / "threads").glob("*.html"))

    def test_progress_is_reported_per_url(self, wired) -> None:
        seen: list[str] = []
        run_capture(
            wired, {IG: page_with_media(), IG2: page_with_media()}, on_progress=seen.append
        )
        assert len(seen) == 2 and "1/2" in seen[0]


class TestSummary:
    def test_names_the_empty_captures_instead_of_averaging_them_away(self) -> None:
        report = summarize(
            [
                CaptureResult(url=IG, name="A", html_path=Path("a"), meta_path=Path("m"),
                              item_count=3, variant_count=9),
                CaptureResult(url=IG2, name="B", html_path=Path("b"), meta_path=Path("m"),
                              html_length=500, item_count=0),
                CaptureResult(url="c", name="C", html_path=None, meta_path=None, error="boom"),
            ]
        )
        assert "EMPTY B" in report
        assert "investigate" in report
        assert "FAIL  C" in report
        assert "captured 2/3; 1 yielded no media" in report


class TestCdpFraming:
    """`mfp.cdp` without a socket: the framing rules only."""

    class FakeSocket:
        def __init__(self, frames: list[dict]) -> None:
            self.sent: list[dict] = []
            self.frames = frames
            self.closed = False

        def send(self, raw: str) -> None:
            self.sent.append(json.loads(raw))

        def recv(self, timeout: float | None = None) -> str:
            if not self.frames:
                raise TimeoutError("no more frames")
            return json.dumps(self.frames.pop(0))

        def close(self) -> None:
            self.closed = True

    def make(self, frames: list[dict]) -> WebsocketCdpConnection:
        connection = WebsocketCdpConnection.__new__(WebsocketCdpConnection)
        from itertools import count

        connection._socket = self.FakeSocket(frames)  # type: ignore[attr-defined]
        connection._ids = count(1)  # type: ignore[attr-defined]
        connection._pending_events = []  # type: ignore[attr-defined]
        return connection

    def test_matches_a_reply_to_its_own_request_id(self) -> None:
        connection = self.make([{"id": 1, "result": {"targetId": "T1"}}])
        assert connection.send("Target.createTarget") == {"targetId": "T1"}

    def test_an_event_arriving_mid_command_is_buffered_not_dropped(self) -> None:
        """`Page.loadEventFired` usually arrives exactly here. Dropping it
        would make the load wait time out on a page that loaded fine."""
        connection = self.make(
            [
                {"method": "Page.loadEventFired", "params": {"timestamp": 1}},
                {"id": 1, "result": {"ok": True}},
            ]
        )
        assert connection.send("Page.navigate") == {"ok": True}
        assert connection.wait_for_event("Page.loadEventFired") == {"timestamp": 1}

    def test_a_cdp_error_reply_is_raised_not_returned(self) -> None:
        connection = self.make([{"id": 1, "error": {"message": "No target with given id"}}])
        with pytest.raises(CdpTimeoutError, match="No target"):
            connection.send("Target.attachToTarget")

    def test_a_silent_socket_becomes_cdp_timeout(self) -> None:
        connection = self.make([])
        with pytest.raises(CdpTimeoutError, match="timed out waiting for"):
            connection.send("Page.enable")

    def test_an_unreadable_frame_becomes_cdp_timeout(self) -> None:
        connection = self.make([])
        connection._socket.recv = lambda timeout=None: "<html>not json</html>"  # type: ignore[attr-defined]
        with pytest.raises(CdpTimeoutError, match="unreadable frame"):
            connection.send("Page.enable")

    def test_the_session_id_is_carried_on_page_scoped_commands(self) -> None:
        connection = self.make([{"id": 1, "result": {}}])
        connection.send("Page.enable", session_id="S1")
        assert connection._socket.sent[0]["sessionId"] == "S1"  # type: ignore[attr-defined]

    def test_an_event_arriving_after_the_command_is_waited_for_live(self) -> None:
        connection = self.make(
            [
                {"id": 1, "result": {}},
                {"method": "Runtime.consoleAPICalled", "params": {}},
                {"method": "Page.loadEventFired", "params": {"timestamp": 9}},
            ]
        )
        connection.send("Page.navigate")
        assert connection.wait_for_event("Page.loadEventFired") == {"timestamp": 9}

    def test_waiting_for_an_event_that_never_comes_is_a_cdp_timeout(self) -> None:
        connection = self.make([])
        with pytest.raises(CdpTimeoutError, match="Page.loadEventFired"):
            connection.wait_for_event("Page.loadEventFired")

    def test_a_non_object_frame_is_refused(self) -> None:
        connection = self.make([])
        connection._socket.recv = lambda timeout=None: "[1,2,3]"  # type: ignore[attr-defined]
        with pytest.raises(CdpTimeoutError, match="expected an object"):
            connection.send("Page.enable")

    def test_a_dropped_socket_becomes_cdp_timeout_not_a_raw_ws_error(self) -> None:
        connection = self.make([])

        def dropped(timeout=None):
            raise OSError("connection reset")

        connection._socket.recv = dropped  # type: ignore[attr-defined]
        with pytest.raises(CdpTimeoutError, match="connection lost"):
            connection.send("Page.enable")

    def test_close_is_forgiving_of_an_already_dead_socket(self) -> None:
        connection = self.make([])

        def boom() -> None:
            raise OSError("already closed")

        connection._socket.close = boom  # type: ignore[attr-defined]
        connection.close()  # must not raise


class _FakeClient:
    """Stands in for the client `download.new_http_client` builds; `http_get`
    goes through that seam since 2026-12-11 (P-99), not `httpx.get`."""

    def __init__(self, get) -> None:
        self._get = get

    def __enter__(self) -> "_FakeClient":
        return self

    def __exit__(self, *_exc) -> None:
        return None

    def get(self, url):
        return self._get(url)


class TestHttpGet:
    def test_returns_the_body(self, monkeypatch) -> None:
        import mfp.adapters.instagram.cdp as cdp

        class Response:
            text = '{"webSocketDebuggerUrl": "ws://x"}'

            def raise_for_status(self) -> None:
                return None

        seen: dict = {}

        def build(**kwargs):
            seen.update(kwargs)
            return _FakeClient(lambda url: Response())

        monkeypatch.setattr("mfp.download.new_http_client", build)
        assert "ws://x" in cdp.http_get("http://127.0.0.1:9222/json/version")
        # a wedged Chrome must not hang the capture: the short timeout is part of the contract
        assert seen == {"timeout": cdp.HTTP_TIMEOUT_S}

    def test_an_unreachable_chrome_becomes_cdp_timeout(self, monkeypatch) -> None:
        """Not a bare httpx error: the caller's whole error taxonomy is
        errorCode-based, and `cdp_timeout` is the row that means this."""
        import mfp.adapters.instagram.cdp as cdp

        def boom(url):
            raise cdp.httpx.ConnectError("refused")

        monkeypatch.setattr("mfp.download.new_http_client", lambda **_k: _FakeClient(boom))
        with pytest.raises(CdpTimeoutError, match="could not reach Chrome"):
            cdp.http_get("http://127.0.0.1:9222/json/version")

    def test_a_failed_open_becomes_cdp_timeout(self, monkeypatch) -> None:
        import mfp.adapters.instagram.cdp as cdp

        def boom(*_a, **_k):
            raise OSError("connection refused")

        monkeypatch.setattr(cdp, "ws_connect", boom)
        with pytest.raises(CdpTimeoutError, match="could not open a CDP session"):
            cdp.WebsocketCdpConnection("ws://127.0.0.1:9222/x")


class TestCaptureCli:
    def _run(self, monkeypatch, tmp_path, results):
        import mfp.cli as cli

        monkeypatch.setattr("mfp.capture.capture_urls", lambda *a, **k: results)
        monkeypatch.setattr("mfp.adapters.instagram.cdp.connect", lambda _u: None)
        monkeypatch.setattr("mfp.adapters.instagram.cdp.http_get", lambda _u: "{}")
        monkeypatch.setattr("mfp.serve.default_queue_path", lambda: tmp_path / "queue.json")
        return cli.main(["capture", IG, "--fixture-root", str(tmp_path)])

    def test_exits_zero_when_something_usable_was_captured(self, monkeypatch, tmp_path) -> None:
        good = CaptureResult(url=IG, name="A", html_path=Path("a"), meta_path=Path("m"),
                             item_count=2, variant_count=4)
        assert self._run(monkeypatch, tmp_path, [good]) == 0

    def test_exits_non_zero_when_every_capture_was_empty(self, monkeypatch, tmp_path) -> None:
        """A scripted capture must not look successful while having produced
        no fixture worth committing."""
        empty = CaptureResult(url=IG, name="A", html_path=Path("a"), meta_path=Path("m"),
                              item_count=0)
        assert self._run(monkeypatch, tmp_path, [empty]) == 5

    def test_exits_non_zero_when_every_capture_failed(self, monkeypatch, tmp_path) -> None:
        failed = CaptureResult(url=IG, name="A", html_path=None, meta_path=None, error="boom")
        assert self._run(monkeypatch, tmp_path, [failed]) == 5

    def test_json_mode_writes_machine_readable_rows_to_stdout(
        self, monkeypatch, tmp_path, capsys
    ) -> None:
        import mfp.cli as cli

        good = CaptureResult(url=IG, name="A", html_path=Path("a"), meta_path=Path("m"),
                             item_count=2, variant_count=4)
        monkeypatch.setattr("mfp.capture.capture_urls", lambda *a, **k: [good])
        monkeypatch.setattr("mfp.adapters.instagram.cdp.connect", lambda _u: None)
        monkeypatch.setattr("mfp.adapters.instagram.cdp.http_get", lambda _u: "{}")
        monkeypatch.setattr("mfp.serve.default_queue_path", lambda: tmp_path / "queue.json")

        cli.main(["capture", IG, "--json", "--fixture-root", str(tmp_path)])
        rows = json.loads(capsys.readouterr().out)
        assert rows[0]["itemCount"] == 2 and rows[0]["ok"] is True
