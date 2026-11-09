"""`mfp fetch --write-subs`: the platform's caption track, on the download path.

The property under test is the one D-146/P-49 named and this file exists to
keep: **the default is the language the video was SPOKEN in, and a
translation has to be asked for by name.** Asking YouTube for `en` on a
Mandarin video returns fluent English that nobody said, and no layer
downstream of the download can tell that from a real English track -- the
file reads correctly, the timings line up, and it is an artifact.

Two of these tests carry their own known-true positive rather than only
asserting the happy answer, because the happy answer is what a gate that
sees nothing also returns: `test_the_picker_would_have_taken_the_danmaku`
proves the Bilibili guard is load-bearing, and the `_raw` fixture test
asserts the haystack really does contain the wrong answers it is not
choosing.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from mfp import cli, download
from mfp.adapters.base import FetchContext
from mfp.adapters.ytdlp import YtDlpAdapter, manifest_from_dump
from mfp.captions import (
    AUTO_CAPTION_KIND,
    CAPTION_KIND,
    ORIGINAL_LANG,
    choose_caption_file,
    empty_automatic_is_trustworthy,
    pick_caption_track,
    tracks_of,
)
from mfp.config import AppConfig
from mfp.models import MediaItem, SidecarAsset

URL = "https://www.youtube.com/watch?v=demoVideo01"

SPOKEN_SRT = "https://cdn.test/zh-orig.srt"
ENGLISH_SRT = "https://cdn.test/en-translated.srt"


def _payload(**over) -> dict:
    """A Mandarin video that also publishes machine translations.

    Shaped like the real thing: `automatic_captions` keys the original as
    `<lang>-orig` and every translation under its own bare code, and each
    entry is a list of the same track in several formats.
    """
    payload = {
        "id": "abc",
        "language": "zh-Hant",
        "formats": [
            {
                "url": "https://cdn.test/a.mp4",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "mp4a",
                "width": 1920,
                "height": 1080,
            }
        ],
        "subtitles": {},
        "automatic_captions": {
            "zh-Hant-orig": [
                {"ext": "json3", "url": "https://cdn.test/zh-orig.json3"},
                {"ext": "srt", "url": SPOKEN_SRT},
                {"ext": "vtt", "url": "https://cdn.test/zh-orig.vtt"},
            ],
            "en": [{"ext": "srt", "url": ENGLISH_SRT}],
            "ja": [{"ext": "srt", "url": "https://cdn.test/ja.srt"}],
        },
    }
    payload.update(over)
    return payload


def _sidecars(manifest) -> list[SidecarAsset]:
    return [sidecar for item in manifest.items for sidecar in item.sidecars]


class TestTheDefaultIsWhatWasSpoken:
    def test_it_takes_the_spoken_track_and_not_a_translation(self) -> None:
        """The acceptance property. `--write-subs` with no language named
        must reach for `zh-Hant-orig`, never for the English the platform
        would happily generate."""
        manifest = manifest_from_dump(
            _payload(), platform="youtube", url=URL, caption_language=ORIGINAL_LANG
        )

        [captions] = _sidecars(manifest)
        assert captions.language == "zh-Hant-orig"
        assert captions.url == SPOKEN_SRT
        assert captions.kind == AUTO_CAPTION_KIND
        # Said as its own assertion: the translation is present in the
        # payload and is the thing being declined, not something absent.
        assert ENGLISH_SRT not in {s.url for s in _sidecars(manifest)}

    def test_a_written_track_beats_the_machine_one_at_the_same_language(self) -> None:
        payload = _payload(
            subtitles={"zh-Hant": [{"ext": "srt", "url": "https://cdn.test/human.srt"}]}
        )
        manifest = manifest_from_dump(
            payload, platform="youtube", url=URL, caption_language=ORIGINAL_LANG
        )

        [captions] = _sidecars(manifest)
        assert (captions.kind, captions.url) == (CAPTION_KIND, "https://cdn.test/human.srt")

    def test_a_named_language_is_honoured_because_it_was_asked_for(self) -> None:
        """The other half of the ruling: a translation is legitimate when
        somebody names it. What is forbidden is arriving there by default."""
        manifest = manifest_from_dump(
            _payload(), platform="youtube", url=URL, caption_language="en"
        )

        [captions] = _sidecars(manifest)
        assert (captions.language, captions.url) == ("en", ENGLISH_SRT)

    def test_asking_for_nothing_records_nothing(self) -> None:
        """`caption_language=None` is every call that did not ask, and it
        must leave the manifest exactly as it was before this existed."""
        manifest = manifest_from_dump(_payload(), platform="youtube", url=URL)
        assert _sidecars(manifest) == []

    def test_a_language_nobody_offers_is_not_silently_replaced(self) -> None:
        """No caption file is the honest answer; the CLI says so. Falling
        back to another language would hand back subtitles in a language the
        user did not ask for, which is the defect one field along (P-49)."""
        manifest = manifest_from_dump(
            _payload(), platform="youtube", url=URL, caption_language="de"
        )
        assert _sidecars(manifest) == []


class TestWhatCountsAsACaptionFile:
    def test_srt_wins_over_vtt(self) -> None:
        """Both are saveable and both are offered; `srt` is what the rest of
        this product writes, and YouTube's automatic `vtt` is the karaoke
        form -- 4.6x the bytes for a `<c>` span per word."""
        chosen = choose_caption_file({}, _payload()["automatic_captions"], "zh-Hant")
        assert (chosen.ext, chosen.url) == ("srt", SPOKEN_SRT)

    def test_a_track_offered_in_no_saveable_format_is_not_saved(self) -> None:
        """`json3` is a real caption format that no player, no
        `cues.caption_cues` and no human opens. Writing the blob out would
        put a file in the folder that looks like captions and is not."""
        payload = _payload(
            automatic_captions={
                "zh-Hant-orig": [{"ext": "json3", "url": "https://cdn.test/x.json3"}]
            }
        )
        manifest = manifest_from_dump(
            payload, platform="youtube", url=URL, caption_language=ORIGINAL_LANG
        )
        assert _sidecars(manifest) == []

    @pytest.mark.parametrize(
        "tracks",
        [
            "not a dict",
            {"zh-Hant-orig": "not a list"},
            {"zh-Hant-orig": [None, 7]},
            {"zh-Hant-orig": [{"ext": "srt"}]},  # no url
            {"zh-Hant-orig": [{"url": "https://cdn.test/x"}]},  # no ext
        ],
    )
    def test_a_malformed_track_list_is_no_captions_rather_than_a_crash(
        self, tracks
    ) -> None:
        """The payload is a subprocess's stdout, so it is shape-checked and
        never trusted for type-checking (P-72). One `.items()` on a string
        would fail the whole download over an extra nobody asked for."""
        manifest = manifest_from_dump(
            _payload(automatic_captions=tracks),
            platform="youtube",
            url=URL,
            caption_language=ORIGINAL_LANG,
        )
        assert _sidecars(manifest) == []


class TestDanmakuIsNotACaptionTrack:
    """Bilibili's bullet comments ride in `subtitles` under their own key.

    Bilibili's real CC subtitles need a login and are therefore never in
    that dict (D-2), so on a Bilibili video the comments are frequently the
    ONLY written track -- which is exactly the shape `pick_caption_track`
    resolves by handing back the only one there is.
    """

    PAYLOAD = {
        "id": "BV1",
        "formats": [
            {
                "url": "https://cdn.test/v.mp4",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "mp4a",
            }
        ],
        "subtitles": {"danmaku": [{"ext": "xml", "url": "https://comment.test/1.xml"}]},
    }

    def test_the_picker_would_have_taken_the_danmaku(self) -> None:
        """The known-true positive. Without this, the test below passes on a
        build where the guard was deleted and captions were never looked for
        at all -- a gate that cannot fail is not measuring."""
        assert pick_caption_track(
            {"danmaku": [{"ext": "xml", "url": "https://comment.test/1.xml"}]},
            {},
            None,
            ORIGINAL_LANG,
        ) == ("danmaku", False)

    def test_it_is_saved_once_as_itself_and_never_as_captions(self) -> None:
        manifest = manifest_from_dump(
            self.PAYLOAD,
            platform="bilibili",
            url="https://www.bilibili.com/video/BV1",
            caption_language=ORIGINAL_LANG,
        )
        assert [s.kind for s in _sidecars(manifest)] == ["danmaku"]

    def test_the_danmaku_still_arrives_when_captions_were_not_asked_for(self) -> None:
        manifest = manifest_from_dump(
            self.PAYLOAD, platform="bilibili", url="https://www.bilibili.com/video/BV1"
        )
        assert [s.kind for s in _sidecars(manifest)] == ["danmaku"]


class TestTheFileOnDisk:
    """`INV-P1` holds by construction: this rides the ordinary sidecar
    transfer, so the caption file lands beside the media in the download
    tree and nothing here knows the analysis run store exists."""

    @staticmethod
    def _client() -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, text="1\n00:00:01,000 --> 00:00:02,000\nhi\n")
            )
        )

    def test_a_caption_file_is_named_after_its_language(self, tmp_path: Path) -> None:
        destination = tmp_path / "talk_00_1080p.mp4"
        destination.write_bytes(b"video")
        item = MediaItem(
            index=0,
            kind="video",
            sidecars=[
                SidecarAsset(
                    kind=AUTO_CAPTION_KIND,
                    url="https://cdn.test/x.srt",
                    ext="srt",
                    language="en-orig",
                )
            ],
        )

        with self._client() as client:
            download._save_sidecars(item, destination, client=client)

        assert (tmp_path / "talk_00_1080p.en-orig.srt").exists()

    def test_the_rest_of_the_product_finds_what_fetch_saved(self, tmp_path: Path) -> None:
        """The point of naming it that way. `stack` and `transcript` look for
        a caption file beside the video before asking the platform for one,
        and this is what makes a `--write-subs` download answer them."""
        from mfp.captions import caption_sidecars

        destination = tmp_path / "talk_00_1080p.mp4"
        destination.write_bytes(b"video")
        item = MediaItem(
            index=0,
            kind="video",
            sidecars=[
                SidecarAsset(
                    kind=CAPTION_KIND, url="https://cdn.test/x.srt", ext="srt", language="ja"
                )
            ],
        )

        with self._client() as client:
            download._save_sidecars(item, destination, client=client)

        assert [p.name for p in caption_sidecars(destination)] == ["talk_00_1080p.ja.srt"]

    def test_a_sidecar_with_no_language_is_named_as_it_always_was(
        self, tmp_path: Path
    ) -> None:
        destination = tmp_path / "BV1_00_480p.mp4"
        destination.write_bytes(b"video")
        item = MediaItem(
            index=0,
            kind="video",
            sidecars=[
                SidecarAsset(kind="danmaku", url="https://comment.test/1.xml", ext="xml")
            ],
        )

        with self._client() as client:
            download._save_sidecars(item, destination, client=client)

        assert (tmp_path / "BV1_00_480p.danmaku.xml").exists()


class TestTheRequestReachesTheAdapter:
    class _Budget:
        def __init__(self) -> None:
            self.acquired: list[str] = []

        def acquire(self, platform: str) -> None:
            self.acquired.append(platform)

    def _ctx(self, **over) -> FetchContext:
        return FetchContext(
            budget=self._Budget(),  # type: ignore[arg-type]
            config=AppConfig(),
            output_root="D:/out",
            **over,
        )

    def test_the_context_carries_the_asked_for_language(self) -> None:
        seen: dict[str, object] = {}

        def spy(url, **kwargs):
            seen.update(kwargs)
            return manifest_from_dump(_payload(), platform=kwargs["platform"], url=url)

        YtDlpAdapter(probe_fn=spy).probe(URL, self._ctx(caption_language="ja"))

        assert seen["caption_language"] == "ja"

    def test_nothing_is_asked_for_by_default(self) -> None:
        assert self._ctx().caption_language is None

    def test_build_context_passes_it_through(self) -> None:
        from mfp.pipeline import build_context

        ctx = build_context(AppConfig(), caption_language=ORIGINAL_LANG)
        assert ctx.caption_language == ORIGINAL_LANG


class TestTheFlags:
    @staticmethod
    def _args(*argv):
        return cli.build_parser().parse_args(list(argv))

    def test_write_subs_alone_means_the_spoken_language(self) -> None:
        assert cli._caption_language(self._args("fetch", URL, "--write-subs")) == ORIGINAL_LANG

    def test_naming_a_language_implies_the_flag(self) -> None:
        """A flag that names the track you want and produces no file would
        read as honoured and would not be."""
        assert cli._caption_language(self._args("fetch", URL, "--sub-lang", "ja")) == "ja"

    def test_neither_flag_asks_for_nothing(self) -> None:
        assert cli._caption_language(self._args("fetch", URL)) is None

    def test_probe_offers_the_same_pair(self) -> None:
        """The manifest is what `fetch --manifest` transfers later, so a
        track that was not discovered during the probe cannot be fetched
        from the file afterwards."""
        assert cli._caption_language(self._args("probe", URL, "--write-subs")) == ORIGINAL_LANG

    def test_the_manifest_path_refuses_rather_than_doing_nothing(
        self, tmp_path, monkeypatch
    ) -> None:
        """`--manifest` skips the probe, and the probe is where a caption
        track is found. Accepting the flag here would be a mechanism with no
        producer, which is the shape D-155 is about."""
        monkeypatch.setenv("APPDATA", str(tmp_path))
        assert cli.main(["fetch", "--manifest", str(tmp_path / "m.json"), "--write-subs"]) == 2


class TestSayingSoWhenThereIsNothing:
    def _outcome(self, manifest):
        from mfp.pipeline import ProbeOutcome

        return ProbeOutcome(url=URL, status="ok", platform="youtube", manifest=manifest)

    def test_a_post_with_no_caption_track_says_so(self, capsys) -> None:
        manifest = manifest_from_dump(_payload(), platform="youtube", url=URL)
        cli._warn_no_captions([self._outcome(manifest)], ORIGINAL_LANG)
        assert "no captions offered" in capsys.readouterr().err

    def test_the_asked_for_language_is_named(self, capsys) -> None:
        manifest = manifest_from_dump(_payload(), platform="youtube", url=URL)
        cli._warn_no_captions([self._outcome(manifest)], "de")
        assert "no de captions offered" in capsys.readouterr().err

    def test_a_run_that_got_its_captions_says_nothing(self, capsys) -> None:
        manifest = manifest_from_dump(
            _payload(), platform="youtube", url=URL, caption_language=ORIGINAL_LANG
        )
        cli._warn_no_captions([self._outcome(manifest)], ORIGINAL_LANG)
        assert capsys.readouterr().err == ""

    def test_a_run_that_never_asked_says_nothing(self, capsys) -> None:
        manifest = manifest_from_dump(_payload(), platform="youtube", url=URL)
        cli._warn_no_captions([self._outcome(manifest)], None)
        assert capsys.readouterr().err == ""

    def test_an_unconfirmed_manifest_prints_the_not_known_sentence(self, capsys) -> None:
        """Q2: the platform's own payload could not settle "none" from
        "could not ask" (P-84) -- naming it an ordinary "no captions
        offered" would claim a cause the program never determined (D-155)."""
        manifest = manifest_from_dump(
            _payload(extractor="youtube", automatic_captions={}),
            platform="youtube",
            url=URL,
            caption_language=ORIGINAL_LANG,
        )
        cli._warn_no_captions([self._outcome(manifest)], ORIGINAL_LANG)
        err = capsys.readouterr().err
        assert "came back empty twice" in err
        assert "not known" in err
        assert "no captions offered" not in err
        # P-95: the sentence may state what was MEASURED -- the platform
        # empties the list for videos that do have captions -- and may not
        # name a refusal, which is a cause nobody has ever observed
        # producing this shape (D-155). Both halves, because dropping the
        # claim and saying nothing in its place would leave the reader with
        # an empty list and no idea why it cannot be believed.
        assert "does have captions" in err
        assert "refus" not in err

    def test_a_confirmed_empty_manifest_still_says_no_captions_offered(
        self, capsys
    ) -> None:
        """Negative control: BiliBili is not an extractor whose empty caption
        list is untrustworthy, so an empty automatic list there is a genuinely
        confirmed "none" -- the old sentence, unchanged."""
        manifest = manifest_from_dump(
            _payload(extractor="BiliBili", automatic_captions={}),
            platform="bilibili",
            url=URL,
            caption_language=ORIGINAL_LANG,
        )
        cli._warn_no_captions([self._outcome(manifest)], ORIGINAL_LANG)
        err = capsys.readouterr().err
        assert "no captions offered" in err
        assert "came back empty twice" not in err


