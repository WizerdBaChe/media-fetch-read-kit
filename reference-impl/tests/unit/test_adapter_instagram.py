"""Tests for the Instagram/Threads strategy chain (PSM §5.1).

What is being pinned here is the *order and the bookkeeping*, not the two
strategies themselves — those have their own suites. Specifically: that a
cheap rung is tried first, that falling through is recorded rather than
forgotten, that a block signal stops the chain instead of generating more
traffic, and that every rung which touches the network takes a budget slot.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mfp.adapters import ytdlp
from mfp.adapters.base import FetchContext
from mfp.adapters.instagram.adapter import InstagramAdapter
from mfp.config import AppConfig, ChromeConfig
from mfp.errors import BudgetExhausted, LoginWallError, UpstreamStructureChange
from mfp.models import (
    BudgetSnapshot,
    FetchResult,
    Manifest,
    ManifestSource,
    MediaItem,
    Variant,
)
from mfp.policy import Policy
from tests.unit.test_chrome import FakeConnection, FakeProcess

IG = "https://www.instagram.com/p/DemoPostA01/"
TH = "https://www.threads.com/share/DemoShrA03/"
CDN = "https://scontent-lax3-1.cdninstagram.com"
SIG = "_nc_cat=110&oh=00_AYA&oe=6A7D6456"

#: What Instagram actually serves when it wants credentials: a rendered
#: password field. Not a link to the login page -- every page has one.
LOGIN_WALL = (
    '<html><form action="/accounts/login/" method="post">'
    '<input name="username"><input type="password" name="password">'
    "</form></html>"
)


def page(count: int = 3) -> str:
    import json

    payload = {
        "d": {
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


class FakeBudget:
    def __init__(self, fail_on: int | None = None) -> None:
        self.acquired: list[str] = []
        self.fail_on = fail_on

    def acquire(self, platform: str) -> None:
        self.acquired.append(platform)
        if self.fail_on is not None and len(self.acquired) >= self.fail_on:
            raise BudgetExhausted("hourly cap reached", platform=platform)

    def snapshot(self, platform: str) -> BudgetSnapshot:
        return BudgetSnapshot(
            platform=platform,
            requests_used_hour=len(self.acquired),
            requests_remaining_hour=120 - len(self.acquired),
            requests_used_run=len(self.acquired),
            requests_remaining_run=40 - len(self.acquired),
        )


def make_context(tmp_path, budget: FakeBudget | None = None) -> FetchContext:
    return FetchContext(
        budget=budget or FakeBudget(),  # type: ignore[arg-type]
        config=AppConfig(chrome=ChromeConfig(profile_dir=str(tmp_path / "prof"))),
        output_root=str(tmp_path / "out"),
    )


def working_ytdlp(url: str, *, platform: str, executable=None) -> Manifest:
    return Manifest(
        source=ManifestSource(platform=platform, url=url, id="X"),
        items=[MediaItem(index=0, kind="video", variants=[Variant(url="https://x/a.mp4", ext="mp4")])],
    )


def failing_ytdlp(url: str, *, platform: str, executable=None) -> Manifest:
    raise ytdlp.YtDlpUnavailable("Unsupported URL")


@pytest.fixture
def wired(tmp_path, monkeypatch):
    """A chrome_session that serves one page and never launches a browser."""
    import mfp.adapters.instagram.chrome as chrome_module

    executable = tmp_path / "chrome.exe"
    executable.write_text("")
    profile = tmp_path / "prof"
    profile.mkdir()
    monkeypatch.setattr(chrome_module, "find_chrome_executable", lambda _c: executable)
    monkeypatch.setattr(chrome_module, "is_default_chrome_profile_dir", lambda _p: False)
    return tmp_path


def build(tmp_path, html: str, ytdlp_probe=failing_ytdlp) -> InstagramAdapter:
    class Served(FakeConnection):
        def send(self, method, params=None, session_id=None, timeout=10.0):
            if method == "Runtime.evaluate":
                return {"result": {"value": html}}
            return super().send(method, params, session_id, timeout)

    def launcher(_argv):
        # The launch writes the port file, as a real Chrome does. The session
        # deletes any leftover before launching, so a pre-written one would
        # never be seen (2026-08-16: that leftover was the second-run failure).
        (tmp_path / "prof" / "DevToolsActivePort").write_text("51417\n/devtools/browser/x\n")
        return FakeProcess()

    return InstagramAdapter(
        state_dir=tmp_path / "state",
        connector=lambda _url: Served(),
        http_get=lambda _u: '{"webSocketDebuggerUrl": "ws://127.0.0.1:51417/x"}',
        launcher=launcher,
        ytdlp_probe=ytdlp_probe,
    )


class TestMatching:
    @pytest.mark.parametrize("url", [IG, TH, "https://www.instagram.com/reel/DemoPostB02/"])
    def test_claims_instagram_and_threads_posts(self, url: str) -> None:
        assert build(Path("."), "").matches(url)

    @pytest.mark.parametrize(
        "url",
        [
            "https://www.bbc.com/news/articles/abc",
            "https://www.instagram.com/demo_travel_office/",  # profile, not a post
            "https://www.instagram.com/",
        ],
    )
    def test_refuses_everything_else(self, url: str) -> None:
        """Shares the input pipeline's identifier on purpose: a URL the paste
        box accepted and this adapter rejected would be a task that can never
        leave PARSED, with nothing on screen to say why."""
        assert not build(Path("."), "").matches(url)


class TestStrategyOrder:
    def test_yt_dlp_is_tried_first_and_wins_when_it_works(self, wired) -> None:
        """One subprocess, no browser. Ruled by the user (Q1)."""
        adapter = build(wired, page(), ytdlp_probe=working_ytdlp)
        manifest = adapter.probe(IG, make_context(wired))
        assert [a.strategy for a in manifest.attempts] == ["ytdlp"]
        assert manifest.attempts[0].ok

    def test_falls_through_to_chrome_and_records_the_failure(self, wired) -> None:
        """"It worked" and "it worked on the second try" must not look the
        same, or nobody notices the day yt-dlp starts or stops helping."""
        adapter = build(wired, page(5))
        manifest = adapter.probe(IG, make_context(wired))

        assert [a.strategy for a in manifest.attempts] == ["ytdlp", "chrome"]
        assert manifest.attempts[0].ok is False
        assert "Unsupported URL" in (manifest.attempts[0].detail or "")
        assert manifest.attempts[1].ok is True
        assert len(manifest.items) == 5

    def test_each_attempt_carries_a_duration(self, wired) -> None:
        adapter = build(wired, page())
        manifest = adapter.probe(IG, make_context(wired))
        assert all(a.duration_ms is not None for a in manifest.attempts)

    def test_threads_runs_through_the_same_chain(self, wired) -> None:
        """spike-02 §5: 8/8 on this exact path with no Threads-specific code."""
        adapter = build(wired, page(2))
        manifest = adapter.probe(TH, make_context(wired))
        assert manifest.source.platform == "threads"
        assert len(manifest.items) == 2


class TestBudget:
    def test_every_networked_rung_takes_a_slot(self, wired) -> None:
        """A probe that falls through to Chrome costs two, because two
        requests went out. Undercounting lets the governor's window drift
        away from reality, and that window is the whole rate-limit defence."""
        budget = FakeBudget()
        adapter = build(wired, page())
        adapter.probe(IG, make_context(wired, budget))
        assert budget.acquired == ["instagram", "instagram"]

    def test_a_winning_first_rung_costs_only_one(self, wired) -> None:
        budget = FakeBudget()
        adapter = build(wired, page(), ytdlp_probe=working_ytdlp)
        adapter.probe(IG, make_context(wired, budget))
        assert budget.acquired == ["instagram"]

    def test_budget_exhaustion_surfaces_instead_of_falling_through(self, wired) -> None:
        """Trying the next rung would be more traffic at the exact moment the
        governor said stop, and the caller needs the real reason."""
        adapter = build(wired, page())
        with pytest.raises(BudgetExhausted):
            adapter.probe(IG, make_context(wired, FakeBudget(fail_on=1)))


class TestBlockSignals:
    def test_a_login_wall_stops_the_chain(self, wired) -> None:
        """D-2 forbids logging in, so this is a stop signal, not a prompt to
        authenticate -- and PSM §5.1 maps it to a different exit code than a
        structure change precisely so the two are not conflated."""
        adapter = build(wired, LOGIN_WALL)
        with pytest.raises(LoginWallError) as excinfo:
            adapter.probe(IG, make_context(wired))
        assert "17/17" in str(excinfo.value)

    def test_a_login_wall_still_reports_what_was_tried(self, wired) -> None:
        adapter = build(wired, LOGIN_WALL)
        with pytest.raises(LoginWallError) as excinfo:
            adapter.probe(IG, make_context(wired))
        assert excinfo.value.context["attempts"]

    def test_a_login_wall_is_not_reported_as_a_structure_change(self, wired) -> None:
        """Both produce zero media. Conflating them sends the reader off to
        rewrite the extractor when the real news is that the logged-out path
        stopped working."""
        adapter = build(wired, LOGIN_WALL)
        with pytest.raises(LoginWallError):
            adapter.probe(IG, make_context(wired))

    def test_an_ordinary_page_with_a_login_LINK_is_not_a_login_wall(self, wired) -> None:
        """The defect the first real capture caught. `/accounts/login` appears
        three times in inert navigation on a healthy logged-out page that
        served 91 media variants; keying on that substring made the adapter
        reject every real Instagram page."""
        html = page(3).replace(
            "<html>", '<html><nav><a href="/accounts/login/">Log in</a></nav>'
        )
        manifest = adapter_probe = build(wired, html).probe(IG, make_context(wired))
        assert len(manifest.items) == 3


class TestExhaustion:
    def test_every_strategy_failing_raises_upstream_structure_change(self, wired) -> None:
        adapter = build(wired, "<html><body>nothing here</body></html>")
        with pytest.raises(UpstreamStructureChange) as excinfo:
            adapter.probe(IG, make_context(wired))
        assert excinfo.value.context["attempts"]

    def test_the_message_says_why_there_is_no_third_rung(self, wired) -> None:
        """PSM §5.5 pre-authorised an og fallback; the user ruled it out. A
        preview-grade thumbnail reported as success is the same class of
        failure as TRAP-4."""
        adapter = build(wired, "<html></html>")
        with pytest.raises(UpstreamStructureChange, match="Open Graph"):
            adapter.probe(IG, make_context(wired))


TEXT_ONLY = (
    '<html><link rel="canonical" href="https://www.threads.com/@someone/post/AAA">'
    '<script>{"d": {"media_type": 19, "code": "AAA", "taken_at": 1757425200,'
    ' "caption": {"text": "1/3 ..."}, "user": {"username": "someone"},'
    ' "image_versions2": {"candidates": []}}}</script></html>'
)


class TestATextOnlyPostIsNotAParserFailure:
    """P-88 end to end, and the half that would otherwise have been invisible.

    Fixing the classifier alone changes nothing a user can see: the terminus
    below the chain was a fallthrough that asserted its own cause, so
    `no_media_in_post` raised by the Chrome rung was swallowed and reissued
    as exit 5. Both halves, or neither.
    """

    def test_probe_reports_no_media_in_post_rather_than_a_structure_change(
        self, wired
    ) -> None:
        from mfp.errors import NoMediaInPost

        adapter = build(wired, TEXT_ONLY)
        with pytest.raises(NoMediaInPost) as excinfo:
            adapter.probe(TH, make_context(wired))
        assert excinfo.value.exit_code == 3

    def test_it_still_reports_what_was_tried(self, wired) -> None:
        from mfp.errors import NoMediaInPost

        adapter = build(wired, TEXT_ONLY)
        with pytest.raises(NoMediaInPost) as excinfo:
            adapter.probe(TH, make_context(wired))
        assert excinfo.value.context["attempts"]

    def test_a_structure_change_does_not_lose_the_third_rung_explanation(
        self, wired
    ) -> None:
        """The terminus may only be overridden by a cause that is MORE
        specific. When the last rung already said "the structure moved", the
        Q2 ruling's own message is still the one a reader gets."""
        adapter = build(wired, "<html></html>")
        with pytest.raises(UpstreamStructureChange, match="Open Graph"):
            adapter.probe(IG, make_context(wired))


