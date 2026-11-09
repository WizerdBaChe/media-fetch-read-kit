"""Tests for `mfp.adapters.ytdlp` (PSM §5.1 rung 1, seed of M7).

No yt-dlp is spawned: the runner is injected. The behaviour that matters is
how it FAILS, because against Instagram failing is the expected case -- and a
rung that fails loudly enough to abandon the whole probe would defeat the
point of putting the cheap attempt first.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from pathlib import Path

from mfp.adapters import ytdlp
from mfp.adapters.base import FetchContext
from mfp.adapters.ytdlp import (
    YtDlpUnavailable,
    build_argv,
    manifest_from_dump,
    probe,
)
from mfp.captions import CAPTION_KINDS
from mfp.config import AppConfig
from mfp.errors import BudgetExhausted
from mfp.policy import apply_policy_to_manifest, parse_policy

URL = "https://www.youtube.com/watch?v=abc"

#: yt-dlp's verbatim output, captured on this machine on 2026-09-03. Every
#: row of the classification table is a real string rather than a paraphrase,
#: because the whole class of defect being fixed is a classifier ruling on
#: text nobody had looked at: the WARNING in `BILI_OK_STDERR` ends a
#: *successful* probe, and an English phrase table would have found nothing
#: in `REFUSED_STDERR`, whose reason is in the operating system's language.
#:
#: Defined here, at the top, because a `parametrize` decorator is evaluated
#: when the module is read -- a constant declared next to the test that uses
#: it would be a NameError, not a late binding.
BILI_412_STDERR = (
    "ERROR: [BiliBili] 1DemoV4ex1: Unable to download webpage: "
    "HTTP Error 412: Precondition Failed (caused by "
    "<HTTPError 412: Precondition Failed>)"
)
DNS_STDERR = (
    "ERROR: [generic] BV1: Unable to download webpage: "
    "HTTPSConnection(host='no-such-host-mfp-probe.invalid', port=443): "
    "Failed to resolve 'no-such-host-mfp-probe.invalid' "
    "([Errno 11001] getaddrinfo failed) (caused by TransportError(\"...\"))"
)
REFUSED_STDERR = (
    "ERROR: [generic] BV1: Unable to download webpage: "
    "HTTPSConnection(host='127.0.0.1', port=9): Failed to establish a new "
    "connection: [WinError 10061] 無法連線，因為目標電腦拒絕連線。 "
    "(caused by TransportError(\"...\"))"
)
BILI_OK_STDERR = (
    "WARNING: [BiliBili] Subtitles are only available when logged in. "
    "Use --cookies-from-browser or --cookies for the authentication."
)


def runner_returning(stdout: str = "", stderr: str = "", returncode: int = 0):
    def runner(argv: list[str]) -> "subprocess.CompletedProcess[str]":
        return subprocess.CompletedProcess(argv, returncode, stdout=stdout, stderr=stderr)

    return runner


def runner_raising(exc: Exception):
    def runner(argv: list[str]) -> "subprocess.CompletedProcess[str]":
        raise exc

    return runner


DUMP = {
    "id": "abc",
    "title": "A video",
    "uploader": "someone",
    "upload_date": "20260812",
    "formats": [
        {"url": "https://x/360.mp4", "width": 640, "height": 360, "ext": "mp4",
         "vcodec": "avc1", "acodec": "mp4a", "tbr": 800},
        {"url": "https://x/1080.mp4", "width": 1920, "height": 1080, "ext": "mp4",
         "vcodec": "avc1", "acodec": "none", "tbr": 4000},
    ],
}


class TestArgv:
    def test_asks_for_json_without_downloading(self) -> None:
        assert build_argv(URL) == ["yt-dlp", "--dump-json", "--no-download", URL]

    def test_honours_a_configured_executable(self) -> None:
        assert build_argv(URL, executable="C:/tools/yt-dlp.exe")[0] == "C:/tools/yt-dlp.exe"


class TestTranslation:
    def test_one_entry_becomes_one_item_with_many_variants(self) -> None:
        """yt-dlp describes one entry with many formats. Mapping formats to
        ITEMS would turn a single video into a fake carousel."""
        manifest = manifest_from_dump(DUMP, platform="youtube", url=URL)
        assert len(manifest.items) == 1
        assert len(manifest.items[0].variants) == 2

    def test_needs_mux_comes_from_the_codec_fields_not_a_guess(self) -> None:
        """A format with `acodec: "none"` is video-only; offering it as
        complete hands the user a silent movie."""
        variants = manifest_from_dump(DUMP, platform="youtube", url=URL).items[0].variants
        assert variants[0].needs_mux is False and variants[0].has_audio is True
        assert variants[1].needs_mux is True and variants[1].has_audio is False

    def test_bitrate_is_converted_from_kbps(self) -> None:
        variants = manifest_from_dump(DUMP, platform="youtube", url=URL).items[0].variants
        assert variants[0].bitrate == 800_000

    def test_source_metadata_is_carried(self) -> None:
        source = manifest_from_dump(DUMP, platform="youtube", url=URL).source
        assert (source.id, source.author, source.timestamp) == ("abc", "someone", "20260812")

    def test_a_bare_url_with_no_format_list_still_works(self) -> None:
        payload = {"id": "x", "url": "https://x/a.mp4", "ext": "mp4"}
        assert len(manifest_from_dump(payload, platform="x", url=URL).items) == 1

    def test_a_format_without_a_url_is_dropped(self) -> None:
        payload = {"id": "x", "formats": [{"width": 100}, {"url": "https://x/a.mp4"}]}
        assert len(manifest_from_dump(payload, platform="x", url=URL).items[0].variants) == 1

    def test_an_image_entry_is_not_called_a_video(self) -> None:
        payload = {"id": "x", "ext": "jpg", "url": "https://x/a.jpg", "vcodec": "none"}
        assert manifest_from_dump(payload, platform="x", url=URL).items[0].kind == "image"


class TestCaptionsUnconfirmed:
    """Q2: an empty automatic list from an extractor that empties the list for
    videos that do have captions
    (`captions.UNTRUSTWORTHY_EMPTY_CAPTIONS_EXTRACTORS`) is not the same fact
    as "this video has no captions" -- `manifest_from_dump` marks it
    unconfirmed instead of quietly picking whichever cause is convenient.
    """

    def _payload(self, **over) -> dict:
        payload = {
            "id": "abc",
            "extractor": "youtube",
            "formats": [{"url": "https://x/a.mp4", "ext": "mp4"}],
            "subtitles": {},
            "automatic_captions": {},
        }
        payload.update(over)
        return payload

    def test_youtube_empty_automatic_no_manual_and_a_language_asked_sets_the_flag(
        self,
    ) -> None:
        manifest = manifest_from_dump(
            self._payload(), platform="youtube", url=URL, caption_language="orig"
        )
        assert manifest.captions_unconfirmed is True

    def test_the_same_payload_with_no_language_asked_is_not_flagged(self) -> None:
        """Negative control: nobody asked for captions, so there is nothing
        to be unsure about. Same payload as the positive case above, only
        `caption_language` is missing."""
        manifest = manifest_from_dump(self._payload(), platform="youtube", url=URL)
        assert manifest.captions_unconfirmed is False

    def test_a_non_youtube_extractor_never_flags(self) -> None:
        """Negative control: BiliBili is not in
        `UNTRUSTWORTHY_EMPTY_CAPTIONS_EXTRACTORS`, so an empty automatic list there
        really does mean none."""
        manifest = manifest_from_dump(
            self._payload(extractor="BiliBili"),
            platform="bilibili",
            url=URL,
            caption_language="orig",
        )
        assert manifest.captions_unconfirmed is False

    def test_automatic_tracks_present_is_not_unconfirmed(self) -> None:
        """Negative control: a populated automatic list is a normal answer
        -- captions may still go unchosen for an unrelated reason (no
        saveable format, wrong language), but that is not the P-84
        ambiguity this flag exists for."""
        manifest = manifest_from_dump(
            self._payload(
                automatic_captions={
                    "en": [{"ext": "json3", "url": "https://x/en.json3"}]
                }
            ),
            platform="youtube",
            url=URL,
            caption_language="orig",
        )
        assert manifest.captions_unconfirmed is False


class TestFailureModes:
    def test_a_missing_binary_is_unavailable_not_a_crash(self) -> None:
        with pytest.raises(YtDlpUnavailable, match="could not run"):
            probe(URL, platform="youtube", runner=runner_raising(FileNotFoundError("nope")))

    def test_a_timeout_is_unavailable(self) -> None:
        with pytest.raises(YtDlpUnavailable):
            probe(
                URL,
                platform="youtube",
                runner=runner_raising(subprocess.TimeoutExpired("yt-dlp", 45)),
            )

    def test_a_non_zero_exit_reports_the_last_stderr_line(self) -> None:
        runner = runner_returning(stderr="WARNING: x\nERROR: Unsupported URL", returncode=1)
        with pytest.raises(YtDlpUnavailable, match="Unsupported URL"):
            probe(URL, platform="instagram", runner=runner)

    def test_a_non_zero_exit_with_no_output_still_reports_something(self) -> None:
        with pytest.raises(YtDlpUnavailable, match="no output"):
            probe(URL, platform="instagram", runner=runner_returning(returncode=1))

    def test_unparseable_stdout_is_unavailable(self) -> None:
        with pytest.raises(YtDlpUnavailable, match="no parseable JSON"):
            probe(URL, platform="youtube", runner=runner_returning(stdout="not json"))

    def test_empty_stdout_is_unavailable(self) -> None:
        with pytest.raises(YtDlpUnavailable, match="no parseable JSON"):
            probe(URL, platform="youtube", runner=runner_returning(stdout=""))

    def test_a_json_array_is_refused(self) -> None:
        with pytest.raises(YtDlpUnavailable, match="expected an object"):
            probe(URL, platform="youtube", runner=runner_returning(stdout="[1, 2]"))

    def test_a_payload_with_no_usable_format_is_unavailable(self) -> None:
        """Returning an empty Manifest would let the strategy chain stop on a
        rung that found nothing."""
        runner = runner_returning(stdout=json.dumps({"id": "x", "formats": []}))
        with pytest.raises(YtDlpUnavailable, match="no downloadable formats"):
            probe(URL, platform="youtube", runner=runner)

    def test_it_is_not_an_mfp_error(self) -> None:
        """At rung 1 this is a normal outcome the caller records and moves
        past. A taxonomy error would invite surfacing it as a probe failure."""
        from mfp.errors import MfpError

        assert not issubclass(YtDlpUnavailable, MfpError)


class TestSuccess:
    def test_returns_a_manifest_on_a_clean_run(self) -> None:
        manifest = probe(URL, platform="youtube", runner=runner_returning(stdout=json.dumps(DUMP)))
        assert manifest.source.id == "abc"
        assert len(manifest.items[0].variants) == 2

    def test_reads_only_the_first_line_so_a_playlist_cannot_smuggle_entries(self) -> None:
        """--dump-json prints one object per line for a playlist. Quietly
        expanding one would be the account-crawl D-2 forbids."""
        two = json.dumps(DUMP) + "\n" + json.dumps({"id": "second", "formats": []})
        manifest = probe(URL, platform="youtube", runner=runner_returning(stdout=two))
        assert manifest.source.id == "abc"


# --- the adapter (M7 class, wired into the registry by M8) -------------------


class _BudgetSpy:
    """Records `acquire` and answers `snapshot` -- the two calls the adapter
    and the shared transfer path make on a governor."""

    def __init__(self) -> None:
        self.acquired: list[str] = []

    def acquire(self, platform: str) -> None:
        self.acquired.append(platform)

    def snapshot(self, platform: str):
        from mfp.models import BudgetSnapshot

        return BudgetSnapshot(
            platform=platform,
            requests_used_hour=0,
            requests_remaining_hour=300,
            requests_used_run=0,
            requests_remaining_run=100,
        )


def _Ctx(**overrides) -> FetchContext:
    """A real `FetchContext` with a spying budget, not a stand-in for one.

    What this replaces was a hand-written class listing the fields the
    adapter reads. It broke -- eight tests at once -- the day `FetchContext`
    grew `caption_language`, and it would have gone on breaking: a fake that
    has to be kept in step with a dataclass is a fixture that is one edit
    away from being wrong in the other, quieter direction (P-76).

    `post_dir` stays None, which is the download-tree layout and what
    `fetch` means; `brief` and `stack` set it (D-143), and nothing about
    yt-dlp's transfer path changes either way.
    """
    return FetchContext(
        budget=_BudgetSpy(),  # type: ignore[arg-type]
        config=AppConfig(),
        output_root="D:/out",
        **overrides,
    )


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.youtube.com/watch?v=abc", True),
        ("https://x.com/u/status/1", True),
        ("https://www.bilibili.com/video/BV1", True),
        ("https://some-site.example/a/b", True),  # O-10: generic goes to yt-dlp
        ("https://www.instagram.com/p/ABC/", False),  # the browser chain owns this
    ],
)
def test_the_adapter_claims_exactly_the_non_meta_platforms(url: str, expected: bool) -> None:
    from mfp.adapters.ytdlp import YtDlpAdapter

    assert YtDlpAdapter().matches(url) is expected


def test_probing_takes_one_budget_slot_under_the_detected_platform() -> None:
    """yt-dlp holds the socket, not this process -- which does not change how
    the platform experienced the request."""
    from mfp.adapters.ytdlp import YtDlpAdapter

    ctx = _Ctx()
    adapter = YtDlpAdapter(probe_fn=lambda url, *, platform, **_: manifest_from_dump(
        {"id": "abc", "formats": [{"url": "https://cdn/a.mp4", "ext": "mp4"}]},
        platform=platform,
        url=url,
    ))

    manifest = adapter.probe(URL, ctx)

    assert ctx.budget.acquired == ["youtube"]
    assert manifest.source.platform == "youtube"


def test_a_missing_binary_is_a_dependency_error_not_a_structure_change() -> None:
    """Exit 6 is actionable in one command; exit 5 tells the reader to go
    rewrite an extractor. Collapsing them sends them to the wrong place."""
    from mfp.adapters.ytdlp import YtDlpAdapter, YtDlpMissing
    from mfp.errors import DependencyMissingError

    def missing(url, *, platform, **_):
        raise YtDlpMissing("could not run yt-dlp")

    with pytest.raises(DependencyMissingError):
        YtDlpAdapter(probe_fn=missing).probe(URL, _Ctx())  # type: ignore[arg-type]


def test_yt_dlp_running_and_finding_nothing_is_a_structure_change() -> None:
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.errors import UpstreamStructureChange

    def empty(url, *, platform, **_):
        raise YtDlpUnavailable("no downloadable formats")

    with pytest.raises(UpstreamStructureChange):
        YtDlpAdapter(probe_fn=empty).probe(URL, _Ctx())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "stderr,expected_code",
    [
        (BILI_412_STDERR, "rate_limited"),
        (DNS_STDERR, "upstream_unreachable"),
        ("ERROR: [twitter] 1: No video could be found in this tweet", "no_media_in_post"),
        ("ERROR: Unable to extract initial state", "upstream_structure_change"),
    ],
)
def test_the_adapter_reports_the_class_the_stderr_names(
    stderr: str, expected_code: str
) -> None:
    """The user-visible half of D-155.

    Reported 2026-09-03: a Bilibili link failed with 412 and the product said
    「頁面結構改變，無法解析」, so the user concluded the URL they had copied
    was the wrong KIND of URL and switched to the 分享 button. Both URLs
    normalise to the same string; the difference was the minute. An error
    message that names a cause it does not know does not merely fail to help,
    it sends people to fix the wrong thing.
    """
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.errors import MfpError

    def failing(url, *, platform, **_):
        raise YtDlpUnavailable("yt-dlp exited 1", stderr=stderr)

    with pytest.raises(MfpError) as caught:
        YtDlpAdapter(probe_fn=failing).probe(
            "https://www.bilibili.com/video/BV1", _Ctx()
        )
    assert caught.value.error_code == expected_code


def test_no_media_from_yt_dlp_does_not_claim_the_post_was_read() -> None:
    """P-88: "no media" is not a diagnosis.

    On X, `fetch` and `probe` never open the page, so when yt-dlp says "No
    video could be found" the program has heard only the extractor's guest
    request -- not seen the post. A text-only post, a photo-only post and one
    X shows only to logged-in viewers all produce that same line, so the
    message may state what yt-dlp said and no more. It once opened with
    "was read successfully", which sent a reader to conclude the post had
    no video at all.
    """
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.errors import NoMediaInPost

    said = "ERROR: [twitter] 1: No video could be found in this tweet"

    def failing(url, *, platform, **_):
        # The real one folds the last stderr line into its message (see
        # `TestFailureModes`); a fake that omits it cannot show the line survives.
        raise YtDlpUnavailable(f"yt-dlp exited 1: {said}", stderr=said)

    with pytest.raises(NoMediaInPost) as caught:
        YtDlpAdapter(probe_fn=failing).probe("https://x.com/u/status/1", _Ctx())
    message = str(caught.value)
    assert "read successfully" not in message
    assert "No video could be found in this tweet" in message


def test_a_failure_with_no_stderr_still_classifies_from_its_message() -> None:
    """`probe` has three raise sites that carry no stderr -- unparseable
    stdout, a non-object payload, no usable format. All three are OUR parse
    failing on a response yt-dlp got fine, which is the definition of
    `upstream_structure_change`, so the fallback must not lose them."""
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.errors import UpstreamStructureChange

    def unparseable(url, *, platform, **_):
        raise YtDlpUnavailable("yt-dlp produced no parseable JSON")

    with pytest.raises(UpstreamStructureChange):
        YtDlpAdapter(probe_fn=unparseable).probe(URL, _Ctx())  # type: ignore[arg-type]


def test_the_missing_binary_error_is_still_caught_by_the_instagram_chain() -> None:
    """`YtDlpMissing` is a subclass precisely so rung 1 of the Instagram
    chain keeps swallowing it and moving on to Chrome."""
    from mfp.adapters.ytdlp import YtDlpMissing

    assert issubclass(YtDlpMissing, YtDlpUnavailable)


# --- Q2: the caption-retry gate on `YtDlpAdapter.probe` ----------------------


def _unconfirmed_manifest():
    """A youtube payload whose empty automatic list cannot be told apart
    from a refusal (P-84) -- `captions_unconfirmed` is True on this one."""
    return manifest_from_dump(
        {
            "id": "abc",
            "extractor": "youtube",
            "formats": [{"url": "https://x/a.mp4", "ext": "mp4"}],
            "subtitles": {},
            "automatic_captions": {},
        },
        platform="youtube",
        url=URL,
        caption_language="orig",
    )


def _confirmed_manifest():
    """A youtube payload that resolves a real caption sidecar -- a complete,
    confirmed answer, whether or not it is the second read of a retry."""
    return manifest_from_dump(
        {
            "id": "abc",
            "extractor": "youtube",
            "formats": [{"url": "https://x/a.mp4", "ext": "mp4"}],
            "subtitles": {},
            "automatic_captions": {
                "en-orig": [{"ext": "srt", "url": "https://x/en.srt"}]
            },
        },
        platform="youtube",
        url=URL,
        caption_language="orig",
    )


class _BudgetSpyExhaustedOnSecondAcquire(_BudgetSpy):
    """Raises on the SECOND `.acquire` call only -- the retry's lookup-bucket
    slot, never the probe's own first acquire under the platform bucket."""

    def acquire(self, platform: str) -> None:
        self.acquired.append(platform)
        if len(self.acquired) == 2:
            raise BudgetExhausted(f"no budget left for {platform}")