#: The unredacted capture: 157 real automatic tracks, one written by nobody,
#: taken 2026-08-30. Gitignored -- redaction strips a committed fixture to
#: `url` and rewrites the query, so the committed copy cannot answer a
#: question about caption tracks at all (`docs/spike-05-image-ladder.md`).
RAW = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "_raw"
    / "ytdlp"
    / "youtube-multi-dub-DemoYtId001.json"
)


@pytest.mark.skipif(not RAW.is_file(), reason="the unredacted capture is gitignored")
def test_the_spoken_track_is_found_among_157_real_ones() -> None:
    """The same choice against a real payload rather than a shaped one.

    Measured 2026-09-08 on this file: `language` is `en-US`, there are no
    written tracks at all, the original is keyed `en-orig`, and both `srt`
    and `vtt` are offered -- and our own client GETs the `srt` at HTTP 200,
    which is what makes the sidecar route possible without a second yt-dlp
    run and without a second request against the platform (D-34).
    """
    payload = json.loads(RAW.read_text(encoding="utf-8"))

    manifest = manifest_from_dump(
        payload, platform="youtube", url=URL, caption_language=ORIGINAL_LANG
    )

    [captions] = _sidecars(manifest)
    assert (captions.language, captions.kind, captions.ext) == (
        "en-orig",
        AUTO_CAPTION_KIND,
        "srt",
    )
    # The calibration: the wrong answers really are in this haystack, so
    # picking the right one is a choice and not the only thing on offer.
    assert len(payload["automatic_captions"]) > 100
    assert {"zh-Hant", "ja", "ar"} <= set(payload["automatic_captions"])