def _threads_node(
    code: str,
    taken_at: int,
    text: str,
    *,
    reply: bool = False,
    candidates: str = '"image_versions2": {"candidates": []}',
    extra: str = "",
) -> str:
    info = (
        '"text_post_app_info": {"is_reply": true, "reply_to_author":'
        ' {"username": "someone"}}'
        if reply
        else '"text_post_app_info": {"is_reply": false, "direct_reply_count": 2}'
    )
    return (
        f'{{"media_type": 19, "code": "{code}", "taken_at": {taken_at},'
        f' "caption": {{"text": "{text}"}}, "user": {{"username": "someone"}},'
        f" {info}, {candidates}{extra}}}"
    )


#: A three-part Threads post whose LAST part carries a picture.
#:
#: Synthetic, and it has to be: neither real capture has a continuation with
#: media, so `segment_media_nodes` would otherwise ship having never returned
#: anything (P-78). This fixture encodes what the code expects (P-13), so it
#: proves the WIRING -- indices, `segment_index`, the crop accounting -- and
#: not that Threads' payload looks like this. The shape is copied from the
#: real captures' nodes; the candidate list is the one part invented.
_CANDIDATE = (
    '"image_versions2": {"candidates": [{"url":'
    f' "{CDN}/p/pic.jpg?stp=dst-jpg_e35_p640x800_tt6&{SIG}",'
    ' "width": 640, "height": 800}]}'
)
SEGMENTED_WITH_PICTURE = (
    '<html><link rel="canonical" href="https://www.threads.com/@someone/post/AAA">'
    "<script>{"
    f'"a": {_threads_node("AAA", 1757425200, "1/3")},'
    f'"b": {_threads_node("BBB", 1757425203, "2/3", reply=True)},'
    f'"c": {_threads_node("CCC", 1757425208, "3/3", reply=True, candidates=_CANDIDATE)}'
    "}</script></html>"
)


