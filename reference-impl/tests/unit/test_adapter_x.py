"""Tests for `XAdapter`: yt-dlp for the video, the browser for pictures and words.

What is pinned is the chain's ORDER and COST: the browser runs only after
yt-dlp found no video, a block signal stops it, and every classification is
reached through the producer (D-155: a mechanism with a test and no producer is
not shipped).
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest

from mfp.adapters.base import FetchContext
from mfp.adapters.instagram.chrome import PageRead
from mfp.adapters.x_adapter import READ_JS, XAdapter
from mfp.adapters.ytdlp import YtDlpAdapter, YtDlpUnavailable
from mfp.config import AppConfig, ChromeConfig
from mfp.errors import (
    LoginWallError,
    NoMediaInPost,
    RateLimitedError,
    UpstreamStructureChange,
)
from mfp.models import Manifest, ManifestSource, MediaItem, Variant
from tests.unit.test_adapter_instagram import FakeBudget
from tests.unit.test_extract_x import A, B, C, STRANGER, article, page, photo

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

    def test_words_beside_media_that_was_not_read_come_with_a_note(self, tmp_path) -> None:
        for drawn, said in (
            ("<video></video>", "1 video node(s)"),
            (photo("m1", A, None), "1 picture(s) with no link"),
            (photo("m1", A, 1, fmt="heif"), "1 picture(s) in a format"),
            (f'<a href="/author/status/{A}/photo/1"></a>', "1 picture(s) it links to"),
        ):
            error, _, _ = self.read(tmp_path, page(article(A, "author", "look", pictures=drawn)))
            assert said in str(error)
            manifest = error.text_manifest
            assert manifest.source.caption == "look"
            assert manifest.degraded and said in manifest.degraded_reason
            # The same post without words has nothing to hand over.
            error, _, _ = self.read(tmp_path, page(article(A, "author", None, pictures=drawn)))
            assert said in str(error) and error.text_manifest is None

    def test_words_that_are_still_cut_off_are_said_in_the_answer(self, tmp_path) -> None:
        """stderr had it already, and nothing that reads the package sees that."""
        html = page(article(A, "author", "the beginning", clipped=True))
        error, _, _ = self.read(tmp_path, html)
        assert "1 post(s) whose text is still cut off" in error.text_manifest.degraded_reason

    def test_a_video_in_a_continuation_does_not_cost_the_words(self, tmp_path) -> None:
        html = page(
            article(A, "author", "part one"),
            article(B, "author", "part two", pictures="<video></video>"),
        )
        error, _, _ = self.read(tmp_path, html)
        assert [s.text for s in error.text_manifest.source.segments] == ["part one", "part two"]
        assert "1 video node(s)" in error.text_manifest.degraded_reason

    def test_a_quoted_posts_pictures_leave_the_words_and_are_said(self, tmp_path) -> None:
        html = page(article(A, "author", "quoting", quote=photo("q1", STRANGER, 1)))
        error, _, _ = self.read(tmp_path, html)
        manifest = error.text_manifest
        assert manifest.items == [] and manifest.source.caption == "quoting"
        assert "1 picture(s) belonging to a quoted post" in manifest.degraded_reason

    def test_a_download_is_told_there_is_nothing_after_the_page_was_read(self, tmp_path) -> None:
        """`fetch` opens the page too: before it was read, "nothing to
        download" was a guess, and wrong for every picture post (P-101)."""
        sessions = FakeSessions(THREAD)
        subject, _ = adapter(no_video(), sessions)
        with pytest.raises(NoMediaInPost) as raised:
            subject.probe(URL, context(tmp_path, read_post_text=False))
        assert raised.value.text_manifest is None
        assert sessions.opened == 1


def link_failure(line: str) -> UpstreamStructureChange:
    """What `YtDlpAdapter` raises for a yt-dlp run that printed `line`."""
    failure = UpstreamStructureChange("yt-dlp ran but returned nothing usable", url=URL)
    failure.__cause__ = YtDlpUnavailable("exited 1", stderr=f"WARNING: x\n{line}\n")
    return failure


