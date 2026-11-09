"""Table-driven tests for `mfp.policy` (PSM Batch 1 core §6, §11).

Covers all three policies against a shared Variant fixture set, including
the "no variant satisfies max-height" relaxation path, the yt-dlp format
selector bridge, and the CLI policy-string parser.
"""

from __future__ import annotations

import pytest

from mfp.models import ExcludedFormats, Manifest, ManifestSource, MediaItem, Variant
from mfp.policy import (
    MUX_UNAVAILABLE_REASON,
    NO_AUDIO_TRACK_REASON,
    SILENT_VIDEO_REASON,
    MaxHeight,
    apply_policy,
    apply_policy_to_manifest,
    choose,
    parse_policy,
    resolution_class,
    to_ytdlp_format_selector,
)

V_360 = Variant(url="v360", height=360, bitrate=500, width=640, ext="mp4")
V_720 = Variant(url="v720", height=720, bitrate=1500, width=1280, ext="mp4")
V_1080 = Variant(url="v1080", height=1080, bitrate=4000, width=1920, ext="mp4")
V_UNKNOWN = Variant(url="vunknown", height=None, bitrate=None, width=None, ext="mp4")

ALL_VARIANTS = [V_360, V_720, V_1080]


CHOOSE_CASES = [
    pytest.param(ALL_VARIANTS, "best", V_1080, False, id="best-picks-tallest"),
    pytest.param(ALL_VARIANTS, "smallest", V_360, False, id="smallest-picks-shortest"),
    pytest.param(ALL_VARIANTS, MaxHeight(720), V_720, False, id="max-height-exact-match-qualifies"),
    pytest.param(ALL_VARIANTS, MaxHeight(1000), V_720, False, id="max-height-picks-best-qualifying"),
    pytest.param(ALL_VARIANTS, MaxHeight(2000), V_1080, False, id="max-height-above-all-picks-best"),
    pytest.param(
        [V_720, V_1080], MaxHeight(100), V_720, True, id="max-height-none-qualify-relaxes-to-smallest"
    ),
    pytest.param([], "best", None, False, id="empty-variants-best-returns-none"),
    pytest.param([], MaxHeight(500), None, False, id="empty-variants-max-height-returns-none"),
    pytest.param([V_UNKNOWN], "best", V_UNKNOWN, False, id="unknown-dimensions-treated-as-zero"),
]


@pytest.mark.parametrize("variants, policy, expected_variant, expected_relaxed", CHOOSE_CASES)
def test_choose_table(variants, policy, expected_variant, expected_relaxed) -> None:
    result = choose(variants, policy)
    assert result == expected_variant


@pytest.mark.parametrize("variants, policy, expected_variant, expected_relaxed", CHOOSE_CASES)
def test_apply_policy_sets_chosen_and_relaxed_flag(variants, policy, expected_variant, expected_relaxed) -> None:
    item = MediaItem(index=0, kind="video", variants=variants)
    apply_policy(item, policy)
    assert item.chosen == expected_variant
    assert item.policy_relaxed is expected_relaxed


def test_apply_policy_relaxation_path_picks_smallest_not_largest() -> None:
    # Regression guard: the relaxation path must fall back to the smallest
    # available variant, never silently upgrade to the largest.
    item = MediaItem(index=0, kind="video", variants=[V_720, V_1080])
    apply_policy(item, MaxHeight(50))
    assert item.chosen == V_720
    assert item.policy_relaxed is True


YTDLP_SELECTOR_CASES = [
    pytest.param("best", "bv*+ba/b", id="best-selector"),
    pytest.param("smallest", "wv*+wa/w", id="smallest-selector"),
    pytest.param(MaxHeight(1080), "bv*[height<=1080]+ba/bv*[width<=1080]+ba/b[height<=1080]/b[width<=1080]/b", id="max-height-selector"),
    pytest.param(MaxHeight(720), "bv*[height<=720]+ba/bv*[width<=720]+ba/b[height<=720]/b[width<=720]/b", id="max-height-720-selector"),
]


@pytest.mark.parametrize("policy, expected_selector", YTDLP_SELECTOR_CASES)
def test_to_ytdlp_format_selector_table(policy, expected_selector) -> None:
    assert to_ytdlp_format_selector(policy) == expected_selector