class TestAContinuationsPicturesAreFetched:
    """要抓續圖 (user ruling, 2026-09-11), and the accounting around it.

    The ruling is narrow: continuation media IS collected. Everything asserted
    here is what must NOT change because of it -- `Manifest.items` still means
    what it meant, and nothing is held back silently.
    """

    def test_the_picture_on_part_three_is_in_the_manifest(self, wired) -> None:
        adapter = build(wired, SEGMENTED_WITH_PICTURE)
        manifest = adapter.probe(TH, make_context(wired))
        assert len(manifest.items) == 1
        assert manifest.items[0].kind == "image"

    def test_it_is_labelled_with_the_part_it_came_from(self, wired) -> None:
        """The label is what keeps "the post's media" sayable. Without it a
        consumer asking for the post's pictures gets a reply's picture and
        cannot tell -- P-88's misattribution, re-created by the fix for it."""
        adapter = build(wired, SEGMENTED_WITH_PICTURE)
        manifest = adapter.probe(TH, make_context(wired))
        assert manifest.items[0].segment_index == 2
        assert [item for item in manifest.items if item.segment_index == 0] == []

    def test_each_segment_counts_its_own_media(self, wired) -> None:
        adapter = build(wired, SEGMENTED_WITH_PICTURE)
        segments = adapter.probe(TH, make_context(wired)).source.segments
        assert [segment.item_count for segment in segments] == [0, 0, 1]
        assert [segment.gap_seconds for segment in segments] == [None, 3, 5]

    def test_a_text_only_chain_still_raises_no_media_in_post(self, wired) -> None:
        """The control. A chain whose parts carry no pictures must not be
        rescued into looking like a post with media -- the segments are text,
        and `no_media_in_post` is still the right answer.
        """
        from mfp.errors import NoMediaInPost

        page = SEGMENTED_WITH_PICTURE.replace(_CANDIDATE, '"image_versions2": {"candidates": []}')
        adapter = build(wired, page)
        with pytest.raises(NoMediaInPost):
            adapter.probe(TH, make_context(wired))


