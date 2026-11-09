"""Tests for `mfp.stack`'s pure logic.

Every rule here exists because a real sample broke a simpler one, so each
test names the measurement it protects. Nothing in this file touches ffmpeg
or the network: the parts that do are thin wrappers, and the parts that
decide anything are the ones below.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from mfp import captions as captions_mod
from mfp import stack as stack_mod
from mfp.mediatool import run_tool
from mfp.captions import caption_sidecars, pick_caption_track
from mfp.cues import (
    Cue,
    caption_cues,
    cue_lines,
    group_lines,
    is_rolling,
    parse_timecode,
    parse_transcript,
    read_cue_lines,
    split_block,
    unique_lines,
)
from mfp.errors import MediaToolFailed, StackError, UsageError
from mfp.stack import (
    apply_settings,
    parse_roi,
    run_stack,
    segment_stable,
    window_args,
)

# A YouTube automatic-caption SRT in miniature: two-line rolling cues, each
# repeating the previous line, with the 0.01 s transition cues in between.
# Measured on the real thing: 47 cues over 50 s carrying 25 distinct lines.
ROLLING_SRT = """1
00:00:10,000 --> 00:00:11,500
line one
line two

2
00:00:11,500 --> 00:00:11,510
line two

3
00:00:11,510 --> 00:00:13,000
line two
line three

4
00:00:13,000 --> 00:00:14,800
line three
line four
"""

# What speech recognition produces: one cue per utterance, nothing repeated
# from the cue before it -- and short agreements that recur, which is the
# shape the whole-file de-duplication used to delete (「老師的設計講解」,
# UAT 2026-08-28).
SPOKEN_SRT = """1
00:00:01,000 --> 00:00:02,000
嗯

2
00:00:02,500 --> 00:00:05,000
那我們開始

3
00:00:10,000 --> 00:00:11,000
好

4
00:00:20,000 --> 00:00:24,000
這裡是重點