def test_an_unconfirmed_manifest_is_retried_once_and_a_confirmed_second_read_wins() -> None:
    """The core property: one re-read, paid for on the lookup bucket, and
    the retry's own manifest wins once it settles the question."""
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.config import lookup_bucket

    calls: list[str] = []

    def probe_fn(url, *, platform, **_):
        calls.append(platform)
        return _unconfirmed_manifest() if len(calls) == 1 else _confirmed_manifest()

    ctx = _Ctx()
    manifest = YtDlpAdapter(probe_fn=probe_fn).probe(URL, ctx)

    assert len(calls) == 2
    assert manifest.captions_unconfirmed is False
    assert any(s.kind in CAPTION_KINDS for i in manifest.items for s in i.sidecars)
    assert ctx.budget.acquired == ["youtube", lookup_bucket("youtube")]


def test_two_unconfirmed_reads_stop_after_exactly_one_retry() -> None:
    """Negative control on the loop shape: still unconfirmed on the second
    read, the adapter tries a THIRD time never -- exactly two probe calls,
    and the flag stays True on the manifest it hands back."""
    from mfp.adapters.ytdlp import YtDlpAdapter

    calls: list[str] = []

    def probe_fn(url, *, platform, **_):
        calls.append(platform)
        return _unconfirmed_manifest()

    manifest = YtDlpAdapter(probe_fn=probe_fn).probe(URL, _Ctx())

    assert len(calls) == 2
    assert manifest.captions_unconfirmed is True