#: A text-only Threads post with a same-second self-reply, GitHub links in
#: both parts and a preview card behind `l.threads.com` on each. Captured
#: 2026-09-22 through the share link, so it is also the share-link case.
TEXT_POST_FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "threads" / "DemoShrC05-1f7228.html"
)
TEXT_POST_SHARE = "https://www.threads.com/share/DemoShrC05/"
TEXT_POST_LINKS = [
    "https://github.com/demo-owner-a/demo-repo-a",
    "https://github.com/demo-owner-b/demo-repo-b",
    "https://github.com/demo-owner-c/demo-repo-c",
    "https://github.com/demo-owner-d/demo-repo-d",
    "https://github.com/demo-owner-e/demo-repo-e",
]


@pytest.mark.skipif(not TEXT_POST_FIXTURE.exists(), reason="needs a captured third-party page (not shipped in this kit)")
class TestATextOnlyPostIsStillRead:
    """`pb.py kit` on a text-only Threads post answered "nothing to explain"
    (2026-09-22): the adapter raised `no_media_in_post` before it built the
    manifest, so the words -- the whole post -- never left it. The verdict is
    unchanged (exit 3, nothing to download); the post read on the way now
    rides on it.
    """

    def _raised(self, wired):
        from mfp.errors import NoMediaInPost

        adapter = build(wired, TEXT_POST_FIXTURE.read_text(encoding="utf-8"))
        with pytest.raises(NoMediaInPost) as excinfo:
            adapter.probe(TEXT_POST_SHARE, make_context(wired))
        return excinfo.value

    def test_the_verdict_is_still_no_media_in_post(self, wired) -> None:
        assert self._raised(wired).exit_code == 3

    def test_the_post_read_on_the_way_rides_on_the_error(self, wired) -> None:
        manifest = self._raised(wired).text_manifest
        assert isinstance(manifest, Manifest)
        assert manifest.items == []
        # The committed copy's caption text is redacted; that it is PRESENT
        # is what the fixture can prove, and `_post.txt` needs nothing more.
        assert (manifest.source.caption or "").strip()
        assert manifest.source.author

    def test_a_share_link_files_under_the_posts_own_code(self, wired) -> None:
        assert self._raised(wired).text_manifest.source.id == "DemoPostE05"

    def test_the_post_is_part_one_even_when_its_reply_shares_the_second(
        self, wired
    ) -> None:
        """Both parts carry the same `taken_at`, and the reply's code sorts
        first -- so the old `(taken_at, code)` key made the reply part 1."""
        segments = self._raised(wired).text_manifest.source.segments
        assert [segment.post_id for segment in segments] == [
            "DemoPostE05",
            "DemoPostR17",
        ]
        assert segments[1].gap_seconds == 0

    def test_links_are_the_real_targets_in_reading_order(self, wired) -> None:
        links = self._raised(wired).text_manifest.source.links
        assert links == TEXT_POST_LINKS
        assert not any("l.threads.com" in link for link in links)


#: Instagram's own "Post無法顯示" page, served for a real post URL on
#: 2026-09-23 instead of the post (P-94). Captured once, redacted, and the
#: only real error page on file.
UNAVAILABLE_FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "instagram" / "DemoPostC03-de540b.html"
)
UNAVAILABLE_URL = "https://www.instagram.com/p/DemoPostC03/"

