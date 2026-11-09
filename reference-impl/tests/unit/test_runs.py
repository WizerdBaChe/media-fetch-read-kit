"""Tests for `mfp.runs` -- where one analysis keeps its files.

This module replaced a cache keyed on `sha1(resolved path)[:8]` glued to the
end of every file name. The digest was ugly and it was also load-bearing, so
the tests that matter most here are the ones that pin what it was carrying:

  * two `recording.mp3` from two folders must never share a transcript;
  * the same file, however it is spelled, must not be transcribed twice;
  * a second analysis must never write into the first one's folder.

The first of those is the wrong-transcript failure -- a file handed somebody
else's words looks exactly like a right one, which is why it is tested from
three directions rather than one.
"""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from mfp import runs


@pytest.fixture
def root(tmp_path):
    return tmp_path / "out"


def _media(tmp_path, folder: str, name: str = "recording.mp3"):
    path = tmp_path / folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path


class TestKeyFor:
    def test_the_same_file_spelled_two_ways_is_one_key(self, tmp_path):
        """Windows paths are case-insensitive. A key that disagreed would
        pay for the whole transcription a second time."""
        path = tmp_path / "Talk.mp3"
        path.touch()
        assert runs.key_for(path) == runs.key_for(tmp_path / "talk.MP3")

    def test_two_files_with_one_name_are_two_keys(self, tmp_path):
        a = _media(tmp_path, "one")
        b = _media(tmp_path, "two")
        assert runs.key_for(a) != runs.key_for(b)

    def test_a_url_is_itself(self):
        assert runs.key_for("https://youtu.be/abc") == "https://youtu.be/abc"


class TestOpenRun:
    def test_the_folder_is_named_for_the_recording_and_the_time(self, root):
        run = runs.open_run(
            root, "D:/audio/talk.mp3", stem="talk",
            when=datetime(2026, 8, 28, 14, 32), verb='transcript')
        assert run.root.name == "talk_2026-08-28_1432"
        assert run.root.parent == root / runs.STORE_DIR

    def test_no_digest_appears_anywhere_a_person_reads(self, root):
        run = runs.open_run(root, "D:/audio/talk.mp3", stem="talk", verb='transcript')
        assert "-" not in run.root.name.split("_")[0]

    def test_a_second_analysis_never_lands_in_the_first_ones_folder(self, root):
        """A `--refresh` is a second analysis, and the first one's transcript
        may already have been corrected by hand. Overwriting it is the one
        outcome that cannot be undone."""
        when = datetime(2026, 8, 28, 14, 32)
        first = runs.open_run(root, "D:/a/talk.mp3", stem="talk", when=when, verb='transcript')
        second = runs.open_run(root, "D:/a/talk.mp3", stem="talk", when=when, verb='transcript')
        assert first.root != second.root
        assert second.root.name == "talk_2026-08-28_1432-2"

    def test_a_title_that_is_a_path_becomes_a_name(self, root):
        run = runs.open_run(root, "https://x/y", stem="../../etc/passwd", verb='transcript')
        assert run.root.parent == root / runs.STORE_DIR
        assert ".." not in run.root.name

    def test_a_very_long_title_is_cut_short_enough_to_fit(self, root):
        run = runs.open_run(root, "https://x/y", stem="長" * 200, verb='transcript')
        # 60 for the stem plus `_YYYY-MM-DD_HHMM`; the subfolder and the file
        # name still have to fit inside 260 characters after this.
        assert len(run.root.name) <= 60 + 16


