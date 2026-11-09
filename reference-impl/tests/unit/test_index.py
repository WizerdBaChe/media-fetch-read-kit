"""`mfp.index` -- what has been analysed, and nothing about what it said.

Two properties carry ruling R2, and both are tested as properties rather than
as behaviours anyone has to remember:

  * the entry has no content field, and one cannot be smuggled in;
  * the cache can be absent or wrong but never authoritative -- every bad
    state has the same remedy, so none of them can produce a stale answer.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import fields

import pytest

from mfp import index, runs


@pytest.fixture
def root(tmp_path):
    return tmp_path / "out"


def _run(root, source, *, verb="transcript", key=None, stem="talk"):
    return runs.open_run(root, source, stem=stem, verb=verb, key=key)


class TestItRoutesAndDoesNotDescribe:
    """`INV-P6`. The whole point of the ruling."""

    def test_the_entry_has_only_routing_fields(self) -> None:
        assert {f.name for f in fields(index.IndexEntry)} == {
            "source_key", "verb", "pointer", "tier", "promoted_to",
        }

    def test_no_content_field_can_round_trip(self, root) -> None:
        """The negative control. A summary column is what would make this
        index pleasant to read and is exactly what R2 forbids: a rough first
        pass quoted out of its folder reads as a finding."""
        with pytest.raises(TypeError):
            index.IndexEntry(
                source_key="k", verb="brief", pointer="p", summary="a nice line"
            )

    def test_a_summary_in_the_marker_is_not_carried_into_the_entry(
        self, root
    ) -> None:
        made = _run(root, "D:/a/talk.mp3")
        marker = made.read_marker()
        marker["summary"] = "the speaker explains the glass substrate"
        made.marker.write_text(json.dumps(marker), encoding="utf-8")

        row = index.lookup(root, "D:/a/talk.mp3")[0]
        assert not any("substrate" in str(value) for value in row.as_row().values())


class TestRebuild:
    def test_a_run_is_listed_with_its_verb_and_pointer(self, root) -> None:
        made = _run(root, "D:/a/talk.mp3", verb="brief")
        rows = index.rebuild(root)
        assert [(r.verb, r.pointer) for r in rows] == [("brief", str(made.root))]

    def test_two_analyses_of_one_source_are_two_entries(self, root) -> None:
        from datetime import datetime

        runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb="transcript",
                      when=datetime(2026, 8, 1, 12, 0))
        runs.open_run(root, "D:/a/talk.mp3", stem="talk", verb="transcript",
                      when=datetime(2026, 8, 2, 12, 0))
        assert len(index.lookup(root, "D:/a/talk.mp3")) == 2

    def test_a_legacy_root_is_walked(self, root) -> None:
        """P-60's repair. `_captions/` was orphaned by ceasing to be read
        while its files stayed on disk."""
        legacy = root / "逐字稿" / "old_2026-08-01_1200"
        legacy.mkdir(parents=True)
        (legacy / runs.MARKER).write_text(
            json.dumps({"key": "D:/a/old.mp3"}), encoding="utf-8"
        )
        assert [r.pointer for r in index.rebuild(root)] == [str(legacy)]

    def test_a_marker_from_before_schema_2_reads_as_transcript(self, root) -> None:
        legacy = root / "逐字稿" / "old_2026-08-01_1200"
        legacy.mkdir(parents=True)
        (legacy / runs.MARKER).write_text(
            json.dumps({"key": "k"}), encoding="utf-8"
        )
        assert index.rebuild(root)[0].verb == "transcript"

    def test_loose_files_in_a_legacy_root_are_not_runs(self, root) -> None:
        captions = root / "_captions"
        captions.mkdir(parents=True)
        (captions / "talk.zh.srt").write_text("1\n", encoding="utf-8")
        assert index.rebuild(root) == []

    def test_an_unreadable_marker_is_counted_not_swallowed(self, root) -> None:
        """D-136's objection was a PARTIAL map that reads as complete. A walk
        that skipped something has to be able to say how much."""
        broken = runs.home(root) / "broken_2026-09-01_1200"
        broken.mkdir(parents=True)
        (broken / runs.MARKER).write_text("{not json", encoding="utf-8")

        said: list[str] = []
        index.rebuild(root, say=said.append)
        assert index.unreadable_markers(root) == 1
        assert said and "unreadable" in said[0]


class TestTheCacheIsNeverAuthoritative:
    """`INV-P7`. It may be absent or wrong; it may never be believed."""

    def test_a_new_run_invalidates_the_cache(self, root) -> None:
        _run(root, "D:/a/one.mp3", stem="one")
        index.rebuild(root)
        _run(root, "D:/a/two.mp3", stem="two")
        assert len(index.entries(root)) == 2

    def test_a_new_run_invalidates_the_cache_even_at_the_same_timestamp(
        self, root
    ) -> None:
        """The defect the test above found by accident and could not repeat.

        It failed intermittently from 2026-08-31 and its identity was unknown
        for two days, because the condition it needs is two runs created
        inside one Windows clock tick (~15.6 ms) -- which only a test is fast
        enough to do. `_cached` asked whether any marker was mtime-NEWER than
        the cache file; a tie is not newer, so the second run was invisible
        to `mfp analyzed` until something else invalidated the cache.

        Here the tie is FORCED rather than raced, so this fails on the old
        code every time instead of once a fortnight. Everything in the store
        -- both markers and the cache itself -- is stamped with one mtime.
        """
        one = _run(root, "D:/a/one.mp3", stem="one")
        index.rebuild(root)
        two = _run(root, "D:/a/two.mp3", stem="two")

        same = 1_760_000_000
        for path in (
            one.root / runs.MARKER,
            two.root / runs.MARKER,
            runs.home(root) / index.CACHE_FILE,
        ):
            os.utime(path, (same, same))

        assert len(index.entries(root)) == 2

    def test_a_removed_run_invalidates_the_cache_too(self, root) -> None:
        """The other direction, which the mtime comparison never covered at
        all: deleting a run folder makes nothing NEWER than the cache, so the
        old check kept answering with a run that is no longer on disk."""
        _run(root, "D:/a/one.mp3", stem="one")
        gone = _run(root, "D:/a/two.mp3", stem="two")
        index.rebuild(root)
        shutil.rmtree(gone.root)

        assert len(index.entries(root)) == 1

    def test_an_unparseable_cache_rebuilds_rather_than_failing(self, root) -> None:
        made = _run(root, "D:/a/talk.mp3")
        index.rebuild(root)
        (runs.home(root) / index.CACHE_FILE).write_text("{not json", encoding="utf-8")
        assert [r.pointer for r in index.entries(root)] == [str(made.root)]

    def test_a_cache_from_another_schema_rebuilds(self, root) -> None:
        made = _run(root, "D:/a/talk.mp3")
        index.rebuild(root)
        (runs.home(root) / index.CACHE_FILE).write_text(
            json.dumps({"schemaVersion": 99, "entries": []}), encoding="utf-8"
        )
        assert [r.pointer for r in index.entries(root)] == [str(made.root)]

    def test_a_cache_row_of_the_wrong_shape_rebuilds(self, root) -> None:
        made = _run(root, "D:/a/talk.mp3")
        index.rebuild(root)
        (runs.home(root) / index.CACHE_FILE).write_text(
            json.dumps({
                "schemaVersion": index.SCHEMA_VERSION,
                # Current, deliberately. Without it this cache would be
                # rejected for being stale and the assertion below would pass
                # on a build with no row-shape check at all -- the row is the
                # only thing that may be wrong here.
                "fingerprint": index._fingerprint(root),
                "entries": [{"sourceKey": "wrong-casing"}],
            }),
            encoding="utf-8",
        )
        assert [r.pointer for r in index.entries(root)] == [str(made.root)]

    def test_the_cache_is_actually_used_when_current(self, root) -> None:
        """The positive control for the cache itself.

        Without it every test above would pass on a build that had no cache
        at all and rebuilt on every call."""
        _run(root, "D:/a/talk.mp3")
        index.rebuild(root)
        (runs.home(root) / index.CACHE_FILE).write_text(
            json.dumps({
                "schemaVersion": index.SCHEMA_VERSION,
                # The real one, so the cache is genuinely current. Planting a
                # row without it would only prove the cache gets REJECTED,
                # which is what every test above already proves.
                "fingerprint": index._fingerprint(root),
                "entries": [{
                    "source_key": "planted", "verb": "planted",
                    "pointer": "planted", "tier": "raw", "promoted_to": None,
                }],
            }),
            encoding="utf-8",
        )
        assert [r.verb for r in index.entries(root)] == ["planted"]

    def test_a_cache_that_cannot_be_written_still_answers(self, root, monkeypatch) -> None:
        """A read-only store is not a failure of the question being asked.
        The answer is already in hand; the next call pays for the walk."""
        _run(root, "D:/a/talk.mp3")

        def boom(*args, **kwargs):
            raise OSError("read-only")

        monkeypatch.setattr("pathlib.Path.write_text", boom)
        assert len(index.rebuild(root)) == 1


class TestTier:
    def test_a_new_run_is_raw(self, root) -> None:
        _run(root, "D:/a/talk.mp3")
        assert index.rebuild(root)[0].tier == runs.TIER_RAW

    def test_a_promoted_run_carries_its_tier_and_pointer(self, root) -> None:
        """Ruling R10. mfp does not know what the pointer means
        (`INV-P11`) -- it is an opaque string it can route on."""
        made = _run(root, "D:/a/talk.mp3")
        marker = made.read_marker()
        marker["tier"] = runs.TIER_ASSET
        marker["promotedTo"] = "AssetVault:components/quote-card"
        made.marker.write_text(json.dumps(marker), encoding="utf-8")

        row = index.rebuild(root)[0]
        assert row.tier == runs.TIER_ASSET
        assert row.promoted_to == "AssetVault:components/quote-card"