#: The route shape that page carries, reduced to the fields the classifier
#: reads. Synthetic, so the controls below can move ONE field at a time.
ERROR_ROUTE = (
    "<html><script>{\"route\": {\"rootView\": {\"resource\": "
    "{\"__dr\": \"PolarisErrorRoot.react\"}, \"props\": {\"failure_reason\": null, "
    "\"restricted_age\": null, \"page_type\": \"MEDIA\"}}, "
    "\"polarisRouteConfig\": {\"pageID\": \"httpErrorPage\"}}}</script></html>"
)


@pytest.mark.skipif(not UNAVAILABLE_FIXTURE.exists(), reason="needs a captured third-party page (not shipped in this kit)")
class TestAnUnavailablePostIsNotAStructureChange:
    """P-94: a real Instagram post exited 5 -- "needs a code fix" -- because
    Instagram served its own error page and the classifier's first row read
    "no post located" as "the payload moved". The page said what it was in a
    parsed field the whole time.

    Asserted on `error_code`/`exit_code` rather than on the class, so the
    same test is RED against the pre-fix tree (which has no such class) by
    assertion, not by an import error.
    """

    def _raised(self, wired, page: str, url: str = UNAVAILABLE_URL):
        from mfp.errors import MfpError

        adapter = build(wired, page)
        with pytest.raises(MfpError) as excinfo:
            adapter.probe(url, make_context(wired))
        return excinfo.value

    def test_the_real_error_page_is_post_unavailable_exit_3(self, wired) -> None:
        raised = self._raised(wired, UNAVAILABLE_FIXTURE.read_text(encoding="utf-8"))
        assert raised.error_code == "post_unavailable"
        assert raised.exit_code == 3

    def test_it_carries_what_the_page_said_and_what_was_tried(self, wired) -> None:
        raised = self._raised(wired, UNAVAILABLE_FIXTURE.read_text(encoding="utf-8"))
        assert raised.context["page_id"] == "httpErrorPage"
        assert raised.context["page_type"] == "MEDIA"
        assert raised.context["attempts"]

    def test_it_names_no_cause_it_did_not_determine(self, wired) -> None:
        """D-155. The page's `failure_reason` is null, so the message may say
        the post is not shown and must not say why."""
        detail = str(self._raised(wired, ERROR_ROUTE)).lower()
        assert "not determined" in detail
        for guessed in ("deleted", "removed", "private"):
            assert guessed not in detail

    def test_the_other_page_id_is_still_a_structure_change(self, wired) -> None:
        """Negative control: the same route with a post page's ID is not an
        error page, and with nothing located it stays exit 5."""
        page = ERROR_ROUTE.replace("httpErrorPage", "postPage")
        raised = self._raised(wired, page, IG)
        assert raised.error_code == "upstream_structure_change"

    def test_a_located_post_is_never_reclassified(self, wired) -> None:
        """The error route is consulted only where no post was found. A page
        that DID locate a text post keeps its own verdict even if an error
        route rides along somewhere in its payload."""
        page = TEXT_ONLY.replace("</html>", ERROR_ROUTE.removeprefix("<html>"))
        raised = self._raised(wired, page, TH)
        assert raised.error_code == "no_media_in_post"


#: P-98: the route a real Threads post (audience-restricted, logged out)
#: carried on 2026-11-18, reduced to the fields the classifier reads. The
#: raw capture is somebody's post and stays out of git.
THREADS_ERROR_ROOT = (
    "<html><script>{\"route\": {\"rootView\": {\"resource\": "
    "{\"__dr\": \"BarcelonaGeoBlockedErrorRoot.react\"}, \"props\": "
    "{\"geoBlockRuleType\": null, \"mediaPk\": \"1\"}}}}</script></html>"
)


class TestAThreadsErrorRootIsNotAStructureChange:
    """P-98, fifth instance of the `else`-branch shape (D-155/P-94): a
    Threads post its author shows only to some audiences exited 5 because
    only Instagram's error route was recognised. Rung 0 (scenario tests);
    the real-page check lives in the commit record. Asserted on error_code,
    which the pre-fix tree returns as `upstream_structure_change`."""

    def _raised(self, wired, page: str):
        from mfp.errors import MfpError

        adapter = build(wired, page)
        with pytest.raises(MfpError) as excinfo:
            adapter.probe(TH, make_context(wired))
        return excinfo.value

    def test_the_threads_error_root_is_post_unavailable_exit_3(self, wired) -> None:
        raised = self._raised(wired, THREADS_ERROR_ROOT)
        assert raised.error_code == "post_unavailable"
        assert raised.exit_code == 3
        assert raised.context["page_id"] == "BarcelonaGeoBlockedErrorRoot.react"

    def test_it_names_no_cause_it_did_not_determine(self, wired) -> None:
        detail = str(self._raised(wired, THREADS_ERROR_ROOT)).lower()
        assert "not determined" in detail
        for guessed in ("geo", "region", "deleted", "removed", "private"):
            assert guessed not in detail.replace("barcelonageoblockederrorroot", "")

    def test_a_post_page_root_is_still_a_structure_change(self, wired) -> None:
        """Negative control: a post page's resource name, nothing located."""
        page = THREADS_ERROR_ROOT.replace(
            "BarcelonaGeoBlockedErrorRoot", "BarcelonaPermalinkMobilePostColumnPage"
        )
        raised = self._raised(wired, page)
        assert raised.error_code == "upstream_structure_change"