class TestLiveChatIsNotACaptionTrack:
    """P-80, measured on two real videos 2026-09-09.

    YouTube publishes the live-chat replay inside `subtitles`, beside the real
    tracks, keyed `live_chat` and offered in bare `json` -- not `json3`, which
    is a caption format. `choose_caption_file` rejected it (no srt, no vtt) and
    `pick_caption_track` did not, so the filter ran downstream of the decision
    that needed it, and the two videos below failed in opposite directions.

    The input shape is what no test had (P-42): every fixture in this file was
    built from real tracks only.
    """

    #: The shape of `subtitles` on a video that has a live chat replay.
    LIVE_CHAT = [{"ext": "json", "url": "https://cdn.test/chat.json"}]
    ZH_TW = [
        {"ext": "srt", "url": "https://cdn.test/zh-TW.srt"},
        {"ext": "vtt", "url": "https://cdn.test/zh-TW.vtt"},
    ]

    def test_a_written_track_beside_live_chat_is_still_found(self) -> None:
        """`DemoYtId002`: one real written `zh-TW`, `language` not reported.

        `live_chat` made `len(manual) == 2`, so the single-written-track
        shortcut did not fire and nothing else matched -- the video was
        refused with 「could not tell which caption track is the original
        language」 while exactly one caption track was on offer. That is an
        error naming a cause the program had not determined (D-155).
        """
        manual, auto, language = tracks_of(
            {"subtitles": {"live_chat": self.LIVE_CHAT, "zh-TW": self.ZH_TW},
             "automatic_captions": {"zh-TW": self.ZH_TW}}
        )
        assert sorted(manual) == ["zh-TW"], "live_chat is not a caption track"
        assert pick_caption_track(manual, auto, language, ORIGINAL_LANG) == (
            "zh-TW", False,
        )

    def test_the_picker_would_have_taken_live_chat(self) -> None:
        """The known-true positive: unfiltered, the picker really does return
        it, so the filter above is load-bearing rather than decorative.

        `DemoYtId003` is this shape -- `live_chat` as the ONLY written track.
        It won the `len(manual) == 1` shortcut, and the caption reader that
        used to exist here announced 「fetching written live_chat captions」
        and then exited 3 with 「yt-dlp reported success but wrote no
        'live_chat' caption file」 -- on a video with 158 usable automatic
        tracks.
        """
        unfiltered = {"live_chat": self.LIVE_CHAT}
        assert pick_caption_track(unfiltered, {}, "zh-Hant", ORIGINAL_LANG) == (
            "live_chat", False,
        )

    def test_a_video_whose_only_written_track_is_live_chat_has_none(self) -> None:
        manual, _, _ = tracks_of({"subtitles": {"live_chat": self.LIVE_CHAT}})
        assert manual == {}

    def test_a_convertible_track_is_not_discarded(self) -> None:
        """The filter is not `SAVEABLE_FORMATS`. `fetch_captions` runs yt-dlp
        with `--convert-subs srt`, so a `ttml`-only track is still reachable
        even though the sidecar route cannot take it directly."""
        manual, _, _ = tracks_of(
            {"subtitles": {"cy": [{"ext": "ttml", "url": "https://cdn.test/cy.ttml"}]}}
        )
        assert sorted(manual) == ["cy"]

    def test_a_junk_entry_does_not_crash_the_read(self) -> None:
        """Shape-checked, not trusted (P-72): this comes from a subprocess."""
        manual, auto, _ = tracks_of(
            {"subtitles": {"a": "not a list", "b": [None, 7], "c": self.ZH_TW},
             "automatic_captions": "not a dict"}
        )
        assert sorted(manual) == ["c"]
        assert auto == {}


