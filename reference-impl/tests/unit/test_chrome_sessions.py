"""Who opens the browser, who closes it, and what happens when a read fails.

The guarantee being protected is M2's: zero orphan Chrome processes after a
run. `chrome_session`'s `finally` is what provides it, so a session that
outlives one page read must route every exit -- normal, exceptional and
`close()` -- back through that same teardown. These tests count opens and
closes rather than asserting on Chrome, because the failure being guarded
is arithmetic: one more open than close, repeated, is the leak.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import pytest

from mfp.adapters.instagram import sessions as sessions_module
from mfp.adapters.instagram.sessions import PerCallChromeSessions, SharedChromeSession
from mfp.config import AppConfig


class FakeChrome:
    """Records every open and close, and can be told to fail on launch."""

    def __init__(self) -> None:
        self.opened = 0
        self.closed = 0
        self.fail_on_open = False

    @property
    def live(self) -> int:
        return self.opened - self.closed

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        @contextmanager
        def fake_chrome_session(*_args, **_kwargs):
            if self.fail_on_open:
                raise RuntimeError("chrome refused to launch")
            self.opened += 1
            try:
                yield f"session-{self.opened}"
            finally:
                self.closed += 1

        monkeypatch.setattr(sessions_module, "chrome_session", fake_chrome_session)


@pytest.fixture
def chrome(monkeypatch: pytest.MonkeyPatch) -> FakeChrome:
    fake = FakeChrome()
    fake.install(monkeypatch)
    return fake


def make(kind: type, tmp_path: Path):
    return kind(
        state_dir=tmp_path,
        connector=object(),
        http_get=lambda _url: "",
        launcher=lambda _argv: None,
    )


@pytest.fixture
def config() -> AppConfig:
    return AppConfig()


class TestPerCall:
    def test_opens_and_closes_around_every_read(self, chrome, tmp_path, config) -> None:
        provider = make(PerCallChromeSessions, tmp_path)
        for _ in range(3):
            with provider.session(config):
                pass
        assert (chrome.opened, chrome.closed) == (3, 3)

    def test_leaves_nothing_open_between_reads(self, chrome, tmp_path, config) -> None:
        provider = make(PerCallChromeSessions, tmp_path)
        with provider.session(config):
            assert chrome.live == 1
        assert chrome.live == 0

    def test_close_is_safe_when_nothing_is_held(self, chrome, tmp_path, config) -> None:
        make(PerCallChromeSessions, tmp_path).close()
        assert (chrome.opened, chrome.closed) == (0, 0)


class TestShared:
    def test_one_browser_serves_many_reads(self, chrome, tmp_path, config) -> None:
        """The whole point: five posts, one launch."""
        provider = make(SharedChromeSession, tmp_path)
        for _ in range(5):
            with provider.session(config):
                pass
        assert chrome.opened == 1
        assert chrome.closed == 0  # still held, deliberately

        provider.close()
        assert chrome.closed == 1

    def test_hands_out_the_same_session(self, chrome, tmp_path, config) -> None:
        provider = make(SharedChromeSession, tmp_path)
        with provider.session(config) as first:
            pass
        with provider.session(config) as second:
            pass
        assert first == second
        provider.close()

    def test_reopens_after_close(self, chrome, tmp_path, config) -> None:
        provider = make(SharedChromeSession, tmp_path)
        with provider.session(config):
            pass
        provider.close()
        with provider.session(config):
            pass
        provider.close()
        assert (chrome.opened, chrome.closed) == (2, 2)

    def test_close_twice_closes_once(self, chrome, tmp_path, config) -> None:
        provider = make(SharedChromeSession, tmp_path)
        with provider.session(config):
            pass
        provider.close()
        provider.close()
        assert chrome.closed == 1

    def test_close_without_ever_opening(self, chrome, tmp_path, config) -> None:
        make(SharedChromeSession, tmp_path).close()
        assert (chrome.opened, chrome.closed) == (0, 0)

    def test_a_failed_read_drops_the_browser(self, chrome, tmp_path, config) -> None:
        """Keeping a browser that just failed risks every later read failing
        the same way with no way out; dropping it costs one relaunch."""
        provider = make(SharedChromeSession, tmp_path)
        with pytest.raises(ValueError):
            with provider.session(config):
                raise ValueError("page read failed")

        assert chrome.live == 0
        assert not provider.is_open

        with provider.session(config):
            pass
        provider.close()
        assert (chrome.opened, chrome.closed) == (2, 2)

    def test_a_failed_launch_leaves_nothing_to_close(self, chrome, tmp_path, config) -> None:
        """A manager remembered before it produced a session would be closed
        later as if it had opened one."""
        provider = make(SharedChromeSession, tmp_path)
        chrome.fail_on_open = True
        with pytest.raises(RuntimeError):
            with provider.session(config):
                pass

        assert not provider.is_open
        provider.close()  # must not raise
        assert (chrome.opened, chrome.closed) == (0, 0)

    def test_every_exit_path_balances(self, chrome, tmp_path, config) -> None:
        """The arithmetic the orphan guarantee reduces to."""
        provider = make(SharedChromeSession, tmp_path)
        with provider.session(config):
            pass
        with pytest.raises(ValueError):
            with provider.session(config):
                raise ValueError("boom")
        with provider.session(config):
            pass
        provider.close()
        assert chrome.opened == chrome.closed
        assert chrome.live == 0