class TestAPostThatLinksElsewhere:
    """yt-dlp follows the first link of a post without video and fails THERE."""

    HTML = page(article(A, "author", "look", pictures=photo("m1", A, 1)))

    @pytest.mark.parametrize(
        "line",
        [
            "ERROR: Unsupported URL: https://blog.test/a-post/",
            "ERROR: [generic] Unable to download webpage: HTTP Error 403: Forbidden",
            "ERROR: [youtube] abc: Private video",
            # The link can lead to somewhere else on X.
            "ERROR: Unsupported URL: https://x.com/i/article/123",
            f"ERROR: [twitter] {STRANGER}: Unable to extract something",
            "ERROR: [twitter:spaces] 1abc: This Space has ended",
        ],
    )
    def test_the_post_itself_is_read(self, tmp_path, line) -> None:
        subject, _ = adapter(link_failure(line), FakeSessions(self.HTML))
        assert len(subject.probe(URL, context(tmp_path, read_post_text=False)).items) == 1

    @pytest.mark.parametrize(
        "line",
        [
            f"ERROR: [twitter] {A}: Unable to extract something",
            "ERROR: [twitter] Unable to download webpage",
            f"ERROR: Unsupported URL: https://x.com/author/status/{A}",
            "ERROR: something with no source at all",
        ],
    )
    def test_a_failure_about_the_post_stays_a_failure(self, tmp_path, line) -> None:
        sessions = FakeSessions(self.HTML)
        subject, _ = adapter(link_failure(line), sessions)
        with pytest.raises(UpstreamStructureChange):
            subject.probe(URL, context(tmp_path, read_post_text=False))
        assert sessions.opened == 0

    def test_x_refusing_the_linked_post_is_still_x_refusing(self, tmp_path) -> None:
        """Another post, but the same platform: a page read would go straight
        back to the host that just said no. Another site's refusal is not X's."""
        for line, opened in (
            (f"ERROR: [twitter] {STRANGER}: HTTP Error 429: Too Many Requests", 0),
            ("ERROR: [youtube] abc: HTTP Error 429: Too Many Requests", 1),
        ):
            failure = RateLimitedError("refused", url=URL)
            failure.__cause__ = YtDlpUnavailable("exited 1", stderr=line)
            sessions = FakeSessions(self.HTML)
            subject, _ = adapter(failure, sessions)
            if opened:
                subject.probe(URL, context(tmp_path, read_post_text=False))
            else:
                with pytest.raises(RateLimitedError):
                    subject.probe(URL, context(tmp_path, read_post_text=False))
            assert sessions.opened == opened

    def test_the_real_adapter_raises_what_this_reads(self, tmp_path) -> None:
        """The producer, so the chain above is not built on a hand-made cause."""

        def probe(url, *, platform, **_):
            raise YtDlpUnavailable(
                "yt-dlp exited 1", stderr="ERROR: Unsupported URL: https://blog.test/a-post/"
            )

        sessions = FakeSessions(self.HTML)
        subject = XAdapter(
            state_dir=None, connector=None, http_get=None,  # type: ignore[arg-type]
            ytdlp_adapter=YtDlpAdapter(probe_fn=probe), sessions=sessions,  # type: ignore[arg-type]
        )
        assert len(subject.probe(URL, context(tmp_path, read_post_text=True)).items) == 1


class TestReadingThePictures:
    PICTURES = page(
        article(A, "author", "look",
                pictures=photo("m1", A, 1, alt="a chart") + photo("m2", A, 2, size=(2251, 1634)),
                replies="62"),
        article(B, "author", "more", pictures=photo("m3", B, 1)),
        article(STRANGER, "stranger", "a reply", pictures=photo("s1", STRANGER, 1)),
    )

    @pytest.mark.parametrize("read_post_text", [True, False])
    def test_a_picture_post_is_a_manifest_for_every_caller(
        self, tmp_path, read_post_text
    ) -> None:
        subject, _ = adapter(no_video(), FakeSessions(self.PICTURES))
        manifest = subject.probe(URL, context(tmp_path, read_post_text=read_post_text))

        assert [(i.index, i.kind, i.segment_index, i.alt_text) for i in manifest.items] == [
            (0, "image", 0, "a chart"), (1, "image", 0, None), (2, "image", 1, None),
        ]
        # The stranger's picture is on the page and is not in the manifest.
        assert not any("/media/s1" in v.url for i in manifest.items for v in i.variants)
        assert [s.item_count for s in manifest.source.segments] == [2, 1]
        assert (manifest.source.caption, manifest.source.author) == ("look", "author")
        assert manifest.source.replies_stated == 62
        assert manifest.degraded is False

    def test_the_part_that_was_not_read_is_said_on_the_manifest(self, tmp_path) -> None:
        html = page(article(A, "author", "look", pictures=photo("m1", A, 1) + "<video></video>"))
        subject, _ = adapter(no_video(), FakeSessions(html))
        manifest = subject.probe(URL, context(tmp_path, read_post_text=False))
        assert len(manifest.items) == 1 and manifest.degraded is True
        assert "1 video node(s)" in manifest.degraded_reason

    def test_the_default_brief_size_picks_a_real_rendition(self, tmp_path) -> None:
        """The wiring to the size policy: a policy that found no numbers would
        take the original for every picture."""
        from mfp.policy import choose, parse_policy

        subject, _ = adapter(no_video(), FakeSessions(self.PICTURES))
        first, second, _ = subject.probe(URL, context(tmp_path, read_post_text=True)).items
        policy = parse_policy(AppConfig().brief.policy)
        assert choose(first.variants, policy).url.endswith("name=large")
        assert choose(second.variants, policy).url.endswith("name=900x900")
        assert choose(first.variants, "best").url.endswith("name=orig")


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

    def test_a_post_that_reads_as_empty_is_the_readers_failure(self, tmp_path) -> None:
        """Words that stop being recognised must not become an empty caption."""
        with pytest.raises(UpstreamStructureChange, match="neither words nor media"):
            self.run(tmp_path, page(article(A, "author", None)), 200)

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