class TestTheSpokenLanguageOutranksAStraySuffix:
    """`DemoYtId003`, measured 2026-09-09: spoken `zh-Hant`, an automatic
    `zh-Hant` track present, and an unrelated `en-US-orig` also present.

    The generic `-orig` scan is unconditional and ran BEFORE the video's own
    declared language, so it answered English for a Mandarin video -- the one
    thing `--sub-lang`'s help promises the default will never do.
    """

    AUTO = {
        "zh-Hant": [{"ext": "srt", "url": SPOKEN_SRT}],
        "en-US-orig": [{"ext": "srt", "url": ENGLISH_SRT}],
    }

    def test_the_declared_language_wins(self) -> None:
        assert pick_caption_track({}, self.AUTO, "zh-Hant", ORIGINAL_LANG) == (
            "zh-Hant", True,
        )

    def test_the_suffix_still_answers_when_nothing_is_declared(self) -> None:
        """The scan keeps the job it was written for: a video whose language
        the platform does not report."""
        assert pick_caption_track({}, self.AUTO, None, ORIGINAL_LANG) == (
            "en-US-orig", True,
        )

    def test_the_matching_suffix_still_beats_the_bare_key(self) -> None:
        """`<lang>-orig` is the ORIGINAL audio's track where both exist, so it
        keeps its precedence over the bare code."""
        auto = dict(self.AUTO, **{"zh-Hant-orig": [{"ext": "srt", "url": SPOKEN_SRT}]})
        assert pick_caption_track({}, auto, "zh-Hant", ORIGINAL_LANG) == (
            "zh-Hant-orig", True,
        )