class TestFetchDoesNotSpendProbeBudget:
    """The standing test for the §4.5-vs-§5.6 ruling (2026-08-17).

    §4.5 says every outbound action goes through the governor; §5.6, which
    is later and measured, says the transfer layer may move freely. The
    ruling went to §5.6, and the reason is not throughput: the governor's
    count is the estimate of how hard this machine has poked Meta's *page*
    endpoints, which is the surface bot detection watches. Counting file
    transfers there would make the pacing guard believe it had spent its
    hour while pulling one large carousel -- under-protecting exactly when
    traffic is heaviest. Pinned as a test because the next reader of §4.5
    will otherwise "fix" this back.
    """

    def test_transferring_media_takes_no_budget_slot(self, wired, monkeypatch) -> None:
        transferred: list[str] = []

        def fake_download_manifest(manifest, **kwargs):
            transferred.append(manifest.source.url)
            return FetchResult(
                ok=True,
                output_root=str(kwargs["output_root"]),
                items=[],
                budget=kwargs["budget"],
            )

        monkeypatch.setattr(
            "mfp.adapters.base.download_manifest", fake_download_manifest
        )
        budget = FakeBudget()
        adapter = build(wired, page())
        manifest = Manifest(
            source=ManifestSource(platform="instagram", url=IG, id="X"),
            items=[
                MediaItem(
                    index=0,
                    kind="video",
                    variants=[Variant(url=f"{CDN}/v.mp4?{SIG}", ext="mp4", height=720)],
                )
            ],
        )

        result = adapter.fetch(manifest, "best", make_context(wired, budget))

        assert transferred == [IG]
        assert budget.acquired == []
        assert result.budget.platform == "instagram"

    def test_a_missing_ffmpeg_withholds_the_mux_rendition_and_says_so(
        self, wired, monkeypatch
    ) -> None:
        """§14.1, at the layer that knows whether ffmpeg exists.

        The stub moved on 2026-09-02 and the move is the point. "Is there an
        ffmpeg" used to mean `shutil.which` inside this one module; since the
        setup panel can install one into the program's own tools directory it
        means `toolchain.resolve`, and a test still stubbing `which` here
        would have gone green against the REAL ffmpeg on the developer's
        machine -- which is exactly what it did before this line changed.

        The stub takes `binaries` because the caller now passes its own
        config to the resolver instead of reading the module-level overrides
        (the architecture review of the same day). The behaviour asserted
        below is unchanged: nothing resolves, so the mux rendition is
        withheld and said so.
        """
        monkeypatch.setattr("mfp.toolchain.resolve", lambda _name, **_: None)
        monkeypatch.setattr(
            "mfp.adapters.base.download_manifest",
            lambda manifest, **kwargs: FetchResult(
                ok=True, output_root="x", items=[], budget=kwargs["budget"]
            ),
        )
        manifest = Manifest(
            source=ManifestSource(platform="instagram", url=IG, id="X"),
            items=[
                MediaItem(
                    index=0,
                    kind="video",
                    variants=[
                        Variant(url=f"{CDN}/720.mp4?{SIG}", ext="mp4", height=720),
                        Variant(
                            url=f"{CDN}/1080.mp4?{SIG}", ext="mp4", height=1080, needs_mux=True
                        ),
                    ],
                    audio=Variant(url=f"{CDN}/a.m4a?{SIG}", ext="m4a"),
                )
            ],
        )

        build(wired, page()).fetch(manifest, "best", make_context(wired))

        assert manifest.items[0].chosen is not None
        assert manifest.items[0].chosen.height == 720
        assert manifest.degraded is True
        assert "ffmpeg_missing_progressive_only" in (manifest.degraded_reason or "")
        assert "1080p" in (manifest.degraded_reason or "")

    def test_a_configured_ffmpeg_that_does_not_exist_counts_as_missing(
        self, wired, monkeypatch
    ) -> None:
        """The case the test above could not see, because it stubbed `which`.

        Reproduced live 2026-08-17, by the method `docs/uat-m8-checklist.md`
        item 14 prescribes -- point `binaries.ffmpeg` at a path that is not
        there. A configured path was trusted for being a non-empty string, so
        `mux_available` came back True, the policy chose the 1080p video-only
        rendition, 9.8 MB transferred, and the muxer died with `[WinError 2]`:
        no file, no `degradedReason`, exit 1.

        A user who mistypes a path in `config.json` is the ordinary way into
        this, and the failure blames the download rather than the setting.

        **What this case now proves, and what it stopped proving.** There is
        one seam again: `standard_fetch` asks `toolchain.resolve` and nothing
        else, so the two stubs below are the whole world -- no managed copy,
        nothing on PATH. That is deliberately the WORST case, because the
        milder one (a mistyped path with a working ffmpeg elsewhere) no
        longer degrades anything, which is the fix the review made and
        `test_adapter_base.py` is where it is asserted. What must not change,
        and is what this test exists for, is that `mux_available` never comes
        back True merely because the setting is a non-empty string.
        """
        # The real resolver runs; only its two lookups are blinded. Stubbing
        # `toolchain.resolve` outright would make this test agree with itself
        # -- it would no longer exercise the configured branch at all.
        monkeypatch.setattr("mfp.toolchain.managed_dir", lambda: Path("C:/not-here/tools"))
        monkeypatch.setattr("mfp.toolchain.shutil.which", lambda _name: None)
        monkeypatch.setattr(
            "mfp.adapters.base.download_manifest",
            lambda manifest, **kwargs: FetchResult(
                ok=True, output_root="x", items=[], budget=kwargs["budget"]
            ),
        )
        ctx = make_context(wired)
        ctx.config.binaries.ffmpeg = "C:/not-here/ffmpeg.exe"

        manifest = Manifest(
            source=ManifestSource(platform="instagram", url=IG, id="X"),
            items=[
                MediaItem(
                    index=0,
                    kind="video",
                    variants=[
                        Variant(url=f"{CDN}/720.mp4?{SIG}", ext="mp4", height=720),
                        Variant(
                            url=f"{CDN}/1080.mp4?{SIG}", ext="mp4", height=1080, needs_mux=True
                        ),
                    ],
                    audio=Variant(url=f"{CDN}/a.m4a?{SIG}", ext="m4a"),
                )
            ],
        )

        build(wired, page()).fetch(manifest, "best", ctx)

        assert manifest.items[0].chosen.height == 720, (
            "a video-only rendition was chosen with no muxer to finish it"
        )
        assert "ffmpeg_missing_progressive_only" in (manifest.degraded_reason or "")