5
00:00:25,000 --> 00:00:26,000
嗯
"""


class TestParseTimecode:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("90", 90.0),
            ("1:30", 90.0),
            ("1:30.5", 90.5),
            ("00:03:50", 230.0),
            ("00:00:01,500".replace(",", "."), 1.5),
        ],
    )
    def test_accepts_common_shapes(self, raw, expected):
        assert parse_timecode(raw) == pytest.approx(expected)

    @pytest.mark.parametrize("raw", ["", "  ", "abc", "1:2:3:4", "-5"])
    def test_rejects_nonsense(self, raw):
        with pytest.raises(UsageError):
            parse_timecode(raw)


class TestUniqueLines:
    def test_rolling_captions_collapse_to_distinct_lines(self):
        """The unit is the LINE, not the cue.

        Four cues carry four distinct lines here. Treating cues as units
        would stack near-identical strips -- the failure this rule exists
        to prevent.
        """
        got = unique_lines(ROLLING_SRT, 0.0, 60.0)
        assert [t for _, t in got] == ["line one", "line two", "line three", "line four"]

    def test_first_appearance_is_the_timestamp(self):
        got = dict((text, t) for t, text in unique_lines(ROLLING_SRT, 0.0, 60.0))
        assert got["line two"] == pytest.approx(10.0)   # not 11.5, where it repeats
        assert got["line three"] == pytest.approx(11.51)

    def test_window_excludes_cues_outside_it(self):
        got = unique_lines(ROLLING_SRT, 13.0, 60.0)
        assert [t for _, t in got] == ["line three", "line four"]

    def test_a_cue_straddling_the_window_edge_is_kept_whole(self):
        """Half a cue is not a thing: a cue that overlaps the window at all
        contributes both of its lines, or the strip would show a line the
        viewer never saw complete."""
        got = unique_lines(ROLLING_SRT, 12.0, 60.0)
        assert [t for _, t in got] == ["line two", "line three", "line four"]

    def test_strips_markup(self):
        srt = "1\n00:00:01,000 --> 00:00:02,000\n<c.colorE5E5E5>tagged</c>\n"
        assert [t for _, t in unique_lines(srt, 0.0, 10.0)] == ["tagged"]

    def test_accepts_webvtt_timestamps(self):
        vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nvtt line\n"
        assert [t for _, t in unique_lines(vtt, 0.0, 10.0)] == ["vtt line"]

    def test_empty_input_is_no_lines_not_an_error(self):
        assert unique_lines("", 0.0, 10.0) == []


class TestGroupLines:
    def test_groups_and_carries_the_next_start_as_the_end(self):
        lines = [(1.0, "a"), (2.0, "b"), (3.0, "c"), (4.0, "d")]
        cues = group_lines(lines, 2)
        # The last strip has no successor to end at, so it gets a fixed tail.
        assert cues == [Cue(1.0, 3.0, "a\nb"), Cue(3.0, 6.5, "c\nd")]

    def test_trailing_partial_group_is_kept(self):
        cues = group_lines([(1.0, "a"), (2.0, "b"), (3.0, "c")], 2)
        assert len(cues) == 2
        assert cues[-1].text == "c"

    def test_rejects_zero_per_group(self):
        with pytest.raises(UsageError):
            group_lines([(1.0, "a")], 0)


class TestSegmentStable:
    def test_a_run_of_changed_frames_is_one_transition(self):
        """A subtitle swap takes several frames.

        Counting each of them would split one line across several strips --
        exactly the defect that made the first hard-path run unusable.
        """
        diffs = [0, 0, 0, 0, 9, 9, 9, 0, 0, 0, 0, 0, 9, 0, 0, 0, 0, 0]
        segs = segment_stable(diffs, fps=2.0, threshold=6.0, min_hold=0.5)
        assert len(segs) == 3

    def test_short_holds_are_dropped(self):
        """Flicker is not a subtitle. Three 1.0 s holds fall under a 1.5 s
        floor; only the long tail survives."""
        diffs = [0, 9, 0, 9, 0, 9, 0, 0, 0, 0, 0, 0]
        segs = segment_stable(diffs, fps=2.0, threshold=6.0, min_hold=1.5)
        assert segs == [(2.5, 6.0)]

    def test_holds_exactly_at_the_floor_are_kept(self):
        diffs = [0, 9, 0, 9, 0, 9, 0, 0, 0, 0, 0, 0]
        segs = segment_stable(diffs, fps=2.0, threshold=6.0, min_hold=1.0)
        assert segs == [(0.5, 1.5), (1.5, 2.5), (2.5, 6.0)]

    def test_no_change_is_one_segment_spanning_everything(self):
        segs = segment_stable([0.0] * 12, fps=2.0, threshold=6.0, min_hold=0.5)
        assert segs == [(0.0, 6.0)]

    def test_below_min_hold_everywhere_yields_nothing(self):
        segs = segment_stable([0.0] * 3, fps=2.0, threshold=6.0, min_hold=5.0)
        assert segs == []


class TestParseRoi:
    def test_parses_pixel_bounds(self):
        assert parse_roi("1300:1545", 1920) == (1300, 1545)

    @pytest.mark.parametrize(
        "raw,height",
        [
            ("1300", 1920),          # missing half
            ("a:b", 1920),           # not numbers
            ("1545:1300", 1920),     # inverted
            ("1300:2000", 1920),     # past the bottom edge
            ("-10:100", 1920),       # past the top edge
            ("100:100", 1920),       # empty band
        ],
    )
    def test_rejects_bad_bounds(self, raw, height):
        with pytest.raises(UsageError):
            parse_roi(raw, height)


TRANSCRIPT = """==> Some Show <==
00:00:00
first block of speech

00:00:10
second block