PARSE_POLICY_CASES = [
    pytest.param("best", "best", id="parse-best"),
    pytest.param("smallest", "smallest", id="parse-smallest"),
    pytest.param("max-height:1080", MaxHeight(1080), id="parse-max-height"),
    pytest.param("max-height:0", None, id="parse-max-height-zero-rejected"),
]


@pytest.mark.parametrize("raw, expected", PARSE_POLICY_CASES)
def test_parse_policy_table(raw, expected) -> None:
    if expected is None:
        with pytest.raises(ValueError):
            parse_policy(raw)
    else:
        assert parse_policy(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "worst", "max-height:", "max-height:abc", "max_height:1080", "BEST"],
)
def test_parse_policy_rejects_unrecognized_strings(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_policy(raw)


def test_max_height_rejects_non_positive_values() -> None:
    with pytest.raises(ValueError):
        MaxHeight(0)
    with pytest.raises(ValueError):
        MaxHeight(-10)


def test_choose_raises_type_error_for_unsupported_policy_object() -> None:
    with pytest.raises(TypeError):
        choose(ALL_VARIANTS, object())  # type: ignore[arg-type]


def test_to_ytdlp_format_selector_raises_type_error_for_unsupported_policy_object() -> None:
    with pytest.raises(TypeError):
        to_ytdlp_format_selector(object())  # type: ignore[arg-type]


# --- §14.1: what `best` means on a machine with no ffmpeg --------------------


def mux_manifest() -> Manifest:
    """A video item shaped like a real Reel: progressive tops out at 720p and
    1080p exists only as a video-only DASH rendition (spike-02 §2)."""
    return Manifest(
        source=ManifestSource(platform="instagram", url="https://ig/p/X/", id="X"),
        items=[
            MediaItem(
                index=0,
                kind="video",
                variants=[
                    Variant(url="p720", height=720, bitrate=1500, ext="mp4", has_audio=True),
                    Variant(url="d1080", height=1080, bitrate=4000, ext="mp4", needs_mux=True),
                ],
                audio=Variant(url="daudio", ext="m4a", has_audio=True),
            )
        ],
    )


def test_with_ffmpeg_best_reaches_the_mux_only_rendition() -> None:
    manifest = apply_policy_to_manifest(mux_manifest(), "best", mux_available=True)
    assert manifest.items[0].chosen is not None
    assert manifest.items[0].chosen.height == 1080
    assert manifest.degraded is False


def test_without_ffmpeg_best_degrades_to_progressive_and_says_which_rung_was_lost() -> None:
    """The silent downgrade §14.1 forbids: the user asks for `best`, is told
    they got it, and receives 720p."""
    manifest = apply_policy_to_manifest(mux_manifest(), "best", mux_available=False)
    assert manifest.items[0].chosen is not None
    assert manifest.items[0].chosen.height == 720
    assert manifest.degraded is True
    assert MUX_UNAVAILABLE_REASON in (manifest.degraded_reason or "")
    assert "1080p" in (manifest.degraded_reason or "")


def test_a_policy_that_never_wanted_the_mux_rung_is_not_reported_as_degraded() -> None:
    """`smallest` and low `max-height` were always going to take progressive,
    so nothing was withheld and claiming degradation would be noise."""
    for policy in ("smallest", MaxHeight(720)):
        manifest = apply_policy_to_manifest(mux_manifest(), policy, mux_available=False)
        assert manifest.degraded is False, policy
        assert manifest.degraded_reason is None, policy


def test_an_existing_degradation_reason_is_kept_alongside_the_new_one() -> None:
    """A segmented 2160p and a missing ffmpeg are two separate omissions.
    Overwriting one with the other trades a silent downgrade for a silent
    downgrade."""
    manifest = mux_manifest()
    manifest.degraded = True
    manifest.degraded_reason = "a 2160p rendition is delivered as a segment sequence"

    apply_policy_to_manifest(manifest, "best", mux_available=False)

    assert "2160p" in (manifest.degraded_reason or "")
    assert MUX_UNAVAILABLE_REASON in (manifest.degraded_reason or "")


def test_an_item_whose_only_renditions_need_a_muxer_is_left_unchosen() -> None:
    """Not a policy relaxation -- a missing dependency. `chosen=None` is what
    makes `download_item` report `dependency_missing` instead of writing a
    video with no sound."""
    manifest = mux_manifest()
    manifest.items[0].variants = [
        Variant(url="d1080", height=1080, ext="mp4", needs_mux=True),
    ]

    apply_policy_to_manifest(manifest, "best", mux_available=False)

    assert manifest.items[0].chosen is None
    assert manifest.items[0].policy_relaxed is False
    assert manifest.degraded is True
    assert "no other rendition of it can be completed" in (manifest.degraded_reason or ""), (
        "there was no fallback here either -- same sentence, other cause"
    )


def test_apply_policy_defaults_to_assuming_a_muxer_exists() -> None:
    """The default must not quietly withhold quality: callers that know
    nothing about ffmpeg are the probe path, which is not choosing files.

    The item carries an audio track so this tests the ffmpeg dimension
    alone. Without one the variant is unusable for a second, independent
    reason -- see the test below, which is what M8 added.
    """
    item = MediaItem(
        index=0,
        kind="video",
        variants=[
            Variant(url="p720", height=720, ext="mp4"),
            Variant(url="d1080", height=1080, ext="mp4", needs_mux=True),
        ],
        audio=Variant(url="daudio", ext="m4a", has_audio=True),
    )
    assert apply_policy(item, "best").chosen is not None
    assert item.chosen is not None and item.chosen.height == 1080


def test_a_mux_variant_with_no_audio_track_is_withheld_even_with_ffmpeg() -> None:
    """ffmpeg present is not enough: something has to be muxed *with*.

    `_download_muxed` raises `media_transfer_failed` on this shape, so
    before M8 the only way to learn of it was a transfer that started,
    spent the video stream's bytes, and then failed. Withholding at
    selection time makes it a declared degradation instead -- the same
    §14.1 rule, applied to the other half of the requirement.
    """
    manifest = mux_manifest()
    manifest.items[0].audio = None

    apply_policy_to_manifest(manifest, "best", mux_available=True)

    assert manifest.items[0].chosen is not None
    assert manifest.items[0].chosen.height == 720
    assert manifest.degraded is True
    assert NO_AUDIO_TRACK_REASON in (manifest.degraded_reason or "")
    assert "1080p" in (manifest.degraded_reason or "")


def test_the_two_withholding_reasons_are_reported_separately() -> None:
    """A manifest can hit both at once -- one item missing its audio track,
    the whole run missing ffmpeg. Collapsing them into one line would send
    the reader to install ffmpeg for an item ffmpeg could not have saved."""
    manifest = mux_manifest()
    second = mux_manifest().items[0]
    second.index = 1
    manifest.items.append(second)

    apply_policy_to_manifest(manifest, "best", mux_available=False)

    assert MUX_UNAVAILABLE_REASON in (manifest.degraded_reason or "")
    # Only ffmpeg is missing here, so the audio reason must NOT appear: both
    # items have an audio track, and naming a cause that does not apply is
    # the same defect as naming none.
    assert NO_AUDIO_TRACK_REASON not in (manifest.degraded_reason or "")


# --- max-height means the short side (user ruling 2026-08-17) ----------------

#: The rendition the first live fetch actually chose: a Reel is portrait, so
#: its `height` is the LONG side.
PORTRAIT_1080 = Variant(url="p1080", width=1080, height=1920, bitrate=1498296, ext="mp4")
PORTRAIT_720 = Variant(url="p720", width=720, height=1280, bitrate=800000, ext="mp4")
LANDSCAPE_1080 = Variant(url="l1080", width=1920, height=1080, bitrate=4000, ext="mp4")


def test_max_height_1080_accepts_a_portrait_1080_video() -> None:
    """The regression case. Read literally, `max-height:1080` compares
    against 1920 and excludes the best rendition of essentially every Reel,
    silently handing back 720. Nobody asking for 1080p means "not that
    1080x1920 video"."""
    assert choose([PORTRAIT_720, PORTRAIT_1080], MaxHeight(1080)) is PORTRAIT_1080


def test_landscape_is_unchanged_because_its_height_is_already_the_short_side() -> None:
    assert choose([LANDSCAPE_1080], MaxHeight(1080)) is LANDSCAPE_1080
    assert choose([LANDSCAPE_1080], MaxHeight(720)) is LANDSCAPE_1080  # relaxed, nothing smaller


def test_a_portrait_video_above_the_cap_is_still_excluded() -> None:
    """The threshold moved to the short side; it did not stop being a
    threshold."""
    item = MediaItem(index=0, kind="video", variants=[PORTRAIT_720, PORTRAIT_1080])
    apply_policy(item, MaxHeight(720))
    assert item.chosen is PORTRAIT_720
    assert item.policy_relaxed is False


def test_the_relaxation_path_still_fires_when_nothing_qualifies() -> None:
    item = MediaItem(index=0, kind="video", variants=[PORTRAIT_1080])
    apply_policy(item, MaxHeight(360))
    assert item.chosen is PORTRAIT_1080
    assert item.policy_relaxed is True


def test_a_variant_with_no_width_falls_back_to_height() -> None:
    """The best available answer, not a guess: without a width there is no
    way to know which side is short."""
    assert resolution_class(Variant(url="x", height=1080, ext="mp4")) == 1080
    assert resolution_class(Variant(url="x", ext="mp4")) == 0


# --- a sound track is not a rendition of a video (M0b, 2026-08-19) -----------
#
# Measured on Instagram Reel `DemoPostS18` while spiking quotestack
# (docs/spike-04-stack-m0b.md, final section): `fetch --policy best`
# returned a 519 KB `.m4a` -- bare AAC, no picture, confirmed with ffprobe --
# as `status: "ok"`, for an item whose `kind` is "video" and whose manifest
# carried a 1080x1920 rendition. `--policy max-height:1080` did the same.
#
# Every layer below the choice was telling the truth: the eleven video-only
# rows had no track to be joined to, that was reported as
# `no_audio_track_progressive_only`, and the fallback took the one row left.
# The row left was the sound.
#
# The numbers are that manifest's, with the seven 720x1280 rungs reduced to
# two and the signed URLs dropped.

SOUND_TRACK = Variant(url="a.m4a", ext="m4a", bitrate=49308, has_audio=True)
DASH_720_LOW = Variant(
    url="v720lo", width=720, height=1280, bitrate=126367, ext="mp4", needs_mux=True
)
DASH_720_HIGH = Variant(
    url="v720hi", width=720, height=1280, bitrate=972050, ext="mp4", needs_mux=True
)
DASH_1080 = Variant(
    url="v1080", width=1080, height=1920, bitrate=1280860, ext="mp4", needs_mux=True
)


def reel_manifest(*, track_recorded: bool) -> Manifest:
    """The measured shape. `track_recorded=False` is what the Reel produced:
    an audio row inside `variants` and `item.audio` empty, so every video-only
    rendition is withheld and the sound is the only survivor."""
    return Manifest(
        source=ManifestSource(platform="instagram", url="https://ig/reel/D/", id="D"),
        items=[
            MediaItem(
                index=0,
                kind="video",
                variants=[SOUND_TRACK, DASH_720_LOW, DASH_720_HIGH, DASH_1080],
                audio=SOUND_TRACK if track_recorded else None,
            )
        ],
    )


def test_the_fixture_really_does_reproduce_the_defect() -> None:
    """The positive control (P-28): the two facts that made the sound win.

    Without them every assertion below could be passing on a fixture that
    never had the bug. Both are stated in terms that survive the fix -- a
    sound row still has no resolution, and it is still the only row that
    does not need muxing -- so this test keeps meaning the same thing.
    """
    variants = reel_manifest(track_recorded=False).items[0].variants
    assert resolution_class(SOUND_TRACK) == 0, "it sorts below every rendition"
    survivors = [variant for variant in variants if not variant.needs_mux]
    assert survivors == [SOUND_TRACK], "the withholding fallback had one row to reach for"


@pytest.mark.parametrize("policy", ["best", MaxHeight(1080)], ids=["best", "max-height-1080"])
def test_a_video_item_is_never_handed_its_own_sound_track(policy) -> None:
    """The reported defect. An audio file is not a lower-quality video, so
    there is no policy under which it is the answer to "fetch this Reel"."""
    manifest = apply_policy_to_manifest(reel_manifest(track_recorded=False), policy)
    assert manifest.items[0].chosen is not SOUND_TRACK
    assert manifest.items[0].chosen is None, (
        "nothing here can be completed, and saying so is the honest ending"
    )


# --- the refusal comes first, and can be answered (user ruling 2026-08-20) ---


def test_the_silent_video_is_refused_until_the_run_asks_for_it() -> None:
    """The default is the ending above: no file, and a reason. Nothing about
    `allow_silent_video` changes what happens to a run that did not pass it,
    which is what keeps `_download_muxed`'s refusal intact."""
    manifest = apply_policy_to_manifest(reel_manifest(track_recorded=False), "best")
    assert manifest.items[0].chosen is None
    assert SILENT_VIDEO_REASON not in (manifest.degraded_reason or "")


def test_asking_for_it_delivers_the_video_only_rendition_and_says_it_has_no_sound() -> None:
    """The answer to the refusal. There is no sound anywhere in this manifest,
    so the picture is not a downgrade from something better -- it is
    everything that exists -- and the file still arrives declared."""
    manifest = apply_policy_to_manifest(
        reel_manifest(track_recorded=False), "best", allow_silent_video=True
    )
    assert manifest.items[0].chosen is DASH_1080
    assert manifest.degraded is True
    assert SILENT_VIDEO_REASON in (manifest.degraded_reason or "")
    assert "WITHOUT SOUND" in (manifest.degraded_reason or "")
    assert "1080p" in (manifest.degraded_reason or "")


def test_asking_for_it_does_not_rescue_a_missing_muxer() -> None:
    """The line the opt-in must not cross. Here the sound EXISTS and only the
    joining is impossible, so handing over a silent copy would spend the
    user's bytes discarding something one `ffmpeg` install away. Same output
    shape as the case above, opposite correct answer."""
    manifest = mux_manifest()
    manifest.items[0].variants = [Variant(url="d1080", height=1080, ext="mp4", needs_mux=True)]

    apply_policy_to_manifest(
        manifest, "best", mux_available=False, allow_silent_video=True
    )

    assert manifest.items[0].chosen is None
    assert MUX_UNAVAILABLE_REASON in (manifest.degraded_reason or "")
    assert SILENT_VIDEO_REASON not in (manifest.degraded_reason or "")


def test_asking_for_it_never_trades_sound_away_for_resolution() -> None:
    """`best` with the opt-in still means the best COMPLETE rendition. A
    silent 1080p is not an upgrade over a 720p with sound -- the opt-in is a
    floor under "nothing at all", not a new ceiling."""
    manifest = mux_manifest()
    manifest.items[0].audio = None

    apply_policy_to_manifest(manifest, "best", allow_silent_video=True)

    assert manifest.items[0].chosen is not None
    assert manifest.items[0].chosen.height == 720
    assert manifest.items[0].chosen.needs_mux is False
    assert SILENT_VIDEO_REASON not in (manifest.degraded_reason or "")


# --- two names for one absence (2026-08-20) ----------------------------------


def test_a_missing_audio_track_is_named_even_when_ffmpeg_is_missing_too() -> None:
    """Both are absent; only one of them is worth telling the reader about.
    Reported the other way round until 2026-08-20, which sent them to install
    a muxer that would have had nothing to mux."""
    manifest = mux_manifest()
    manifest.items[0].audio = None

    apply_policy_to_manifest(manifest, "best", mux_available=False)

    assert NO_AUDIO_TRACK_REASON in (manifest.degraded_reason or "")
    assert MUX_UNAVAILABLE_REASON not in (manifest.degraded_reason or "")


# --- "smallest" answers with a size, not with an unknown (2026-08-20) --------


def test_smallest_prefers_a_rendition_that_declares_a_size() -> None:
    """Measured on the real Reel: `smallest` returned one of the three mp4
    rows that declare no dimensions, ahead of a 720x1280 that does. No width
    and no height is not a claim to be small; it is no claim at all."""
    unsized = Variant(url="u", ext="mp4", has_audio=True)
    item = MediaItem(index=0, kind="video", variants=[unsized, PORTRAIT_720, PORTRAIT_1080])

    apply_policy(item, "smallest")

    assert item.chosen is PORTRAIT_720


def test_smallest_still_answers_when_nothing_declares_a_size() -> None:
    """The other half: when no row carries dimensions the unsized rows are
    all there is, and refusing to choose would fail a post over a field the
    source simply did not send."""
    unsized = Variant(url="u", ext="mp4", has_audio=True)
    item = MediaItem(index=0, kind="video", variants=[unsized])

    apply_policy(item, "smallest")

    assert item.chosen is unsized


def test_the_withheld_rung_is_still_named_when_the_choice_comes_up_empty() -> None:
    """Failing is only half of it: the 1080p rendition exists and the reason
    it could not be used has to survive into `degradedReason`, or the user is
    told "no" with no way to learn why."""
    manifest = apply_policy_to_manifest(reel_manifest(track_recorded=False), "best")
    assert manifest.degraded is True
    assert NO_AUDIO_TRACK_REASON in (manifest.degraded_reason or "")
    assert "1080p" in (manifest.degraded_reason or ""), (
        "the short side is the number a person means, even on a 1080x1920 Reel"
    )
    assert "no other rendition of it can be completed" in (manifest.degraded_reason or "")
    assert "offered instead" not in (manifest.degraded_reason or ""), (
        "nothing was offered instead; the sentence must not describe a file "
        "the user is not getting"
    )


def test_smallest_does_not_return_the_sound_track_of_a_healthy_manifest() -> None:
    """Independent of the withholding path: with the track recorded nothing
    is withheld at all, and `smallest` still used to return the `.m4a`
    because it sorts below every rendition on `(height, bitrate, width)`.
    Same defect as the yt-dlp adapter's itag 139 (D-69), one layer up."""
    manifest = apply_policy_to_manifest(reel_manifest(track_recorded=True), "smallest")
    chosen = manifest.items[0].chosen
    assert chosen is DASH_720_LOW
    assert chosen.ext != "m4a"


def test_the_video_rendition_is_still_reached_when_the_track_is_recorded() -> None:
    """The other direction of the calibration: withholding the sound row must
    not cost the rendition it belongs to."""
    manifest = apply_policy_to_manifest(reel_manifest(track_recorded=True), "best")
    assert manifest.items[0].chosen is DASH_1080
    assert manifest.degraded is False


def test_a_progressive_rendition_with_no_dimensions_is_still_selectable() -> None:
    """The rule this fix is NOT allowed to be.

    "A variant with no width or height is not a video" would have been the
    obvious reading, and it is wrong: the Instagram capture in
    `tests/fixtures/instagram` carries three progressive mp4 variants with
    `hasAudio=True` and no dimensions at all, and on a machine with no
    ffmpeg they are the only rows that can be downloaded. Withholding those
    would trade an audio file for no file.
    """
    item = MediaItem(
        index=0,
        kind="video",
        variants=[
            Variant(url="p", ext="mp4", has_audio=True),  # no width, no height
            DASH_1080,
        ],
    )
    apply_policy(item, "best", mux_available=False)
    assert item.chosen is not None and item.chosen.ext == "mp4"
    assert item.chosen.needs_mux is False


def test_the_rows_that_never_reached_the_menu_are_counted() -> None:
    """A silent filter is the thing this project keeps being bitten by, so
    the count is reported the same way the adapter reports its own (D-69).
    The GUI already turns `excluded` into a `formats_excluded` notice."""
    manifest = apply_policy_to_manifest(reel_manifest(track_recorded=False), "best")
    assert [(entry.reason, entry.count) for entry in manifest.excluded] == [("audio_only", 1)]


def test_the_count_joins_the_adapters_row_rather_than_shadowing_it() -> None:
    """Two `audio_only` entries would read as two separate findings."""
    manifest = reel_manifest(track_recorded=False)
    manifest.excluded = [ExcludedFormats(reason="audio_only", count=6)]

    apply_policy_to_manifest(manifest, "best")

    assert [(entry.reason, entry.count) for entry in manifest.excluded] == [("audio_only", 7)]


def test_a_manifest_of_renditions_only_still_reports_nothing_excluded() -> None:
    """The negative half of the calibration: a filter that always finds
    something to report is not measuring anything."""
    manifest = apply_policy_to_manifest(mux_manifest(), "best")
    assert manifest.excluded == []


def test_the_ytdlp_bridge_agrees_with_the_native_path_about_portrait() -> None:
    """Phase 2 §2.3: the bridge differs per platform, the semantics do not.
    The selector language has no arithmetic, so `min(width, height) <= n` is
    expressed as a height-filtered pool followed by a width-filtered one."""
    selector = to_ytdlp_format_selector(MaxHeight(1080))
    assert "[width<=1080]" in selector, "portrait would fall out of every pool"
    assert selector.index("[height<=1080]") < selector.index("[width<=1080]"), (
        "landscape must match first, or a portrait-shaped pool could claim it"
    )