# --- unreachable quality must be said, not silently applied (§14.1) ----------


DASH_SEGMENTED = (
    "<MPD><Period><AdaptationSet mimeType=\\\"video/mp4\\\">"
    "<SegmentTemplate media=\\\"$Number$.m4v\\\"/>"
    "<Representation width=\\\"1920\\\" height=\\\"1080\\\" bandwidth=\\\"9914554\\\"/>"
    "</AdaptationSet></Period></MPD>"
)


def video_page_with_segmented_dash() -> str:
    return (
        '<html><script>{"d":{"media_type":2,'
        f'"video_versions":[{{"url":"{CDN}/v720.mp4?{SIG}","height":720}}],'
        f'"video_dash_manifest":"{DASH_SEGMENTED}"}}}}</script></html>'
    )


class TestUnreachableQuality:
    def test_a_segmented_higher_rendition_is_declared_not_hidden(self, wired) -> None:
        """§14.1 forbids a silent downgrade. Without this the manifest would
        offer 720p and `best` would call it best, while 1080p sat in the
        manifest unreachable by this build."""
        adapter = build(wired, video_page_with_segmented_dash())
        manifest = adapter.probe(IG, make_context(wired))

        assert manifest.degraded is True
        assert "1080" in (manifest.degraded_reason or "")
        assert "segment sequence" in (manifest.degraded_reason or "")

    def test_the_reachable_variant_is_still_offered(self, wired) -> None:
        """Declaring the gap must not mean refusing to download anything."""
        adapter = build(wired, video_page_with_segmented_dash())
        manifest = adapter.probe(IG, make_context(wired))
        assert [v.height for v in manifest.items[0].variants] == [720]

    def test_a_page_with_no_dash_manifest_is_not_marked_degraded(self, wired) -> None:
        adapter = build(wired, page(2))
        assert adapter.probe(IG, make_context(wired)).degraded is False


# --- probe-time image sizes (ADR-B1 as ruled, D-93 as implemented) -----------


def photo_carousel_page() -> str:
    """The measured Instagram photo shape: `url` only, sizes live in `stp`."""
    import json

    from tests.unit.test_extract import MEASURED_STP, efg_for, CAROUSEL_TAG

    sig = "oh=00_AYA&oe=6A7D6456&_nc_cat=110"
    payload = {
        "items": [
            {
                "media_type": 8,
                "carousel_media": [
                    {
                        "media_type": 1,
                        "image_versions2": {
                            "candidates": [
                                {
                                    "url": (
                                        "https://scontent-lax3-1.cdninstagram.com"
                                        f"/v/t51/photo{n}.heic?{sig}&stp={stp}"
                                        f"&efg={efg_for(CAROUSEL_TAG)}"
                                    )
                                }
                                for stp in MEASURED_STP
                            ]
                        },
                    }
                    for n in range(7)
                ],
            }
        ]
    }
    return f"<html><script>{json.dumps(payload)}</script></html>"