def test_a_confirmed_first_read_never_retries() -> None:
    """Negative control: the common case. A first read that already
    resolved a caption track calls `probe_fn` exactly once -- no lookup
    slot spent asking a question already answered."""
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.config import lookup_bucket

    calls: list[str] = []

    def probe_fn(url, *, platform, **_):
        calls.append(platform)
        return _confirmed_manifest()

    ctx = _Ctx()
    manifest = YtDlpAdapter(probe_fn=probe_fn).probe(URL, ctx)

    assert len(calls) == 1
    assert manifest.captions_unconfirmed is False
    assert lookup_bucket("youtube") not in ctx.budget.acquired


def test_budget_exhausted_on_the_retry_returns_the_first_manifest() -> None:
    """Negative control: the retry must never fail the probe. A governor
    that has no lookup slot left is caught, and the caller gets the first
    (unconfirmed) manifest back rather than an exception."""
    from mfp.adapters.ytdlp import YtDlpAdapter

    calls: list[str] = []

    def probe_fn(url, *, platform, **_):
        calls.append(platform)
        return _unconfirmed_manifest()

    ctx = FetchContext(
        budget=_BudgetSpyExhaustedOnSecondAcquire(),  # type: ignore[arg-type]
        config=AppConfig(),
        output_root="D:/out",
    )
    manifest = YtDlpAdapter(probe_fn=probe_fn).probe(URL, ctx)

    assert len(calls) == 1  # the retry never reached `_probe`
    assert manifest.captions_unconfirmed is True