00:00:20
third block
"""


class TestIsRolling:
    """Which reader a caption file gets, and why it is decided per FILE.

    The negative control matters as much as the positive one: a gate that
    answers "rolling" for everything is the defect being repaired, not the
    repair.
    """

    def test_the_rolling_fixture_is_rolling(self):
        assert is_rolling(caption_cues(ROLLING_SRT)) is True

    def test_ordinary_cues_are_not(self):
        assert is_rolling(caption_cues(SPOKEN_SRT)) is False

    def test_one_cue_cannot_repeat_anything(self):
        assert is_rolling(caption_cues("1\n00:00:01,000 --> 00:00:02,000\nhi\n")) is False

    def test_a_single_adjacent_repeat_is_not_a_rolling_file(self):
        """Two 「嗯」 in a row is a person agreeing twice. The threshold has
        to sit above that or the faithful reader never runs."""
        srt = SPOKEN_SRT + """
6
00:00:30,000 --> 00:00:31,000
嗯

7
00:00:31,000 --> 00:00:32,000
嗯
"""
        assert is_rolling(caption_cues(srt)) is False


class TestCueLines:
    def test_every_cue_survives_including_the_repetitions(self):
        """The defect this file is the regression for: 「嗯」 and 「好」 were
        recognised, written to the `.srt` and the `.txt`, and then deleted on
        the way to the screen by a whole-file de-duplication."""
        got = [t for _, t in cue_lines(SPOKEN_SRT, 0.0, 60.0)]
        assert got == ["嗯", "那我們開始", "好", "這裡是重點", "嗯"]

    def test_one_entry_per_cue_so_indices_line_up_with_caption_cues(self):
        """An index into these lines has to name the same cue an index into
        `caption_cues` names, and only equal counts make that true."""
        from mfp.cues import caption_cues

        assert len(cue_lines(SPOKEN_SRT, 0.0, float("inf"))) == len(
            caption_cues(SPOKEN_SRT)
        )

    def test_a_multi_line_cue_becomes_one_entry(self):
        srt = "1\n00:00:01,000 --> 00:00:02,000\nfirst half\nsecond half\n"
        assert [t for _, t in cue_lines(srt, 0.0, 10.0)] == ["first half second half"]

    def test_window_excludes_cues_outside_it(self):
        got = [t for _, t in cue_lines(SPOKEN_SRT, 20.0, 60.0)]
        assert got == ["這裡是重點", "嗯"]


class TestReadCueLines:
    def test_srt_is_detected_by_its_arrow(self):
        lines, is_transcript = read_cue_lines(ROLLING_SRT, 0.0, 60.0)
        assert is_transcript is False
        assert [t for _, t in lines][0] == "line one"

    def test_rolling_captions_still_collapse(self):
        """The behaviour the faithful reader must not have taken away: this
        is what `unique_lines` was written for and it is still measured."""
        lines, _ = read_cue_lines(ROLLING_SRT, 0.0, 60.0)
        assert [t for _, t in lines] == [
            "line one", "line two", "line three", "line four"
        ]

    def test_an_ordinary_caption_file_is_read_whole(self):
        lines, is_transcript = read_cue_lines(SPOKEN_SRT, 0.0, 60.0)
        assert is_transcript is False
        assert [t for _, t in lines] == ["嗯", "那我們開始", "好", "這裡是重點", "嗯"]

    def test_transcript_is_detected_by_absence_of_one(self):
        lines, is_transcript = read_cue_lines(TRANSCRIPT, 0.0, 60.0)
        assert is_transcript is True
        assert [t for _, t in lines] == [
            "first block of speech", "second block", "third block"
        ]

    def test_a_block_ends_where_the_next_one_starts(self):
        """A transcript carries no end times, so block 0 runs until block 1
        begins. A window opening at 9 s therefore still overlaps it."""
        lines = parse_transcript(TRANSCRIPT, 9.0, 11.0, chars=200)
        assert [t for _, t in lines] == ["first block of speech", "second block"]

    def test_a_window_clear_of_a_block_excludes_it(self):
        lines = parse_transcript(TRANSCRIPT, 10.0, 11.0, chars=200)
        assert [t for _, t in lines] == ["second block"]

    def test_transcript_timestamps_are_the_block_starts(self):
        lines = parse_transcript(TRANSCRIPT, 0.0, 60.0, chars=200)
        assert [round(t) for t, _ in lines] == [0, 10, 20]


class TestSplitBlock:
    def test_a_paragraph_becomes_strip_sized_pieces(self):
        """Whole blocks rendered six rows tall and buried the picture; that
        is what this split exists to prevent."""
        text = " ".join(["word"] * 40)          # 199 chars
        pieces = split_block(0.0, 8.0, text, chars=70)
        assert len(pieces) > 1
        assert all(len(p) <= 70 for _, p in pieces)

    def test_no_word_is_lost_or_duplicated(self):
        text = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"
        pieces = split_block(0.0, 8.0, text, chars=25)
        assert " ".join(p for _, p in pieces) == text

    def test_timestamps_are_interpolated_across_the_block(self):
        pieces = split_block(10.0, 18.0, " ".join(["word"] * 40), chars=70)
        times = [t for t, _ in pieces]
        assert times[0] == pytest.approx(10.0)      # the one real timestamp
        assert times == sorted(times)
        assert all(10.0 <= t < 18.0 for t in times)

    def test_a_word_longer_than_the_budget_still_gets_its_own_piece(self):
        pieces = split_block(0.0, 2.0, "supercalifragilistic ok", chars=5)
        assert [p for _, p in pieces] == ["supercalifragilistic", "ok"]

    def test_empty_text_yields_nothing(self):
        assert split_block(0.0, 2.0, "   ", chars=70) == []


class TestPickCaptionTrack:
    """Which caption track a URL gets when nobody named one.

    The shape here is taken from a real `yt-dlp -J`: no written subtitles at
    all, and automatic captions in 100+ languages because YouTube offers a
    machine translation of the original into every one of them. Picking by
    a hardcoded 'en' would hand back fluent English nobody said.
    """

    AUTO = {"en": {}, "en-orig": {}, "zh-Hant": {}, "es": {}, "fr": {}}

    def test_named_language_prefers_written_captions(self):
        assert pick_caption_track({"en": {}}, self.AUTO, "en", "en") == ("en", False)

    def test_named_language_falls_back_to_automatic(self):
        assert pick_caption_track({}, self.AUTO, "en", "zh-Hant") == ("zh-Hant", True)

    def test_named_language_that_is_absent_is_an_error_listing_options(self):
        with pytest.raises(StackError) as exc:
            pick_caption_track({}, self.AUTO, "en", "ja")
        assert "ja" in str(exc.value)

    def test_orig_prefers_written_captions_in_the_spoken_language(self):
        manual = {"en": {}, "de": {}}
        assert pick_caption_track(manual, self.AUTO, "en", "orig") == ("en", False)

    def test_orig_takes_a_lone_written_track_whatever_it_is(self):
        assert pick_caption_track({"de": {}}, self.AUTO, None, "orig") == ("de", False)

    def test_orig_finds_the_original_language_automatic_track(self):
        """`en-orig` is the machine transcript of what was actually said;
        plain `en` on a non-English video is a translation of it."""
        assert pick_caption_track({}, self.AUTO, "en", "orig") == ("en-orig", True)

    def test_orig_finds_an_orig_track_even_with_no_declared_language(self):
        assert pick_caption_track({}, self.AUTO, None, "orig") == ("en-orig", True)

    def test_orig_falls_back_to_the_declared_language(self):
        auto = {"en": {}, "es": {}}
        assert pick_caption_track({}, auto, "es", "orig") == ("es", True)

    def test_orig_refuses_to_guess_between_ambiguous_tracks(self):
        """Several written tracks, no declared language, no -orig row: any
        pick would be a coin toss, so it asks instead."""
        with pytest.raises(StackError) as exc:
            pick_caption_track({"en": {}, "de": {}}, {"en": {}, "de": {}}, None, "orig")
        assert "--sub-lang" in str(exc.value)

    def test_no_captions_at_all_says_so(self):
        with pytest.raises(StackError) as exc:
            pick_caption_track({}, {}, None, "orig")
        assert "none" in str(exc.value)


class TestWindowArgs:
    """`--from`/`--to` have to reach ffmpeg, not just filter its output.

    Measured 2026-08-23 during the M2 acceptance run: `stack --roi` on a
    2151 s 4K clip decoded the WHOLE file -- 5,781 sample frames written
    before the user killed it, on the way to about 12,900 -- because the
    window was applied only to the segments that came back. A window that
    the caller can see in the argument list is a window that cannot quietly
    stop being applied.
    """

    def test_a_window_becomes_an_input_seek_and_a_duration(self):
        assert window_args(60.0, 100.0) == ["-ss", "60.000", "-t", "40.000"]

    def test_from_the_start_needs_no_seek(self):
        assert window_args(0.0, 40.0) == ["-t", "40.000"]

    def test_no_end_means_run_to_the_end_of_the_file(self):
        assert window_args(12.5, None) == ["-ss", "12.500"]

    def test_a_window_of_nothing_asks_for_nothing(self):
        assert window_args(0.0, 0.0) == []


class TestCaptionSidecars:
    def test_finds_caption_files_saved_under_the_video_stem(self, tmp_path):
        video = tmp_path / "clip_00_1080p.mp4"
        video.touch()
        (tmp_path / "clip_00_1080p.en.srt").touch()
        (tmp_path / "clip_00_1080p.zh-Hant.vtt").touch()
        (tmp_path / "somebody_else.srt").touch()
        (tmp_path / "clip_00_1080p.mp4.part").touch()
        assert [p.name for p in caption_sidecars(video)] == [
            "clip_00_1080p.en.srt",
            "clip_00_1080p.zh-Hant.vtt",
        ]

    def test_a_bracket_in_the_name_is_a_character_not_a_pattern(self, tmp_path):
        """Downloads are named after posts, and post titles contain `[`.

        `Path.glob` would read those brackets as a character class and match
        nothing.
        """
        video = tmp_path / "a [4K] talk.mp4"
        video.touch()
        (tmp_path / "a [4K] talk.en.srt").touch()
        assert [p.name for p in caption_sidecars(video)] == ["a [4K] talk.en.srt"]

    def test_nothing_beside_it_is_an_empty_list_not_an_error(self, tmp_path):
        video = tmp_path / "clip.mp4"
        video.touch()
        assert caption_sidecars(video) == []


class TestResolveCaptionSource:
    """`--subs` naming a file that is not there.

    The refusal branch raised an exception the module had never imported, so
    the one thing a user does wrong with this flag produced a NameError
    instead of the sentence written for it. Nothing caught it: the name
    resolves at CALL time, and no test had ever passed this function a path
    that does not exist -- a missing input shape, not wrong logic (P-42).
    """

    def test_a_caption_file_that_is_not_there_is_a_usage_error(self, tmp_path):
        from mfp.captions import resolve_caption_source
        from mfp.errors import UsageError

        with pytest.raises(UsageError, match="no such caption file"):
            resolve_caption_source(
                tmp_path / "clip.mp4", subs=str(tmp_path / "missing.srt")
            )

    def test_a_caption_file_that_is_there_is_taken_as_it_stands(self, tmp_path):
        from mfp.captions import resolve_caption_source

        subs = tmp_path / "hand-edited.srt"
        subs.touch()
        assert resolve_caption_source(tmp_path / "clip.mp4", subs=str(subs)) == subs

    def test_no_source_at_all_resolves_to_nothing_rather_than_raising(self, tmp_path):
        """The burned-in path, where the caller has to say so itself."""
        from mfp.captions import resolve_caption_source

        assert resolve_caption_source(tmp_path / "clip.mp4") is None


def _stub_ffmpeg(monkeypatch, *, height=1920, duration=600.0, white=1.0):
    """Replace everything in `stack` that shells out, recording what it was
    asked for. What is left is the orchestration, which is where both of the
    window defects lived."""
    seen: dict[str, object] = {"grabs": [], "burns": []}

    monkeypatch.setattr(stack_mod, "probe_video", lambda _p: (1080, height, duration))

    def fake_grab(video, t, dest):
        seen["grabs"].append(round(float(t), 3))
        Image.new("RGB", (1080, height), (0, 0, 0)).save(dest)
        return Path(dest)

    def fake_burn(video, t, text, dest, opts):
        seen["burns"].append((round(float(t), 3), text))
        Image.new("RGB", (1080, height), (0, 0, 0)).save(dest)
        return Path(dest)

    monkeypatch.setattr(stack_mod, "grab_frame", fake_grab)
    monkeypatch.setattr(stack_mod, "burn_frame", fake_burn)
    monkeypatch.setattr(
        stack_mod, "band_white_fraction", lambda *a, **k: white
    )
    monkeypatch.setattr(stack_mod, "tight_rows", lambda *a, **k: None)
    monkeypatch.setattr(
        stack_mod, "measure_boxes",
        lambda burned, clean, threshold=40: [(1300, 1500)] * len(list(burned)),
    )
    return seen


class TestHardPathWindow:
    def test_the_window_is_handed_to_the_scan(self, monkeypatch, tmp_path):
        seen = _stub_ffmpeg(monkeypatch)

        def fake_series(video, band, width, workdir, opts, *, start=0.0,
                        end=None, say=None, should_cancel=None):
            seen["window"] = (start, end)
            # The scan is the long pass, so the stop button has to reach it:
            # a cancel hook that only the frame loops see does nothing on the
            # runs slow enough to want one.
            seen["cancellable"] = should_cancel is not None
            return [0.0] * 60

        monkeypatch.setattr(stack_mod, "roi_difference_series", fake_series)
        video = tmp_path / "v.mp4"
        video.touch()
        run_stack(
            video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
            roi="1300:1545", start=60.0, end=100.0,
        )
        assert seen["window"] == (60.0, 100.0)
        assert seen["cancellable"] is True

    def test_segment_times_are_read_back_in_the_file_s_own_timeline(
        self, monkeypatch, tmp_path
    ):
        """The scan now starts at the window, so sample 0 is no longer t=0.

        Without the shift every strip would be grabbed from the opening
        seconds of the video -- the right number of strips, all of them the
        wrong picture.
        """
        seen = _stub_ffmpeg(monkeypatch)
        monkeypatch.setattr(
            stack_mod, "roi_difference_series",
            lambda *a, **k: [0.0] * 30,
        )
        video = tmp_path / "v.mp4"
        video.touch()
        run_stack(
            video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
            roi="1300:1545", start=300.0, end=305.0,
        )
        assert seen["grabs"] and min(seen["grabs"]) >= 300.0

    def test_a_long_window_with_no_text_in_the_band_is_refused_before_the_scan(
        self, monkeypatch, tmp_path
    ):
        seen = _stub_ffmpeg(monkeypatch, white=0.0)

        def fake_series(*a, **k):
            raise AssertionError("the scan must not start after a failed pre-check")

        monkeypatch.setattr(stack_mod, "roi_difference_series", fake_series)
        video = tmp_path / "v.mp4"
        video.touch()
        with pytest.raises(StackError) as exc:
            run_stack(
                video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
                roi="1300:1545", start=0.0, end=600.0,
            )
        # It has to name the other path: a video whose captions are a
        # separate track is the commonest way to arrive here.
        assert "--subs" in str(exc.value)
        assert "1300-1545" in str(exc.value)

    def test_a_short_window_skips_the_pre_check(self, monkeypatch, tmp_path):
        """On a short clip the scan is cheaper than the guard, and the guard
        can only sample -- so it is not allowed to veto what it cannot see."""
        seen = _stub_ffmpeg(monkeypatch, white=0.0, duration=30.0)
        monkeypatch.setattr(
            stack_mod, "roi_difference_series", lambda *a, **k: [0.0] * 30
        )
        video = tmp_path / "v.mp4"
        video.touch()
        with pytest.raises(StackError) as exc:
            run_stack(
                video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
                roi="1300:1545",
            )
        assert "no subtitle-bearing frames" in str(exc.value)


class TestSoftPathBurn:
    SRT = "\n\n".join(
        f"{i}\n00:0{i}:00,000 --> 00:0{i}:02,000\nline {i}" for i in range(1, 4)
    )

    def test_each_cue_is_rendered_onto_its_own_frame(self, monkeypatch, tmp_path):
        """Not onto a re-encode of the whole clip.

        The old path encoded every frame between the first cue and the last
        to read at most `max_strips` of them back out -- minutes of x264 on
        a long 4K source, for 24 pictures.
        """
        seen = _stub_ffmpeg(monkeypatch)
        subs = tmp_path / "c.srt"
        subs.write_text(self.SRT, encoding="utf-8")
        video = tmp_path / "v.mp4"
        video.touch()

        result = run_stack(
            video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
            subs=subs, opts={"lines_per_strip": 1},
        )

        assert result.source == "soft"
        assert [text for _, text in seen["burns"]] == ["line 1", "line 2", "line 3"]
        # One clean frame per burned frame, at the same timestamps: that
        # pairing is what `measure_boxes` differences.
        assert seen["grabs"] == [t for t, _ in seen["burns"]]


class TestApplySettings:
    """The look block was unreachable from the command line.

    The M2 checklist told the reader to change `transcript_chars` for longer
    or shorter strips; there was no way to do it short of editing the module.
    """

    def test_values_take_the_type_of_the_default(self):
        got = apply_settings(["font_size=20", "detect_fps=4", "tight_strips=false"])
        assert got == {"font_size": 20, "detect_fps": 4.0, "tight_strips": False}
        assert isinstance(got["detect_fps"], float)

    def test_an_unknown_key_answers_with_the_whole_list(self):
        with pytest.raises(UsageError) as exc:
            apply_settings(["fontsize=20"])
        assert "transcript_chars" in str(exc.value)

    def test_a_value_of_the_wrong_type_names_the_type_it_wanted(self):
        with pytest.raises(UsageError) as exc:
            apply_settings(["font_size=large"])
        assert "int" in str(exc.value)

    def test_a_setting_with_fixed_choices_rejects_anything_else(self):
        assert apply_settings(["head_mode=full"]) == {"head_mode": "full"}
        with pytest.raises(UsageError):
            apply_settings(["head_mode=sideways"])

    def test_a_bare_key_is_a_usage_error_not_a_none(self):
        with pytest.raises(UsageError):
            apply_settings(["font_size"])


class TestWindowPastTheEnd:
    """A window past the end of the clip has to name the argument that is
    wrong -- and `--to` is not it when the caller never typed one."""

    def test_from_past_the_end_with_no_to_names_from(self, monkeypatch, tmp_path):
        _stub_ffmpeg(monkeypatch, duration=68.4)
        video = tmp_path / "v.mp4"
        video.touch()
        with pytest.raises(UsageError) as exc:
            run_stack(
                video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
                roi="1300:1545", start=300.0,
            )
        assert "--from 300s" in str(exc.value) and "68.4s video" in str(exc.value)

    def test_an_explicit_to_that_clamps_to_nothing_says_the_same(
        self, monkeypatch, tmp_path
    ):
        _stub_ffmpeg(monkeypatch, duration=68.4)
        monkeypatch.setattr(
            stack_mod, "roi_difference_series",
            lambda *a, **k: pytest.fail("no scan should be attempted"),
        )
        video = tmp_path / "v.mp4"
        video.touch()
        with pytest.raises(UsageError) as exc:
            run_stack(
                video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
                roi="1300:1545", start=300.0, end=360.0,
            )
        assert "at or past the end" in str(exc.value)

    def test_to_before_from_still_names_both(self, monkeypatch, tmp_path):
        _stub_ffmpeg(monkeypatch, duration=68.4)
        video = tmp_path / "v.mp4"
        video.touch()
        with pytest.raises(UsageError) as exc:
            run_stack(
                video=video, out=tmp_path / "o.jpg", workdir=tmp_path / "w",
                roi="1300:1545", start=50.0, end=30.0,
            )
        assert "--to (30)" in str(exc.value) and "--from (50)" in str(exc.value)


class TestCancellation:
    """Stop has to mean stop, not "stop after this frame's 4K seek"."""

    def test_a_cancelled_run_stops_between_frames_and_writes_no_image(
        self, monkeypatch, tmp_path
    ):
        seen = _stub_ffmpeg(monkeypatch)
        monkeypatch.setattr(
            stack_mod, "roi_difference_series", lambda *a, **k: [0.0] * 30
        )
        video = tmp_path / "v.mp4"
        video.touch()
        out = tmp_path / "o.jpg"
        with pytest.raises(stack_mod.StackCancelled):
            run_stack(
                video=video, out=out, workdir=tmp_path / "w",
                roi="1300:1545", start=0.0, end=5.0,
                should_cancel=lambda: True,
            )
        assert not out.exists()
        assert seen["grabs"] == [], "it must not grab a frame it was told to skip"

    def test_a_cancellation_is_not_a_taxonomy_error(self):
        """It earns no wire code and no error bundle: nothing failed."""
        from mfp.errors import MfpError

        assert not issubclass(stack_mod.StackCancelled, MfpError)


class TestMissingApparatus:
    """"The program is not here" is a different state from "it ran and failed".

    Only the second was modelled: `_run` mapped a non-zero exit to
    `media_tool_failed` and let `FileNotFoundError` escape untouched. On a
    machine without yt-dlp that meant a Python traceback on the CLI and, over
    HTTP, a 500 carrying no `errorCode` -- which breaks the contract that
    every failure carries one. The project had modelled this correctly for
    `mfp doctor` since M1 and nowhere else.
    """

    def test_an_absent_program_is_dependency_missing_not_a_traceback(self):
        from mfp.errors import DependencyMissingError

        with pytest.raises(DependencyMissingError) as caught:
            run_tool(["definitely-not-installed-xyz", "--version"])
        assert caught.value.error_code == "dependency_missing"
        assert caught.value.exit_code == 6
        # Actionable: which program, and what to run to find out more.
        assert "definitely-not-installed-xyz" in str(caught.value)
        assert "mfp doctor" in str(caught.value)

    def test_the_control_still_distinguishes_a_program_that_DID_run(self, tmp_path):
        """The positive control. Without it this pair could both be passing
        because everything now answers `dependency_missing`."""
        not_a_video = tmp_path / "hello.txt"
        not_a_video.write_text("not a video", encoding="utf-8")
        with pytest.raises(MediaToolFailed) as caught:
            stack_mod.probe_video(not_a_video)
        assert caught.value.error_code == "media_tool_failed"

    def test_it_reaches_the_callers_that_shell_out_for_captions(self):
        """One guard in `mediatool.run_tool` covers caption_tracks,
        fetch_captions, probe_video, grab_frame, burn_frame and every ffmpeg
        pass -- which is why that runner is its own module and not copied
        into the two subsystems that share it."""
        from mfp.errors import DependencyMissingError

        with pytest.raises(DependencyMissingError):
            captions_mod.caption_tracks(
                "https://youtu.be/x", executable="definitely-not-installed-xyz"
            )


def test_the_progress_pass_finishes_without_a_name_error(tmp_path) -> None:
    """2026-09-23: every `--roi` run died with `NameError: name 'logs' is
    not defined` after the scan finished -- `_run_progress` logged through a
    module it never imported, and the suite mocks this pass everywhere else.
    A real child process on the real code path is the only thing that sees it.
    """
    import sys

    stack_mod._run_progress(
        [sys.executable, "-c", "print('out_time_us=1000000')"],
        span=1.0, label="scanning", say=lambda _m: None, every=1.0,
    )