class TestProbeTimeImageSizes:
    def test_the_ruling_costs_nothing_on_the_measured_shape(
        self, wired, monkeypatch
    ) -> None:
        """ADR-B1 accepted ~42 round-trips per carousel. It needs none.

        Asserted rather than assumed: `measured_size` is replaced by
        something that records every call, and the count must be zero.
        """
        calls: list[str] = []

        import mfp.adapters.instagram.adapter as adapter_module

        monkeypatch.setattr(
            adapter_module,
            "measured_size",
            lambda url, **kw: calls.append(url) or None,
        )

        adapter = build(wired, photo_carousel_page())
        manifest = adapter.probe(IG, make_context(wired))

        assert calls == [], "the static path should have answered for every row"
        sizes = {(v.width, v.height) for item in manifest.items for v in item.variants}
        assert sizes == {(1122, 1402), (720, 900), (640, 800), (480, 600), (320, 400), (240, 300)}

    def test_probe_finishes_knowing_every_size(self, wired) -> None:
        """What the ruling actually asked for."""
        adapter = build(wired, photo_carousel_page())
        manifest = adapter.probe(IG, make_context(wired))

        assert manifest.items, "no items -- the assertion below would be vacuous"
        for item in manifest.items:
            for variant in item.variants:
                assert variant.width and variant.height

    def test_the_fallback_runs_only_for_rows_stp_could_not_answer(
        self, wired, monkeypatch
    ) -> None:
        import mfp.adapters.instagram.adapter as adapter_module

        calls: list[str] = []

        def fake(url: str, **kw):
            calls.append(url)
            return (640, 480)

        monkeypatch.setattr(adapter_module, "measured_size", fake)

        adapter = build(wired, page(2))  # candidates with no stp and no fields
        manifest = adapter.probe(IG, make_context(wired))

        assert len(calls) == 2
        assert all((v.width, v.height) == (640, 480) for v in manifest.items[0].variants)

    def test_an_unreadable_image_leaves_the_size_unknown_rather_than_guessed(
        self, wired, monkeypatch
    ) -> None:
        import mfp.adapters.instagram.adapter as adapter_module

        monkeypatch.setattr(adapter_module, "measured_size", lambda url, **kw: None)

        adapter = build(wired, page(2))
        manifest = adapter.probe(IG, make_context(wired))

        assert all(v.width is None for v in manifest.items[0].variants)

    def test_the_fallback_is_bounded_when_every_row_needs_it(
        self, wired, monkeypatch
    ) -> None:
        """Review finding, 2026-08-25. The bad case is the whole point.

        When the token grammar has moved, EVERY row lands in the fallback at
        once. Serial requests on the transfer client's 60-second read timeout
        would leave `probe` blocking for minutes with nothing on screen, so
        the loop is capped by a deadline and the rest are left unresolved and
        said to be -- an unknown size is a degradation, a probe that looks
        hung is a bug report.
        """
        import mfp.adapters.instagram.adapter as adapter_module

        # A budget already spent, rather than a fake clock: `pool.map` runs
        # `resolve` on four threads and a generator-based clock is not
        # thread-safe, so the fake would be the flaky part of the test.
        monkeypatch.setattr(adapter_module, "SIZE_BUDGET_SECONDS", -1.0)

        calls: list[str] = []

        def slow(url: str, **kw):
            calls.append(url)
            return (640, 480)

        monkeypatch.setattr(adapter_module, "measured_size", slow)

        adapter = build(wired, page(2))
        manifest = adapter.probe(IG, make_context(wired))

        assert calls == [], "the deadline did not stop the loop"
        assert all(v.width is None for v in manifest.items[0].variants)

    def test_a_fallback_that_ran_says_so_on_stderr(
        self, wired, monkeypatch, capsys
    ) -> None:
        """`logs.annotate` writes to the action LOG, not the terminal.

        A drifted grammar would otherwise be invisible to the person watching
        -- which is the one case worth seeing. The quiet path stays quiet.
        """
        import mfp.adapters.instagram.adapter as adapter_module

        monkeypatch.setattr(adapter_module, "measured_size", lambda url, **kw: (640, 480))
        build(wired, page(2)).probe(IG, make_context(wired))
        assert "image sizes:" in capsys.readouterr().err

    def test_the_free_path_says_nothing(self, wired, capsys) -> None:
        build(wired, photo_carousel_page()).probe(IG, make_context(wired))
        assert "image sizes:" not in capsys.readouterr().err

    def test_the_fallback_never_touches_the_rate_governor(
        self, wired, monkeypatch
    ) -> None:
        """D-34: a probe costs rate budget, a CDN transfer does not.

        Isolated by comparison rather than by an absolute count, because the
        governor legitimately sees one acquisition per STRATEGY attempt and
        that number is not this test's business. What is: two pages, one
        resolved entirely by `stp` and one that needs a ranged GET per row,
        must cost the governor exactly the same.
        """
        import mfp.adapters.instagram.adapter as adapter_module

        monkeypatch.setattr(adapter_module, "measured_size", lambda url, **kw: (640, 480))

        free = FakeBudget()
        build(wired, photo_carousel_page()).probe(IG, make_context(wired, free))

        paid = FakeBudget()
        build(wired, page(2)).probe(IG, make_context(wired, paid))

        assert paid.acquired == free.acquired