class TestAnEmptyAutomaticListIsNotAlwaysAnAnswer:
    """`DemoYtId003`, measured 2026-09-09: a video with 158 automatic tracks
    that answered `automatic_captions: {}` on two of six identical `-J` reads.

    Exit 0, no stderr, all 74 top-level keys present, every other field
    identical in shape -- only the payload size differed, 157 KB against
    697 KB, and a program may not classify on size. A seven-minute rest did
    not help: 3 of the next 6 were empty, the first one included.

    The cause is NOT established. The strongest lead is a rate limit --
    asking the same platform for the FILE returned an explicit
    `HTTP Error 429` on 4 of 8 attempts -- but no empty `-J` was ever
    observed carrying it, so nothing here names it to a user.

    What the measurement alone settles is enough: on this extractor an empty
    list and a genuine absence are indistinguishable, so the product must not
    report one as the other (P-72).

    Nothing retries. Three reads per answer was tried and measured: still
    wrong 2 times in 10, at 18 reads for 10 answers, because the empty reads
    arrive in RUNS rather than independently.
    """

    def test_a_platform_that_reports_its_refusal_is_believed(self) -> None:
        assert empty_automatic_is_trustworthy({"extractor": "instagram"}) is True

    def test_a_platform_that_swallows_it_is_not(self) -> None:
        assert empty_automatic_is_trustworthy({"extractor": "youtube"}) is False

    def test_the_check_is_case_insensitive_like_the_extractor_names(self) -> None:
        assert empty_automatic_is_trustworthy({"extractor": "YouTube"}) is False

    def test_a_payload_that_names_no_extractor_is_believed(self) -> None:
        """Every hand-built fixture in this suite, and every payload from a
        build that predates the field. Treating those as unknown would turn
        「no captions」 into a warning everywhere for a measurement that was
        only ever about YouTube."""
        assert empty_automatic_is_trustworthy({}) is True