def test_an_unreachable_platform_on_the_retry_returns_the_first_manifest() -> None:
    """The retry reached `_probe` and the platform failed there -- a classified
    error the spec's first list did not name. The probe that already succeeded
    still wins."""
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.errors import UpstreamUnreachable

    calls: list[str] = []

    def probe_fn(url, *, platform, **_):
        calls.append(platform)
        if len(calls) == 2:
            raise UpstreamUnreachable("connection reset on the retry")
        return _unconfirmed_manifest()

    manifest = YtDlpAdapter(probe_fn=probe_fn).probe(URL, _Ctx())

    assert len(calls) == 2
    assert manifest.captions_unconfirmed is True


def test_fetch_goes_through_the_shared_transfer_path(monkeypatch, tmp_path) -> None:
    from mfp.adapters.ytdlp import YtDlpAdapter
    from mfp.models import FetchResult

    seen: dict[str, object] = {}

    def fake_download_manifest(manifest, **kwargs):
        seen.update(kwargs)
        return FetchResult(ok=True, output_root="x", items=[], budget=kwargs["budget"])

    monkeypatch.setattr("mfp.adapters.base.download_manifest", fake_download_manifest)

    ctx = _Ctx()
    manifest = manifest_from_dump(
        {"id": "abc", "formats": [{"url": "https://cdn/a.mp4", "ext": "mp4"}]},
        platform="youtube",
        url=URL,
    )

    result = YtDlpAdapter().fetch(manifest, "best", ctx)

    assert result.ok is True
    assert ctx.budget.acquired == [], "a CDN transfer takes no budget slot (D-34)"
    assert seen["budget"].platform == "youtube"