class TestDiscardIfUntouched:
    """Undoing an `open_run` that produced nothing (UX walkthrough F2).

    This is the only deleting path in `runs`, and P-78 is why every one of
    these exists: `publish-mirror.ps1` shipped a refusal branch that would
    have destroyed the mirror's history the first time it ever fired,
    because it had never fired. So the REFUSAL is tested here as carefully
    as the removal, with a needle planted where a real defect would enter --
    a file the run actually wrote.
    """

    def test_a_run_that_wrote_nothing_goes_away_completely(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        assert run.marker.is_file()
        assert runs.discard_if_untouched(run) is True
        assert not run.root.exists()

    def test_the_store_itself_is_not_touched(self, root):
        """Only the run's own folder. The `逐字稿/` tree above it holds every
        other analysis on this machine."""
        keeper = runs.open_run(root, "D:/a/keep.mp3", stem="keep", verb='transcript')
        stopped = runs.open_run(root, "D:/a/stop.mp3", stem="stop", verb='transcript')
        runs.discard_if_untouched(stopped)
        assert keeper.root.is_dir()
        assert runs.home(root).is_dir()

    def test_a_run_that_wrote_a_file_is_kept(self, root):
        """The needle, upstream of everything the function does: a partial
        transcript is the user's to look at and delete."""
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        written = run.path_for("talk.zh.srt")
        written.write_text("1\n", encoding="utf-8")
        assert runs.discard_if_untouched(run) is False
        assert written.is_file()
        assert run.marker.is_file(), "the marker for a kept run must survive too"

    def test_an_empty_subfolder_is_enough_to_keep_it(self, root):
        """Narrow on purpose. An empty 字幕檔/ means something reached the
        writing stage, and this function may not reason about what that was.
        """
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        run.subtitles.mkdir(parents=True)
        assert runs.discard_if_untouched(run) is False
        assert run.root.is_dir()

    def test_a_folder_that_is_already_gone_is_not_an_error(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        runs.discard_if_untouched(run)
        assert runs.discard_if_untouched(run) is False


class TestFind:
    def test_the_run_made_from_this_source_comes_back(self, root, tmp_path):
        media = _media(tmp_path, "one")
        made = runs.open_run(root, media, stem="recording", verb='transcript')
        assert runs.find(root, media).root == made.root

    def test_another_file_of_the_same_name_finds_nothing(self, root, tmp_path):
        """The wrong-transcript failure, from the cache's side."""
        runs.open_run(root, _media(tmp_path, "one"), stem="recording", verb='transcript')
        assert runs.find(root, _media(tmp_path, "two")) is None

    def test_the_newest_analysis_wins(self, root, tmp_path):
        media = _media(tmp_path, "one")
        runs.open_run(root, media, stem="recording",
                      when=datetime(2026, 8, 1, 9, 0), verb='transcript')
        newer = runs.open_run(root, media, stem="recording",
                              when=datetime(2026, 8, 28, 9, 0), verb='transcript')
        assert runs.find(root, media).root == newer.root

    def test_nothing_at_all_is_not_an_error(self, root, tmp_path):
        assert runs.find(root, _media(tmp_path, "one")) is None

    def test_a_corrupt_marker_is_a_miss_and_never_a_wrong_hit(
        self, root, tmp_path
    ):
        media = _media(tmp_path, "one")
        run = runs.open_run(root, media, stem="recording", verb='transcript')
        run.marker.write_text("{ not json", encoding="utf-8")
        assert runs.find(root, media) is None

    def test_a_stray_file_in_the_transcripts_folder_is_ignored(
        self, root, tmp_path
    ):
        media = _media(tmp_path, "one")
        runs.home(root).mkdir(parents=True)
        (runs.home(root) / "notes.txt").write_text("hello", encoding="utf-8")
        assert runs.find(root, media) is None


class TestPlace:
    @pytest.mark.parametrize(
        "name,folder",
        [
            ("talk.zh.srt", "字幕檔"),
            ("talk.zh.vtt", "字幕檔"),
            ("talk.zh.txt", "文字檔"),
            ("talk.corrections.diff.txt", "文字檔"),
        ],
    )
    def test_the_two_kinds_of_file_are_separated(self, tmp_path, name, folder):
        assert runs.place(tmp_path, name).parent == tmp_path / folder

    def test_a_machine_record_stays_at_the_top(self, tmp_path):
        """`corrections.json` is neither a subtitle nor something to read.
        A third folder for one file would be worse than the top level."""
        assert runs.place(tmp_path, "talk.corrections.json").parent == tmp_path

    def test_the_folder_is_created(self, tmp_path):
        runs.place(tmp_path, "talk.srt")
        assert (tmp_path / "字幕檔").is_dir()


class TestRunOf:
    def test_a_file_in_a_subfolder_resolves_to_its_run(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        written = run.path_for("talk.zh.srt")
        written.write_text("x", encoding="utf-8")
        assert runs.run_of(written).root == run.root

    def test_a_file_at_the_run_root_resolves_too(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        assert runs.run_of(run.root / "talk.corrections.json").root == run.root

    def test_a_file_somewhere_else_is_not_in_a_run(self, tmp_path):
        loose = tmp_path / "mine.srt"
        loose.write_text("x", encoding="utf-8")
        assert runs.run_of(loose) is None

    def test_a_run_folder_whose_own_name_has_a_dot_resolves_to_itself(
        self, root, tmp_path
    ):
        """`talk.zh_2026-08-29_1432` is what a caption file the user named
        produces. Deciding "file or folder" on the suffix would step straight
        over the folder being asked about."""
        run = runs.open_run(root, tmp_path / "talk.zh.srt", stem="talk.zh", verb='transcript')
        assert "." in run.root.name
        assert runs.run_of(run.root).root == run.root


class TestWorkspaceFor:
    def test_a_transcript_we_made_keeps_its_own_folder(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        written = run.path_for("talk.zh.srt")
        written.write_text("x", encoding="utf-8")
        assert runs.workspace_for(root, written).root == run.root

    def test_a_file_the_user_handed_us_gets_a_folder_rather_than_a_sibling(
        self, root, tmp_path
    ):
        """Writing a corrected copy next to somebody's own file is this
        product littering in a directory that is not its own."""
        mine = tmp_path / "mine" / "notes.zh.srt"
        mine.parent.mkdir()
        mine.write_text("x", encoding="utf-8")

        workspace = runs.workspace_for(root, mine)
        assert workspace.root.parent == root / runs.STORE_DIR
        assert workspace.root.name.startswith("notes.zh_")

    def test_the_second_call_reuses_the_folder_the_first_one_made(
        self, root, tmp_path
    ):
        mine = tmp_path / "notes.zh.srt"
        mine.write_text("x", encoding="utf-8")
        assert (
            runs.workspace_for(root, mine).root
            == runs.workspace_for(root, mine).root
        )


class TestTheMarker:
    def test_the_marker_is_readable_json(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb='transcript')
        payload = json.loads(run.marker.read_text(encoding="utf-8"))
        assert payload["source"] == "D:/a/talk.mp3"
        assert payload["kind"] == "media"
        assert payload["transcripts"] == {}


class TestProducingVerb:
    """`verb` is required and recorded, because the folder name cannot say it.

    Before D-142 this tree held one verb's output and the question could not
    be asked. It now holds several, and the index reports the answer as fact
    -- so a default would let a forgetful caller publish a wrong one.
    """

    def test_the_verb_is_recorded_and_comes_back(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb="brief")
        assert runs.verb_of(run.read_marker()) == "brief"

    def test_a_caller_that_omits_the_verb_is_refused(self, root):
        with pytest.raises(TypeError):
            runs.open_run(root, "D:/a/talk.mp3", stem="talk")

    def test_a_marker_from_before_schema_2_reads_as_transcript(self):
        """Not a fallback -- a fact. `open_run` had exactly one caller when
        markers without this field were written, which is why nothing
        migrates the store."""
        assert runs.verb_of({"key": "x", "source": "y"}) == "transcript"

    def test_an_empty_verb_is_not_taken_at_face_value(self):
        assert runs.verb_of({"verb": ""}) == "transcript"


class TestTier:
    """Ruling R10: a first pass is cleaned raw data, a second pass is an asset."""

    def test_a_new_run_is_raw(self, root):
        run = runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb="transcript")
        assert runs.tier_of(run.read_marker()) == runs.TIER_RAW

    def test_a_promoted_run_reads_as_an_asset(self):
        assert runs.tier_of({"tier": "asset"}) == runs.TIER_ASSET

    def test_an_unreadable_tier_reads_as_raw_not_asset(self):
        """The unsafe direction is calling a rough first pass「worth citing」.
        A value this module does not recognise has not been promoted."""
        assert runs.tier_of({"tier": "ASSET"}) == runs.TIER_RAW
        assert runs.tier_of({"tier": 7}) == runs.TIER_RAW
        assert runs.tier_of({}) == runs.TIER_RAW


class TestLegacyStoreRoots:
    def test_a_clean_root_has_no_legacy_stores(self, root):
        """The negative control. A helper that reported a legacy root on a
        fresh install would make every caller handle a case that cannot
        happen, and would hide the case that can."""
        root.mkdir(parents=True)
        assert runs.legacy_roots(root) == []

    def test_the_old_layouts_are_found_when_they_exist(self, root):
        (root / "逐字稿").mkdir(parents=True)
        (root / "_captions").mkdir(parents=True)
        assert [p.name for p in runs.legacy_roots(root)] == ["逐字稿", "_captions"]

    def test_a_file_of_that_name_is_not_a_store(self, root):
        root.mkdir(parents=True)
        (root / "逐字稿").touch()
        assert runs.legacy_roots(root) == []

    def test_find_still_reaches_an_analysis_made_before_the_rename(
        self, root, tmp_path
    ):
        """P-60's failure, refused: `_captions` was orphaned by simply
        ceasing to be read, and the files are still on disk."""
        media = _media(tmp_path, "one")
        legacy = root / "逐字稿" / "recording_2026-08-01_1200"
        legacy.mkdir(parents=True)
        (legacy / runs.MARKER).write_text(
            json.dumps({"key": runs.key_for(media), "created": "2026-08-01T12:00:00"}),
            encoding="utf-8",
        )
        found = runs.find(root, media)
        assert found is not None and found.root == legacy

    def test_a_run_in_the_live_store_wins_over_an_older_legacy_one(
        self, root, tmp_path
    ):
        media = _media(tmp_path, "one")
        legacy = root / "逐字稿" / "recording_2026-08-01_1200"
        legacy.mkdir(parents=True)
        (legacy / runs.MARKER).write_text(
            json.dumps({"key": runs.key_for(media), "created": "2026-08-01T12:00:00"}),
            encoding="utf-8",
        )
        fresh = runs.open_run(root, media, stem="recording", verb="transcript")
        assert runs.find(root, media).root == fresh.root

    def test_run_of_stops_at_a_legacy_root_too(self, root):
        """Walking past a store root would start testing the output root and
        then every folder up to the drive."""
        stray = root / "逐字稿" / "not-a-run" / "字幕檔" / "talk.srt"
        stray.parent.mkdir(parents=True)
        stray.touch()
        assert runs.run_of(stray) is None


class TestReferenceAdoption:
    """Class D: the glossary and filler list are the user's refined material.

    They governed what may be written into and deleted from a transcript
    while sitting flat among rough output. Moving them is a provenance fix;
    losing one of them in the move would silently change what the corrector
    is allowed to do.
    """

    def test_the_canonical_path_is_under_the_reference_root(self, root):
        assert runs.adopt_reference(root, "_glossary.json") == (
            root / "_reference" / "_glossary.json"
        )

    def test_an_old_copy_is_adopted_with_its_contents(self, root):
        root.mkdir(parents=True)
        (root / "_glossary.json").write_text('{"terms": ["基板"]}', encoding="utf-8")
        adopted = runs.adopt_reference(root, "_glossary.json")
        assert adopted.read_text(encoding="utf-8") == '{"terms": ["基板"]}'

    def test_adoption_copies_and_never_deletes(self, root):
        root.mkdir(parents=True)
        legacy = root / "_glossary.json"
        legacy.write_text('{"terms": ["基板"]}', encoding="utf-8")
        runs.adopt_reference(root, "_glossary.json")
        assert legacy.is_file(), "a half-done move leaves the user with no glossary"

    def test_an_existing_canonical_file_is_never_overwritten(self, root):
        """The user's current list outranks a stale copy at the old path --
        adopting twice must not undo edits made since the first adoption."""
        (root / "_reference").mkdir(parents=True)
        (root / "_reference" / "_glossary.json").write_text("new", encoding="utf-8")
        (root / "_glossary.json").write_text("old", encoding="utf-8")
        adopted = runs.adopt_reference(root, "_glossary.json")
        assert adopted.read_text(encoding="utf-8") == "new"

    def test_nothing_is_created_when_there_is_nothing_to_adopt(self, root):
        path = runs.adopt_reference(root, "_glossary.json")
        assert not path.exists()