class TestAMetadataReadPaysForItself:
    """D-34 says a probe costs rate budget. This one is a probe -- it pokes a
    page endpoint, not a CDN -- and it took nothing for a year, which is what
    let four caption-listing metadata reads in a row earn a 429.
    """

    def test_the_read_acquires_a_slot_for_the_right_platform(self, monkeypatch) -> None:
        """`lookup:youtube`, not `youtube`, and not a bare `lookup`.

        Two properties in one assertion, both ruled by the user on
        2026-09-09. The PREFIX is the looser limits: a question that
        downloads nothing does not spend a transfer's hour at a transfer's
        cadence. The PLATFORM after it is the window: a sliding hour and a
        minimum gap are properties of a server, so one shared `lookup` key
        would make a Bilibili question wait behind a YouTube one.
        """
        from mfp import captions as captions_module
        from mfp.config import BudgetConfig

        taken: list[str] = []

        class Governor:
            def acquire(self, platform: str) -> None:
                taken.append(platform)

        monkeypatch.setattr(captions_module, "run_tool", lambda _cmd: "{}")
        captions_module.video_metadata(
            "https://www.youtube.com/watch?v=abc", budget=Governor()
        )
        assert taken == ["lookup:youtube"]

        # And the name it chose resolves to the loose bucket rather than
        # falling through to `default`, which is what a typo would do
        # silently.
        budget = BudgetConfig()
        assert budget.for_platform(taken[0]) is budget.lookup
        assert budget.lookup.max_requests_per_hour > budget.default.max_requests_per_hour
        assert budget.lookup.min_interval_ms < budget.default.min_interval_ms

    def test_the_slot_is_taken_BEFORE_the_program_runs(self, monkeypatch) -> None:
        """The positive control for the ordering. Pacing that happens after
        the request has already left is not pacing."""
        from mfp import captions as captions_module

        order: list[str] = []

        class Governor:
            def acquire(self, platform: str) -> None:
                order.append("acquire")

        def fake_run(_cmd):
            order.append("run")
            return "{}"

        monkeypatch.setattr(captions_module, "run_tool", fake_run)
        captions_module.video_metadata(URL, budget=Governor())
        assert order == ["acquire", "run"]

    def test_an_exhausted_budget_stops_the_read(self, monkeypatch) -> None:
        from mfp import captions as captions_module
        from mfp.errors import BudgetExhausted

        class Governor:
            def acquire(self, platform: str) -> None:
                raise BudgetExhausted("hour is spent")

        monkeypatch.setattr(
            captions_module, "run_tool",
            lambda _cmd: pytest.fail("the read ran after the budget refused it"),
        )
        with pytest.raises(BudgetExhausted):
            captions_module.video_metadata(URL, budget=Governor())

    def test_a_broken_governor_does_not_break_the_read(self, monkeypatch) -> None:
        """Pacing is a courtesy to the platform; the read is what the user
        asked for. An unreadable state file must not turn 「read this video's
        captions」 into a crash."""
        from mfp import captions as captions_module

        class Governor:
            def acquire(self, platform: str) -> None:
                raise OSError("state file is a directory")

        monkeypatch.setattr(captions_module, "run_tool", lambda _cmd: '{"id": "abc"}')
        assert captions_module.video_metadata(URL, budget=Governor()) == {"id": "abc"}