def test_a_video_only_format_is_withheld_because_no_audio_url_was_recorded() -> None:
    """The declared ceiling of this build: `manifest_from_dump` marks
    video-only formats needsMux from yt-dlp's own codec fields but records no
    second stream, so `best` means the best COMBINED format. Declared, not
    silent -- that is the whole of §14.1."""
    from mfp.policy import NO_AUDIO_TRACK_REASON, apply_policy_to_manifest

    manifest = manifest_from_dump(
        {
            "id": "abc",
            "formats": [
                {"url": "https://cdn/720.mp4", "ext": "mp4", "height": 720,
                 "vcodec": "avc1", "acodec": "mp4a"},
                {"url": "https://cdn/2160.mp4", "ext": "mp4", "height": 2160,
                 "vcodec": "avc1", "acodec": "none"},
            ],
        },
        platform="youtube",
        url=URL,
    )

    apply_policy_to_manifest(manifest, "best", mux_available=True)

    assert manifest.items[0].chosen is not None
    assert manifest.items[0].chosen.height == 720
    assert manifest.degraded is True
    assert NO_AUDIO_TRACK_REASON in (manifest.degraded_reason or "")


# --- M10: a format list is not a quality menu --------------------------------
#
# The fixture is a real `--dump-json` capture (33 rows, 4K upload) with the
# signed URLs replaced -- they expire in hours and are a kilobyte each. Every
# number asserted below was measured against the live payload first, so a
# test that starts failing means the shape changed, not that the numbers were
# invented.

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "ytdlp" / "youtube-4k-formats.json"


@pytest.fixture
def youtube_4k() -> dict:
    if not FIXTURE.exists():
        pytest.skip("needs a captured third-party format list (not shipped in this kit)")
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_the_capture_still_has_the_shape_these_tests_are_about(youtube_4k: dict) -> None:
    """The positive control for everything below (P-28).

    If the fixture stopped containing storyboards, audio-only rows and
    video-only renditions, every assertion after this would pass by having
    nothing to exclude.
    """
    kinds = [ytdlp.classify_row(row) for row in youtube_4k["formats"]]
    assert kinds.count(ytdlp.ROW_STORYBOARD) == 4
    assert kinds.count(ytdlp.ROW_AUDIO) == 6
    assert kinds.count(ytdlp.ROW_MEDIA) == 23
    assert any(row.get("height") == 2160 for row in youtube_4k["formats"])


def test_a_storyboard_sheet_never_becomes_a_rendition(youtube_4k: dict) -> None:
    """They carry a real width and height -- 320x180 -- so nothing about a
    `Variant` would have marked them as unusable once translated."""
    manifest = ytdlp.manifest_from_dump(youtube_4k, platform="youtube", url="u")
    assert not [v for v in manifest.items[0].variants if v.ext == "mhtml"]
    assert ("storyboard", 4) in [(e.reason, e.count) for e in manifest.excluded]


def test_an_audio_stream_is_never_offered_as_a_video_quality(youtube_4k: dict) -> None:
    """Measured before the fix: `smallest` returned itag 139, an `.m4a`.

    It sorts to the bottom of `(height, bitrate, width)` because an audio row
    has no height at all, which is exactly where `smallest` looks.
    """
    manifest = ytdlp.manifest_from_dump(youtube_4k, platform="youtube", url="u")
    apply_policy_to_manifest(manifest, parse_policy("smallest"), mux_available=True)
    chosen = manifest.items[0].chosen
    assert chosen is not None
    assert chosen.ext != "m4a"
    assert chosen.height, "a video rendition has a height"


def test_the_highest_rendition_is_reachable_at_all(youtube_4k: dict) -> None:
    """M10 4b, and the whole point of pairing the audio track.

    Measured before the fix: `best` on this 3840x2160 upload returned
    640x360, because `item.audio` was None, so `withholding_reason` reported
    `no_audio_track_progressive_only` for all 22 video-only rows and the one
    progressive format was the only survivor.
    """
    manifest = ytdlp.manifest_from_dump(youtube_4k, platform="youtube", url="u")
    assert manifest.items[0].audio is not None
    apply_policy_to_manifest(manifest, parse_policy("best"), mux_available=True)
    chosen = manifest.items[0].chosen
    assert chosen is not None
    assert (chosen.width, chosen.height) == (3840, 2160)
    assert chosen.needs_mux, "the 4K rendition is video-only bytes, by definition"
    assert not manifest.degraded, "nothing was withheld, so nothing to declare"


def test_the_paired_track_shares_the_containers_family(youtube_4k: dict) -> None:
    """`download.py` picks its ffmpeg muxer from the DESTINATION extension,
    so an `.mp4` video with a `.webm` audio track is a mux that fails after
    both transfers have already been paid for."""
    manifest = ytdlp.manifest_from_dump(youtube_4k, platform="youtube", url="u")
    item = manifest.items[0]
    assert item.audio is not None
    families = {ytdlp._family(v.ext) for v in item.variants if v.needs_mux}
    assert families == {ytdlp._family(item.audio.ext)}


