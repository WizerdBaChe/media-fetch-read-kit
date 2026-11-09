"""Tests for `XAdapter`: yt-dlp for the video, the browser for the words.

What is pinned is the chain's ORDER and COST: the browser runs only after
yt-dlp found no video and only for a caller that asked for the words, a block
signal stops it, and every classification is reached through the producer
(D-155: a mechanism with a test and no producer is not shipped).
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest

from mfp.adapters.base import FetchContext
from mfp.adapters.instagram.chrome import PageRead
from mfp.adapters.x_adapter import READ_JS, XAdapter
from mfp.config import AppConfig, ChromeConfig
from mfp.errors import (
    LoginWallError,
    NoMediaInPost,
    RateLimitedError,
    UpstreamStructureChange,
)
from mfp.models import Manifest, ManifestSource, MediaItem, Variant
from tests.unit.test_adapter_instagram import FakeBudget
from tests.unit.test_extract_x import A, B, C, STRANGER, article, page

URL = f"https://x.com/author/status/{A}"


def video_manifest() -> Manifest:
    return Manifest(
        source=ManifestSource(platform="x", url=URL, id=A),
        items=[MediaItem(index=0, kind="video", variants=[Variant(url="https://v/a.mp4", ext="mp4")])],
    )


class FakeYtdlp:
    """Stands in for `YtDlpAdapter`: a result, or an exception to raise."""

    def __init__(self, outcome) -> None:
        self.outcome = outcome
        self.calls = 0
        self.fetched = 0

    def probe(self, url, ctx):
        self.calls += 1
        ctx.budget.acquire("x")
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    def fetch(self, manifest, policy, ctx):
        self.fetched += 1
        return "fetched"


class FakeSessions:
    def __init__(self, html: str = "", status: int | None = 200) -> None:
        self.html = html
        self.status = status
        self.opened = 0
        self.scripts: list[str | None] = []

    @contextmanager
    def session(self, config):
        self.opened += 1
        outer = self

        class Live:
            def read_page(self, url, *, settle_js=None):
                outer.scripts.append(settle_js)
                return PageRead(
                    html=outer.html,
                    settle_result=(
                        '{"status": %s, "articles": 3, "clicked": 0}'
                        % ("null" if outer.status is None else outer.status)
                    ),
                )

        yield Live()

    def close(self) -> None:
        return None


def no_video() -> NoMediaInPost:
    return NoMediaInPost("yt-dlp: No video could be found in this tweet", url=URL)


def adapter(ytdlp_outcome, sessions: FakeSessions) -> tuple[XAdapter, FakeYtdlp]:
    fake = FakeYtdlp(ytdlp_outcome)
    built = XAdapter(
        state_dir=None,  # type: ignore[arg-type]
        connector=None,  # type: ignore[arg-type]
        http_get=None,  # type: ignore[arg-type]
        ytdlp_adapter=fake,  # type: ignore[arg-type]
        sessions=sessions,  # type: ignore[arg-type]
    )
    return built, fake


def context(tmp_path, *, read_post_text: bool, budget: FakeBudget | None = None) -> FetchContext:
    return FetchContext(
        budget=budget or FakeBudget(),  # type: ignore[arg-type]
        config=AppConfig(chrome=ChromeConfig(profile_dir=str(tmp_path / "prof"))),
        output_root=str(tmp_path / "out"),
        read_post_text=read_post_text,
    )


THREAD = page(
    article(A, "author", "the post", replies="11"),
    article(B, "author", "second"),
    article(C, "author", "third"),
    article(STRANGER, "stranger", "a reply"),
)


class TestWhenTheBrowserDoesNotRun:
    def test_a_video_post_is_yt_dlps_answer_untouched_and_costs_one_slot(self, tmp_path) -> None:
        sessions = FakeSessions(THREAD)
        subject, fake = adapter(video_manifest(), sessions)
        budget = FakeBudget()

        manifest = subject.probe(URL, context(tmp_path, read_post_text=True, budget=budget))

        assert manifest.items[0].kind == "video"
        assert sessions.opened == 0 and budget.acquired == ["x"]

    def test_fetch_gets_no_media_and_no_browser(self, tmp_path) -> None:
        sessions = FakeSessions(THREAD)
        subject, _ = adapter(no_video(), sessions)
        budget = FakeBudget()

        with pytest.raises(NoMediaInPost) as raised:
            subject.probe(URL, context(tmp_path, read_post_text=False, budget=budget))

        assert raised.value.text_manifest is None
        assert sessions.opened == 0 and budget.acquired == ["x"]

    def test_another_ytdlp_failure_is_not_a_reason_to_open_a_page(self, tmp_path) -> None:
        sessions = FakeSessions(THREAD)
        subject, _ = adapter(RateLimitedError("refused", url=URL), sessions)

        with pytest.raises(RateLimitedError):
            subject.probe(URL, context(tmp_path, read_post_text=True))

        assert sessions.opened == 0

    def test_the_transfer_is_ytdlps(self, tmp_path) -> None:
        subject, fake = adapter(video_manifest(), FakeSessions())
        subject.fetch(video_manifest(), None, context(tmp_path, read_post_text=False))  # type: ignore[arg-type]
        assert fake.fetched == 1


class TestReadingTheWords:
    def read(self, tmp_path, html: str, *, status: int | None = 200):
        sessions = FakeSessions(html, status)
        subject, _ = adapter(no_video(), sessions)
        budget = FakeBudget()
        with pytest.raises(NoMediaInPost) as raised:
            subject.probe(URL, context(tmp_path, read_post_text=True, budget=budget))
        return raised.value, sessions, budget

    def test_the_post_is_still_no_media_and_its_words_ride_on_the_error(self, tmp_path) -> None:
        error, sessions, budget = self.read(tmp_path, THREAD)

        manifest = error.text_manifest
        assert isinstance(manifest, Manifest)
        assert manifest.items == []
        assert (manifest.source.platform, manifest.source.id, manifest.source.author) == (
            "x", A, "author",
        )
        assert manifest.source.caption == "the post"
        assert [s.text for s in manifest.source.segments] == ["the post", "second", "third"]
        assert manifest.source.replies_stated == 11 and manifest.source.replies_seen == 1
        # One browser read on top of yt-dlp's own slot, and the page script ran.
        assert budget.acquired == ["x", "x"] and sessions.opened == 1
        assert sessions.scripts == [READ_JS]

    def test_a_thread_of_one_has_empty_segments_not_a_chain_of_one(self, tmp_path) -> None:
        html = page(article(A, "author", "alone"), article(STRANGER, "stranger", "r"))
        error, _, _ = self.read(tmp_path, html)
        assert error.text_manifest.source.segments == []  # type: ignore[union-attr]

    def test_segment_times_and_gaps_come_from_the_ids(self, tmp_path) -> None:
        error, _, _ = self.read(tmp_path, THREAD)
        first, second, third = error.text_manifest.source.segments  # type: ignore[union-attr]
        assert first.gap_seconds is None and first.index == 0
        assert second.gap_seconds == 0 and third.gap_seconds == 0  # sub-second apart
        assert first.timestamp.startswith("2026-09-30T09:55:00")

    def test_a_post_with_a_picture_is_not_reported_as_words_only(self, tmp_path) -> None:
        html = page(
            article(A, "author", "look", images=("https://pbs.twimg.com/media/x.jpg",)),
        )
        error, _, _ = self.read(tmp_path, html)
        assert error.text_manifest is None
        assert "1 picture/video node" in str(error)


class TestClassification:
    def run(self, tmp_path, html: str, status: int | None):
        subject, _ = adapter(no_video(), FakeSessions(html, status))
        return subject.probe(URL, context(tmp_path, read_post_text=True))

    @pytest.mark.parametrize("status", [403, 429])
    def test_a_refusal_is_rate_limited_not_a_structure_change(self, tmp_path, status) -> None:
        with pytest.raises(RateLimitedError) as raised:
            self.run(tmp_path, "<html></html>", status)
        assert str(status) in str(raised.value)

    def test_a_login_form_is_a_login_wall(self, tmp_path) -> None:
        html = '<html><form action="/login"><input type="password"></form></html>'
        with pytest.raises(LoginWallError):
            self.run(tmp_path, html, 200)

    def test_a_page_without_the_post_is_a_structure_change_that_names_no_cause(
        self, tmp_path
    ) -> None:
        with pytest.raises(UpstreamStructureChange) as raised:
            self.run(tmp_path, page(article(STRANGER, "stranger", "x")), 200)
        message = str(raised.value)
        assert "none of them post" in message
        # D-155: it may say what was seen, never why.
        assert "removed" not in message.split("Whether")[0]
        assert "not determined" in message

    def test_an_unreported_status_is_not_taken_for_a_refusal(self, tmp_path) -> None:
        with pytest.raises(NoMediaInPost) as raised:
            self.run(tmp_path, THREAD, None)
        assert raised.value.text_manifest is not None


class TestWiring:
    def test_x_is_built_as_this_adapter(self, tmp_path) -> None:
        from mfp.pipeline import build_adapter

        assert isinstance(build_adapter("x", state_dir=tmp_path), XAdapter)

    def test_matches_only_x_post_urls(self) -> None:
        subject, _ = adapter(video_manifest(), FakeSessions())
        assert subject.matches(URL)
        assert not subject.matches("https://x.com/author")
        assert not subject.matches("https://www.instagram.com/p/DemoPostA01/")

    def test_brief_is_the_caller_that_asks_for_the_words(self, tmp_path) -> None:
        """The producer: `fetch_package` builds a context with the flag on."""
        from mfp.brief import fetch_package
        from mfp.errors import UnsupportedUrlError

        seen: list[bool] = []

        class Spy:
            def probe(self, url, ctx):
                seen.append(ctx.read_post_text)
                raise UnsupportedUrlError("stop here", platform="x")

        try:
            fetch_package(
                AppConfig(), URL, adapter_for=lambda platform: Spy(), lane="content",
                out=str(tmp_path / "out"),
            )
        except Exception:  # noqa: BLE001 -- only the context matters
            pass
        assert seen == [True]