def test_without_ffmpeg_the_ceiling_is_declared_not_silently_applied(
    youtube_4k: dict,
) -> None:
    """The behaviour §14.1 already had, re-checked because M10 is what makes
    the withheld renditions worth having: on a machine with no muxer this
    still falls back to the progressive format AND says so."""
    manifest = ytdlp.manifest_from_dump(youtube_4k, platform="youtube", url="u")
    apply_policy_to_manifest(manifest, parse_policy("best"), mux_available=False)
    chosen = manifest.items[0].chosen
    assert chosen is not None and not chosen.needs_mux
    assert manifest.degraded
    assert "2160p" in (manifest.degraded_reason or "")


def test_a_fragmented_rendition_is_not_offered() -> None:
    """`download.py` moves one URL with byte ranges. An `m3u8_native` row
    names a playlist of fragments, and offering it would be a transfer that
    fails once the bytes are already spent."""
    payload = {
        "id": "x",
        "formats": [
            {"url": "https://e.invalid/a.m3u8", "protocol": "m3u8_native",
             "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 1080},
            {"url": "https://e.invalid/b.mp4", "protocol": "https",
             "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 720},
        ],
    }
    manifest = ytdlp.manifest_from_dump(payload, platform="youtube", url="u")
    assert [v.height for v in manifest.items[0].variants] == [720]
    assert ("segmented", 1) in [(e.reason, e.count) for e in manifest.excluded]


def test_an_extractor_that_reports_no_codecs_still_produces_a_rendition() -> None:
    """The bare-`url` shape. Classifying it as unusable would have silently
    broken every generic site this adapter reaches -- which is most of them."""
    payload = {"id": "x", "url": "https://e.invalid/v.mp4", "ext": "mp4"}
    manifest = ytdlp.manifest_from_dump(payload, platform="generic", url="u")
    assert len(manifest.items[0].variants) == 1
    assert manifest.excluded == []


def test_nothing_is_excluded_when_the_source_offers_only_renditions() -> None:
    """The other half of the calibration: a clean payload must report an
    empty `excluded`, or the field means nothing when it is non-empty."""
    payload = {
        "id": "x",
        "formats": [
            {"url": "https://e.invalid/a.mp4", "protocol": "https", "ext": "mp4",
             "vcodec": "avc1", "acodec": "mp4a", "height": 720},
            {"url": "https://e.invalid/b.mp4", "protocol": "https", "ext": "mp4",
             "vcodec": "avc1", "acodec": "mp4a", "height": 360},
        ],
    }
    manifest = ytdlp.manifest_from_dump(payload, platform="youtube", url="u")
    assert manifest.excluded == []
    assert manifest.items[0].audio is None, "nothing here needs a second stream"


# --- request headers the source says a URL needs -----------------------------
#
# Measured 2026-08-19 with the CDN mirror held constant:
#   upos-sz-mirrorcosov.bilivideo.com, our UA only          -> 403
#   same URL, UA + Referer                                  -> 206
#   same URL, yt-dlp's full header set minus Referer        -> 403
# Every audio format in a Bilibili manifest sits on that mirror, so without
# this the platform cannot be transferred at all.


def _payload_with_headers(headers: object) -> dict:
    return {
        "id": "x",
        "formats": [
            {
                "url": "https://e.invalid/a.mp4",
                "protocol": "https",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "mp4a",
                "height": 720,
                "http_headers": headers,
            }
        ],
    }


def test_the_referer_the_source_asked_for_is_carried() -> None:
    manifest = ytdlp.manifest_from_dump(
        _payload_with_headers({"Referer": "https://www.bilibili.com/video/BV1x/"}),
        platform="bilibili",
        url="u",
    )
    variant = manifest.items[0].variants[0]
    assert variant.request_headers == {"Referer": "https://www.bilibili.com/video/BV1x/"}


def test_a_cookie_is_never_carried() -> None:
    """D-2: this tool carries no credentials and never acts as a logged-in
    user. A source that offers one must not be able to make us send it."""
    manifest = ytdlp.manifest_from_dump(
        _payload_with_headers({"Cookie": "SESSDATA=secret", "Referer": "https://b.invalid/"}),
        platform="bilibili",
        url="u",
    )
    carried = manifest.items[0].variants[0].request_headers or {}
    assert "Cookie" not in carried
    assert carried == {"Referer": "https://b.invalid/"}


def test_a_range_from_the_source_is_never_carried() -> None:
    """The transfer owns the Range. A source that could narrow it could
    truncate a resume into a file whose header still parses."""
    manifest = ytdlp.manifest_from_dump(
        _payload_with_headers({"Range": "bytes=0-1023", "Referer": "https://b.invalid/"}),
        platform="bilibili",
        url="u",
    )
    assert "Range" not in (manifest.items[0].variants[0].request_headers or {})


# --- danmaku ------------------------------------------------------------------
#
# Measured on b23.tv/DemoB23: 1068 entries, 110,129 bytes, each
# `<d p="737.32,...">text</d>` where the first field is the appearance time
# in seconds. The timeline is the source's, not something reconstructed here.


def test_the_probe_asks_for_danmaku_only_on_bilibili() -> None:
    """`--dump-json` alone reports `subtitles: {}`; the flags cost an extra
    request. Spending one on every YouTube probe to serve a Bilibili
    feature would be a request we do not need (D-33)."""
    bilibili = ytdlp.build_argv("u", platform="bilibili")
    youtube = ytdlp.build_argv("u", platform="youtube")

    assert "--write-subs" in bilibili and "danmaku" in bilibili
    assert "--write-subs" not in youtube
    # The URL stays last in both, or yt-dlp reads it as a flag argument.
    assert bilibili[-1] == "u" and youtube[-1] == "u"


def test_the_danmaku_track_becomes_a_sidecar() -> None:
    payload = {
        "id": "x",
        "formats": [
            {"url": "https://e.invalid/a.mp4", "protocol": "https", "ext": "mp4",
             "vcodec": "avc1", "acodec": "mp4a", "height": 720},
        ],
        "subtitles": {"danmaku": [{"url": "https://comment.bilibili.com/10000000001.xml",
                                   "ext": "xml"}]},
    }
    manifest = ytdlp.manifest_from_dump(payload, platform="bilibili", url="u")

    (sidecar,) = manifest.items[0].sidecars
    assert sidecar.kind == "danmaku"
    assert sidecar.ext == "xml"
    assert sidecar.url.endswith(".xml")
    # It is NOT a rendition and must never reach the quality picker.
    assert all("comment.bilibili.com" not in v.url for v in manifest.items[0].variants)


def test_a_login_gated_subtitle_track_is_not_reached_for() -> None:
    """Bilibili's real CC subtitles need an account (yt-dlp says so), and
    D-2 says this tool never logs in. Only `danmaku` is read."""
    payload = {
        "id": "x",
        "formats": [
            {"url": "https://e.invalid/a.mp4", "protocol": "https", "ext": "mp4",
             "vcodec": "avc1", "acodec": "mp4a", "height": 720},
        ],
        "subtitles": {"zh-Hans": [{"url": "https://e.invalid/cc.json", "ext": "json"}]},
    }
    manifest = ytdlp.manifest_from_dump(payload, platform="bilibili", url="u")

    assert manifest.items[0].sidecars == []


def test_no_danmaku_means_no_sidecar() -> None:
    payload = {
        "id": "x",
        "formats": [
            {"url": "https://e.invalid/a.mp4", "protocol": "https", "ext": "mp4",
             "vcodec": "avc1", "acodec": "mp4a", "height": 720},
        ],
    }
    manifest = ytdlp.manifest_from_dump(payload, platform="youtube", url="u")

    assert manifest.items[0].sidecars == []


# --- a post that simply has no media (O-10) -----------------------------------


@pytest.mark.parametrize(
    "stderr,expected",
    [
        # no media -- the O-10 rows, unchanged in meaning
        ("ERROR: [twitter] 123: No video could be found in this tweet", "no_media"),
        ("ERROR: [twitter] 123: There's no video in this tweet.", "no_media"),
        # the platform refused on purpose
        (BILI_412_STDERR, "rate_limited"),
        ("ERROR: [x] 1: HTTP Error 429: Too Many Requests", "rate_limited"),
        # the platform never answered, or answered with its own fault
        (DNS_STDERR, "unreachable"),
        (REFUSED_STDERR, "unreachable"),
        ("ERROR: [youtube] a: HTTP Error 503: Service Unavailable", "unreachable"),
        # the honest residual: still `upstream_structure_change`
        ("ERROR: Unable to extract initial state", "unknown"),
        ("yt-dlp produced no parseable JSON", "unknown"),
        ("ERROR: This video may be deleted or geo-restricted", "unknown"),
        ("", "unknown"),
    ],
)
def test_a_failure_is_classified_from_what_yt_dlp_actually_printed(
    stderr: str, expected: str
) -> None:
    """Calibrated in both directions on purpose.

    A classifier that answers `unknown` to everything scores perfectly on a
    table of only-positive cases, and a classifier that answers
    `rate_limited` to everything scores perfectly on a table of only-negative
    ones. The last four rows are the ones that have to keep failing to match.
    """
    assert ytdlp.classify_failure(stderr) == expected


def test_a_warning_from_a_successful_probe_never_classifies_a_failure() -> None:
    """The severity filter, as its own case.

    Every Bilibili probe that WORKS ends with the line below. If it were ever
    allowed into classification, one plausible-looking phrase table entry
    ("logged in") would turn every Bilibili failure into a login wall -- and
    D-2 means this tool would then be telling users to do the one thing it
    exists to avoid.
    """
    assert ytdlp.classify_failure(BILI_OK_STDERR) == "unknown"
    mixed = f"{BILI_412_STDERR}\n{BILI_OK_STDERR}"
    assert ytdlp.classify_failure(mixed) == "rate_limited"
    assert ytdlp._error_lines(mixed) == [BILI_412_STDERR]


def test_the_reason_shown_to_a_human_is_the_error_line_not_the_last_line() -> None:
    """`stderr[-1]` was the message for a year. yt-dlp is free to print a
    warning after the error that killed it, and quoting the warning as the
    reason sends the reader to debug the wrong thing."""
    completed = subprocess.CompletedProcess(
        args=["yt-dlp"], returncode=1, stdout="", stderr=f"{BILI_412_STDERR}\n{BILI_OK_STDERR}\n"
    )
    with pytest.raises(ytdlp.YtDlpUnavailable) as caught:
        ytdlp.probe("https://www.bilibili.com/video/BV1", platform="bilibili", runner=lambda a: completed)
    assert "412" in str(caught.value)
    assert "logged in" not in str(caught.value)
    assert caught.value.stderr.count("\n") == 2, "the WHOLE stderr is carried for classification"


@pytest.mark.parametrize("headers", [None, {}, "not-a-dict", {"Referer": ""}])
def test_nothing_to_carry_stays_none_not_empty(headers: object) -> None:
    """`None`, not `{}`: a manifest for a platform that needs no headers --
    which is every platform measured before Bilibili -- must serialize
    exactly as it did before this field existed."""
    manifest = ytdlp.manifest_from_dump(
        _payload_with_headers(headers), platform="youtube", url="u"
    )
    assert manifest.items[0].variants[0].request_headers is None


# --- P-49: which audio track, on a video that publishes several -------------
#
# The defect these cover was not a wrong rule, it was a MISSING FIELD. The
# picker took the highest bitrate; every dub of a YouTube video ships at the
# original's bitrate, so on the captured talk that was a 21-way tie broken by
# list order -- and YouTube enumerates `[ar]` first. An Arabic AI dub of an
# English talk landed in the archive with English subtitles beside it, and
# nothing on disk could say a choice had been made at all.

MULTI_DUB_FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "ytdlp" / "youtube-multi-dub-formats.json"
)


@pytest.fixture
def youtube_multi_dub() -> dict:
    if not MULTI_DUB_FIXTURE.exists():
        pytest.skip("needs a captured third-party format list (not shipped in this kit)")
    return json.loads(MULTI_DUB_FIXTURE.read_text(encoding="utf-8"))


def test_the_multi_dub_capture_still_has_the_tie_these_tests_are_about(
    youtube_multi_dub: dict,
) -> None:
    """The positive control (P-28). Every assertion below is about a tie
    that language has to break -- so if the capture ever stopped containing
    one, they would all pass by having nothing to get wrong.
    """
    rows = [
        row for row in youtube_multi_dub["formats"] if str(row["format_id"]).startswith("140-")
    ]
    assert len(rows) == 21, "the 21-way tie is the fixture's whole point"
    assert len({row["tbr"] for row in rows}) == 1, "bitrate must not separate them"
    assert rows[0]["language"] == "ar", "the dub must still be enumerated first"
    originals = [row for row in rows if row["language_preference"] == 10]
    assert [row["language"] for row in originals] == ["en-US"]


def test_the_original_audio_wins_over_a_dub_enumerated_first(
    youtube_multi_dub: dict,
) -> None:
    """The field failure, reproduced. Before the fix this returned `140-0`
    -- Arabic -- for a talk given in English."""
    manifest = ytdlp.manifest_from_dump(youtube_multi_dub, platform="youtube", url="u")
    track = manifest.items[0].audio
    assert track.language == "en-US"
    assert track.is_original is True


def test_the_manifest_records_which_language_it_took(youtube_multi_dub: dict) -> None:
    """A picker that chooses well is not the same as an archive that can
    say what it chose. The first failure was invisible for a year because
    the model had no word for this."""
    manifest = ytdlp.manifest_from_dump(youtube_multi_dub, platform="youtube", url="u")
    payload = json.loads(manifest.model_dump_json(by_alias=True))
    assert payload["items"][0]["audio"]["language"] == "en-US"
    assert payload["items"][0]["audio"]["isOriginal"] is True


@pytest.mark.parametrize(
    ("asked", "expected"),
    [("ja", "ja"), ("ko", "ko"), ("pt", "pt-BR"), ("de", "de-DE")],
)
def test_a_dub_can_be_asked_for_on_purpose(
    youtube_multi_dub: dict, asked: str, expected: str
) -> None:
    """`pt` takes `pt-BR`: a request is honoured at the granularity it was
    made. Wanting a dub is legitimate -- getting one you did not ask for is
    the defect."""
    manifest = ytdlp.manifest_from_dump(
        youtube_multi_dub, platform="youtube", url="u", audio_language=asked
    )
    track = manifest.items[0].audio
    assert track.language == expected
    assert track.is_original is False


def test_asking_for_a_language_nobody_offers_falls_back_to_the_original(
    youtube_multi_dub: dict,
) -> None:
    """Refusing the whole download over an unavailable dub would be worse
    than the fallback. The manifest still records what was actually taken,
    which is what makes the fallback visible rather than silent."""
    manifest = ytdlp.manifest_from_dump(
        youtube_multi_dub, platform="youtube", url="u", audio_language="cy"
    )
    assert manifest.items[0].audio.language == "en-US"


def test_a_regional_request_never_takes_another_region(youtube_multi_dub: dict) -> None:
    """`es-ES` is not offered; `es-US` is. Matching one to the other would
    hand back a different country's dub for a request that was specific."""
    manifest = ytdlp.manifest_from_dump(
        youtube_multi_dub, platform="youtube", url="u", audio_language="es-ES"
    )
    assert manifest.items[0].audio.language == "en-US"


def test_a_video_with_one_audio_track_chooses_exactly_as_it_did_before(
    youtube_4k: dict,
) -> None:
    """The no-regression half. Every platform without dubs must resolve
    through bitrate alone, as it always has -- the language rule may only
    break ties it is entitled to break."""
    audio = [
        ytdlp._variant(row)
        for row in youtube_4k["formats"]
        if ytdlp.classify_row(row) == ytdlp.ROW_AUDIO
    ]
    mp4_audio = [v for v in audio if ytdlp._family(v.ext) == "mp4"]
    picked = ytdlp.pick_audio_track(mp4_audio)
    assert picked.bitrate == max(v.bitrate for v in mp4_audio)
    assert picked.language is None
    assert picked.is_original is None


def test_a_source_that_names_no_language_makes_no_claim(youtube_4k: dict) -> None:
    """None is an absence of a claim, not a claim of absence -- reading it
    as False would make every single-track video look like a dub."""
    manifest = ytdlp.manifest_from_dump(youtube_4k, platform="youtube", url="u")
    assert manifest.items[0].audio.language is None
    assert manifest.items[0].audio.is_original is None


def test_pick_audio_track_has_nothing_to_return_when_there_are_no_candidates() -> None:
    assert ytdlp.pick_audio_track([]) is None


@pytest.mark.parametrize(
    ("offered", "wanted", "matches"),
    [
        ("en", "en", True),
        ("en-us", "en", True),
        ("en_us", "en", True),
        ("en-us", "en-us", True),
        ("en", "en-us", False),
        ("es-us", "es-es", False),
        ("english", "en", False),
    ],
)
def test_language_matching_widens_but_never_narrows(
    offered: str, wanted: str, matches: bool
) -> None:
    """`english` must not match `en`: a prefix rule without the separator
    would make `en` take `enm` (Middle English) too."""
    assert ytdlp.language_matches(offered, wanted) is matches
