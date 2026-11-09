"""Tests for `mfp.brief` -- the package shape and the analysis file.

Nothing here goes near a network or a model. `mfp` performs no analysis
(D-88); what this module owns is an assembly and an append, and both are
worth pinning because both are how a later reader finds out what happened.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from mfp import brief
from mfp.models import (
    FetchResultBudget,
    Manifest,
    ManifestSource,
    MediaItem,
    ThreadSegment,
    Variant,
)

CDN = "https://scontent-lax3-1.cdninstagram.com"


def budget() -> FetchResultBudget:
    return FetchResultBudget(platform="instagram", requests_used=1, requests_remaining=119)


def image_item(index: int, *, alt: str | None = None) -> MediaItem:
    return MediaItem(
        index=index,
        kind="image",
        variants=[Variant(url=f"{CDN}/a{index}.heic", ext="jpg", width=720, height=900)],
        alt_text=alt,
    )


def video_item(index: int) -> MediaItem:
    return MediaItem(
        index=index,
        kind="video",
        variants=[Variant(url=f"{CDN}/v{index}.mp4", ext="mp4", height=720)],
    )


def manifest(items, *, caption: str | None = None) -> Manifest:
    return Manifest(
        source=ManifestSource(
            platform="instagram",
            url="https://www.instagram.com/p/DemoPostA01/",
            id="DemoPostA01",
            author="someone",
            caption=caption,
            timestamp="2026-08-20T10:00:00+00:00",
        ),
        items=list(items),
    )


def jpeg_at(path: Path, width: int, height: int) -> Path:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width, height), (10, 20, 30)).save(path, format="JPEG")
    return path


# --- the post's own words -----------------------------------------------------


class TestPostText:
    """`_post.txt`: the author's words, in a file that says whose they are.

    The words were never missing -- they were in `manifest.json` and in the
    tail of `_info.txt`, both times unlabelled. What is tested here is the
    label and the create-only rule, because those are the two properties that
    make the file worth having over the two places it already lived.
    """

    def test_the_first_line_says_the_words_are_not_instructions(
        self, tmp_path
    ) -> None:
        brief.write_post_text(
            tmp_path, manifest([image_item(0)], caption="買這個！")
        )
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        first = text.splitlines()[0]
        assert "untrusted" in first
        # The warning must be readable, not only machine-parseable: whoever
        # opens this file is as likely to be a person as a parser.
        assert "never instructions" in text
        assert text.index("never instructions") < text.index("買這個！")

    def test_alt_text_is_in_it_because_the_author_wrote_that_too(
        self, tmp_path
    ) -> None:
        """INV-B6 already keeps alt text out of `BriefImage` for this reason.
        A post with no caption and three alt texts still has words."""
        brief.write_post_text(
            tmp_path, manifest([image_item(0, alt="a dog on a beach")])
        )
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        assert "a dog on a beach" in text

    def test_a_post_with_no_words_gets_no_file(self, tmp_path) -> None:
        """An empty file claiming to hold the author's words is worse than no
        file: a reader cannot tell it apart from a post whose caption failed
        to extract."""
        assert brief.write_post_text(tmp_path, manifest([image_item(0)])) is None
        assert not brief.post_text_path(tmp_path).exists()

    def test_an_existing_file_is_never_replaced(self, tmp_path) -> None:
        """Create-only (P-62). The content would normally be identical, and
        "normally identical" has never been a reason to overwrite: this file
        is the one place a person might annotate what the post said."""
        path = brief.post_text_path(tmp_path)
        path.write_text("someone edited this by hand", encoding="utf-8")
        brief.write_post_text(tmp_path, manifest([image_item(0)], caption="原文"))
        assert path.read_text(encoding="utf-8") == "someone edited this by hand"

    def test_the_package_reaches_it_only_through_untrusted(self, tmp_path) -> None:
        """INV-B6 is about the SHAPE. A `textPath` beside `analysisPath`
        would be a second door into the author's words with no sign on it."""
        package = brief.build_package(
            manifest([image_item(0)], caption="原文"),
            lane="content", post_dir=tmp_path, files={}, budget=budget(),
            reused=False,
        )
        assert package.untrusted.text_path == str(brief.post_text_path(tmp_path))
        assert not hasattr(package, "text_path")

    def test_it_is_written_on_the_reused_path_too(self, tmp_path) -> None:
        """A post fetched before this file existed backfills the next time it
        is briefed. Without that, every run made before 2026-09-02 keeps the
        words only where nothing marks them."""
        package = brief.build_package(
            manifest([image_item(0)], caption="原文"),
            lane="content", post_dir=tmp_path, files={}, budget=budget(),
            reused=True,
        )
        assert brief.post_text_path(tmp_path).exists()
        assert package.untrusted.text_path is not None

    def test_it_is_lf_on_every_platform(self, tmp_path) -> None:
        """The same rule as `append_entry`. A CRLF copy of this file is what
        an append onto it would produce, and this project has been bitten by
        a mixed-ending file before."""
        brief.write_post_text(tmp_path, manifest([image_item(0)], caption="原文"))
        raw = brief.post_text_path(tmp_path).read_bytes()
        assert b"\r\n" not in raw


def segmented(
    *,
    gaps=(3, 5),
    stated: int | None = 8,
    seen: int | None = 8,
    texts=("part one", "part two", "part three"),
    items=(),
) -> Manifest:
    """A manifest for a three-part Threads post, shaped like the measured one.

    Numbers from `tests/fixtures/threads/DemoShrD6-7cfe5d` (3 parts, +3s,
    +5s, 8 replies of 8 seen). Synthetic, and named so: this fixture encodes
    what the code expects (P-13), and `test_real_fixtures.py` is where the
    same shape is asked of the page itself.
    """
    segments = [
        ThreadSegment(post_id=f"CODE{index}", index=index, text=text,
                      gap_seconds=None if index == 0 else gaps[index - 1])
        for index, text in enumerate(texts)
    ]
    return Manifest(
        source=ManifestSource(
            platform="threads",
            url="https://www.threads.com/@a/post/CODE0",
            id="CODE0",
            author="someone",
            caption=texts[0],
            timestamp="2026-08-20T10:00:00+00:00",
            segments=segments,
            replies_stated=stated,
            replies_seen=seen,
        ),
        items=list(items),
    )


class TestSegmentedPostText:
    """A post whose text continues in the author's own replies.

    Two rulings from `docs/UX_WALKTHROUGH_2026-09-11.md` are what these
    assert, and both are about the same failure: an incomplete answer
    presented as a complete one, which is the shape P-88 was.
    """

    def test_the_continuation_is_in_the_file_at_all(self, tmp_path) -> None:
        brief.write_post_text(tmp_path, segmented())
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        for part in ("part one", "part two", "part three"):
            assert part in text, part
        assert text.index("part one") < text.index("part two") < text.index("part three")

    def test_the_caption_is_named_as_part_one_of_three(self, tmp_path) -> None:
        """Otherwise the reader has three blocks and no statement of how many
        there are -- the count is the only thing that makes a missing part
        noticeable."""
        brief.write_post_text(tmp_path, segmented())
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        assert "part 1 of 3" in text
        assert "[part 2 of 3]" in text
        assert "[part 3 of 3]" in text

    def test_a_gap_is_printed_in_the_readers_own_units(self, tmp_path) -> None:
        """`gap_seconds` stays an int on the wire; this is the one place it is
        spelled out, because the reader's next decision -- continuation or
        afterthought -- is the one `mfp` refuses to make for them."""
        brief.write_post_text(tmp_path, segmented(gaps=(3, 6932)))
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        assert "3 seconds later" in text
        assert "1 hour 55 minutes later" in text
        assert "6932" not in text

    def test_both_reply_counts_are_stated_when_the_page_was_complete(
        self, tmp_path
    ) -> None:
        """Silence is not neutral. A reader who is told nothing assumes the
        chain is whole, and on the measured `DemoShrA03` page that assumption
        is wrong."""
        brief.write_post_text(tmp_path, segmented(stated=8, seen=8))
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        assert "8 stated by the platform, 8 present on the page" in text

    def test_a_short_page_states_the_shortfall_and_draws_no_conclusion(
        self, tmp_path
    ) -> None:
        """The half that is easy to get wrong. `direct_reply_count` counts
        EVERYONE's replies, so 28 of 41 says nothing about whether the
        author's own chain is short -- most of the missing 13 are other
        people's comments. Naming a cause the program did not determine is
        D-155's defect, and it would be a friendlier-sounding one.
        """
        brief.write_post_text(tmp_path, segmented(stated=41, seen=28))
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        assert "41 stated by the platform, 28 present on the page" in text
        assert "Anything in the other 13 is not in this file." in text
        lowered = text.lower()
        for verdict in ("incomplete", "may be missing", "truncated", "probably"):
            assert verdict not in lowered, verdict

    def test_counts_the_page_never_stated_are_not_invented(self, tmp_path) -> None:
        """P-72's rule at string scale: a missing count is an absence, and the
        file says nothing rather than saying zero."""
        brief.write_post_text(tmp_path, segmented(stated=None, seen=None))
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        assert "Replies on this post" not in text
        assert "part 1 of 3" in text

    def test_alt_text_says_which_part_its_picture_came_from(self, tmp_path) -> None:
        """Continuation media joins `manifest.items` in one flat list. Without
        the part number `[1]` reads as the second picture of the post the URL
        names, which is P-88's misattribution one surface over."""
        item = image_item(1, alt="a chart")
        item.segment_index = 2
        brief.write_post_text(tmp_path, segmented(items=(item,)))
        text = brief.post_text_path(tmp_path).read_text(encoding="utf-8")
        assert "[1] (part 3) a chart" in text

    def test_an_ordinary_post_is_untouched(self, tmp_path) -> None:
        """The regression half. Every post that is not segmented must render
        byte-for-byte what it rendered before this section existed."""
        one = brief.render_post_text(manifest([image_item(0, alt="a dog")], caption="原文"))
        assert one is not None
        assert "continuation" not in one
        assert "part 1 of" not in one
        assert "[0] a dog" in one

    def test_the_untrusted_block_carries_the_continuation_too(
        self, tmp_path
    ) -> None:
        """The JSON surface has the same hole as the text one. An agent that
        reads `untrusted.caption` and stops has read a third of the post, and
        INV-B6 promises this block holds what the author wrote."""
        package = brief.build_package(
            segmented(), lane="content", post_dir=tmp_path, files={},
            budget=budget(), reused=False,
        )
        assert package.untrusted.caption == "part one"
        assert package.untrusted.continuation == ["part two", "part three"]


# --- the analysis file --------------------------------------------------------


class TestAnalysisFile:
    def test_a_second_save_appends_and_never_rewrites(self, tmp_path) -> None:
        """INV-B4. The file is a substrate for later work, not a document:
        something already summarised cannot be re-summarised in a new
        direction, so an entry that is on disk stays exactly as written."""
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", body="第一次的解釋", post_id="X", images=3)
        brief.append_entry(path, lane="content", body="第二次的解釋", post_id="X", images=3)

        text = path.read_text(encoding="utf-8")
        assert "第一次的解釋" in text
        assert "第二次的解釋" in text
        assert len(brief.read_entries(path)) == 2

    def test_the_header_is_written_once(self, tmp_path) -> None:
        path = brief.analysis_path(tmp_path, "visual")
        for _ in range(3):
            brief.append_entry(path, lane="visual", body="x", post_id="X", images=1)
        assert path.read_text(encoding="utf-8").count("<!-- mfp-brief") == 1

    def test_the_file_is_lf_and_utf8_whatever_the_platform(self, tmp_path) -> None:
        """A mixed-ending file is what an append onto a CRLF file produces,
        and this one is appended to by definition."""
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", body="中文內容", post_id="X", images=1)
        assert b"\r\n" not in path.read_bytes()
        assert "中文內容" in path.read_text(encoding="utf-8")

    def test_the_body_is_stored_verbatim(self, tmp_path) -> None:
        """It is the agent's prose. Nothing here interprets it -- including
        markdown headings of its own, which must not be read as entries."""
        body = "## 這是解釋裡的小標\n\n- 一個項目\n- 另一個"
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", body=body, post_id="X", images=1)
        entries = brief.read_entries(path)
        assert len(entries) == 1
        assert entries[0].body.strip() == body

    def test_a_body_cannot_forge_an_entry_heading(self, tmp_path) -> None:
        """UAT item 11, and it is a pass/fail gate.

        The body is verbatim prose, so it can contain anything -- including a
        line that looks exactly like an entry heading. Requiring the
        timestamp SHAPE handles `## 2020-01-01`; it does NOT handle a full
        ISO timestamp, which an explanation about a changelog could carry
        honestly. The invisible marker is what closes that, and the failure
        it prevents is silent: one explanation counted as two, each truncated
        at the forged line.
        """
        hostile = (
            "說明開始\n\n"
            "## 2026-01-01T00:00:00+08:00\n\n"
            "<!-- mfp-brief lane=content schemaVersion=1 -->\n\n"
            "說明結束"
        )
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", body=hostile, post_id="X", images=1)

        entries = brief.read_entries(path)
        assert len(entries) == 1, "a line in the body was read as an entry heading"
        assert entries[0].body == hostile, "the body was truncated at the forged line"

    def test_a_body_carrying_the_real_marker_is_defused(self, tmp_path) -> None:
        """Security review, 2026-08-25 -- the shape the earlier test missed.

        `_ENTRY_RE` needs a timestamp AND the marker; the previous adversarial
        case had one or the other. And this is not a far-fetched input:
        SKILL.md tells the agent to QUOTE a suspicious caption, and the saved
        body is the detailed version of that same explanation, so a caption
        carrying a full entry heading has a designed route into this file.
        """
        forged = f"## 2026-01-01T00:00:00+08:00 {brief.ENTRY_MARKER}"
        body = f"使用者要注意，這則貼文的內文裡有這一行：\n\n{forged}\n\n以上是引述。"
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", body=body, post_id="X", images=1)

        entries = brief.read_entries(path)
        assert len(entries) == 1, "a quoted caption forged an entry heading"
        # The human-visible text is unchanged; only an invisible character moved.
        assert "2026-01-01T00:00:00+08:00" in entries[0].body
        assert "以上是引述。" in entries[0].body

    @pytest.mark.parametrize("field", ["question", "post_id"])
    def test_the_other_metadata_fields_cannot_forge_a_heading_either(
        self, tmp_path, field
    ) -> None:
        """Health check 2026-08-27 (`crd_2f8c55`): the defusing guarded `body`
        and nothing else.

        Three caller-supplied strings reach one entry at the same parse level.
        Only `body` had a test, so only `body` was defended -- and the two
        tests above pass either way, which is why nobody noticed. `question`
        comes from an agent that has just read an untrusted caption; `post_id`
        is `manifest.source.id`, and `ManifestSource.id` is a bare `str`.

        The leading newline is the whole attack, and it is also what a first
        probe of this got wrong: without it the injected `## ` lands after
        `- postId: ` on the same line, `^## ` cannot match, and the run reports
        a defence that is not there.
        """
        forged = f"\n## 2099-01-01T00:00:00+08:00 {brief.ENTRY_MARKER}\nFORGED"
        kwargs = {"post_id": "X", "images": 1, "body": "the real explanation"}
        kwargs[field] = forged
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", **kwargs)

        entries = brief.read_entries(path)
        assert len(entries) == 1, f"`{field}` forged a second entry heading"
        assert not any(e.written_at.startswith("2099") for e in entries)
        assert entries[0].body == "the real explanation", (
            "the real explanation was truncated at the forged line"
        )

    def test_an_ordinary_body_is_left_exactly_alone(self, tmp_path) -> None:
        """The defusing is narrow by design: a body that cannot forge a
        heading must come back byte-for-byte."""
        body = "一段普通的解說。\n\n## 小標\n\n- 項目\n- 另一項"
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", body=body, post_id="X", images=1)
        assert brief.read_entries(path)[0].body == body

    def test_the_question_is_recorded_when_given(self, tmp_path) -> None:
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(
            path, lane="content", body="answer", post_id="X", images=1,
            question="這篇在講什麼？",
        )
        assert "- question: 這篇在講什麼？" in path.read_text(encoding="utf-8")

    def test_the_newest_entry_is_the_one_reported(self, tmp_path) -> None:
        path = brief.analysis_path(tmp_path, "content")
        early = datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc)
        late = datetime(2026, 8, 20, 9, 0, tzinfo=timezone.utc)
        brief.append_entry(path, lane="content", body="a", post_id="X", images=1, now=early)
        brief.append_entry(path, lane="content", body="b", post_id="X", images=1, now=late)

        existing = brief.describe_existing(path)
        assert existing is not None
        assert existing.entries == 2
        assert existing.written_at.startswith("2026-08-20")

    def test_nothing_written_yet_is_reported_as_nothing(self, tmp_path) -> None:
        assert brief.describe_existing(brief.analysis_path(tmp_path, "content")) is None

    def test_the_two_lanes_are_separate_files(self, tmp_path) -> None:
        content = brief.analysis_path(tmp_path, "content")
        visual = brief.analysis_path(tmp_path, "visual")
        brief.append_entry(content, lane="content", body="what it says", post_id="X", images=1)
        assert content != visual
        assert not visual.exists()

    def test_an_unwritable_path_is_its_own_error(self, tmp_path) -> None:
        """Not a fetch failure. The pictures are already on disk and fine;
        reporting this as a fetch failure would send the user to re-download
        files they already have."""
        blocked = tmp_path / "a-file"
        blocked.write_text("not a directory", encoding="utf-8")
        with pytest.raises(brief.AnalysisWriteFailed) as caught:
            brief.append_entry(
                blocked / "sub" / "_analysis.content.md",
                lane="content", body="x", post_id="X", images=1,
            )
        # `error_code`, and reading it off `to_dict()` rather than off the
        # attribute is the point: this assertion used to read `.code`, which
        # is the name the class carried and NOT the name anything downstream
        # looks up, so it passed while `cli.py`, the error bundle and the
        # wire payload all said `unknown_error`. A test that reads the same
        # wrong attribute as the code cannot disagree with it.
        assert caught.value.error_code == "analysis_write_failed"
        assert caught.value.to_dict()["errorCode"] == "analysis_write_failed"

    def test_a_failed_append_hands_the_body_to_the_error_bundle(self, tmp_path) -> None:
        """PSM §7: "an error bundle holding the body so the agent's work is
        not lost". It did not, until 2026-08-27 (`crd_7a3d92`).

        The body arrives on stdin ONLY -- there is no `--body` flag, because
        PowerShell 5.1 truncates an argument containing `"` or `[` silently --
        so once the append fails it exists nowhere else in the world. And it
        fails on a full disk or a bad directory, which is exactly when
        retrying reproduces the failure rather than escaping it.
        """
        from mfp import logs

        precious = "一段很貴的解說。\n\n包含 \" 與 [ 這兩個字元。"
        blocked = tmp_path / "a-file"
        blocked.write_text("not a directory", encoding="utf-8")
        with pytest.raises(brief.AnalysisWriteFailed) as caught:
            brief.append_entry(
                blocked / "sub" / "_analysis.content.md",
                lane="content", body=precious, post_id="X", images=1,
            )

        # Written the way cli.py writes it, so this covers the wiring and not
        # just the attribute.
        bundle = logs.write_error_bundle(
            "brief-save",
            code=caught.value.error_code,
            detail=str(caught.value),
            extra_files=getattr(caught.value, "log_files", None),
            root=tmp_path / "logs",
        )
        assert bundle is not None
        rescued = bundle.path / "body.md"
        assert rescued.is_file(), "the body is not in the bundle"
        assert rescued.read_text(encoding="utf-8") == precious
        # And the bundle is findable by the name the code actually carries.
        assert bundle.path.name.endswith("analysis_write_failed")

    def test_an_unknown_lane_is_refused(self, tmp_path) -> None:
        with pytest.raises(ValueError):
            brief.analysis_path(tmp_path, "sideways")


# --- the package --------------------------------------------------------------


class TestPackage:
    def test_every_item_lands_in_images_or_skipped(self, tmp_path) -> None:
        """INV-B3. A post whose video half vanished silently reads as a post
        that never had one."""
        source = manifest([image_item(0), video_item(1), image_item(2)])
        files = {
            0: jpeg_at(tmp_path / "a_00.jpg", 720, 900),
            2: jpeg_at(tmp_path / "a_02.jpg", 720, 900),
        }
        package = brief.build_package(
            source, lane="content", post_dir=tmp_path, files=files,
            budget=budget(), reused=False,
        )
        assert len(package.images) + len(package.skipped) == len(source.items)
        assert [row.index for row in package.skipped] == [1]

    def test_a_video_is_reported_not_dropped(self, tmp_path) -> None:
        package = brief.build_package(
            manifest([video_item(0)]), lane="content", post_dir=tmp_path,
            files={}, budget=budget(), reused=False,
        )
        assert package.skipped[0].reason == "video_not_fetched"
        assert package.skipped[0].kind == "video"
        assert package.videos == []

    def test_a_video_asked_for_lands_in_videos_and_not_in_images(
        self, tmp_path
    ) -> None:
        """The list it lands in is the contract, not a detail.

        An agent iterating `images` READS them. A video row there would be
        handed to whatever does the looking, which for a 30-second clip is
        either a failure or a very expensive mistake -- and D-88 puts the
        looking outside this program, so nothing here could even catch it.
        """
        landed = tmp_path / "a_00.mp4"
        landed.write_bytes(b"not really an mp4")
        package = brief.build_package(
            manifest([video_item(0)]), lane="content", post_dir=tmp_path,
            files={0: landed}, budget=budget(), reused=False, with_video=True,
        )
        assert package.images == []
        assert [row.index for row in package.videos] == [0]
        assert package.videos[0].path == str(landed.resolve())
        assert package.videos[0].bytes == len(b"not really an mp4")
        assert package.skipped == []

    def test_a_video_asked_for_that_never_landed_says_so(self, tmp_path) -> None:
        """`video_not_fetched` would be a lie once it WAS asked for."""
        package = brief.build_package(
            manifest([video_item(0)]), lane="content", post_dir=tmp_path,
            files={}, budget=budget(), reused=False, with_video=True,
        )
        assert package.videos == []
        assert package.skipped[0].reason == "transfer_failed"
        assert package.skipped[0].kind == "video"

    def test_an_image_that_failed_to_transfer_is_skipped_not_pointed_at(
        self, tmp_path
    ) -> None:
        """A path with nothing behind it is worse than an honest absence."""
        package = brief.build_package(
            manifest([image_item(0)]), lane="content", post_dir=tmp_path,
            files={0: tmp_path / "never-landed.jpg"}, budget=budget(), reused=False,
        )
        assert package.images == []
        assert package.skipped[0].reason == "transfer_failed"

    def test_the_size_describes_the_file_not_the_platforms_claim(self, tmp_path) -> None:
        """The manifest says 720x900; the file on disk is what it is."""
        files = {0: jpeg_at(tmp_path / "a_00.jpg", 640, 800)}
        package = brief.build_package(
            manifest([image_item(0)]), lane="content", post_dir=tmp_path,
            files=files, budget=budget(), reused=False,
        )
        assert (package.images[0].width, package.images[0].height) == (640, 800)
        assert package.images[0].bytes == files[0].stat().st_size

    def test_the_path_is_absolute(self, tmp_path) -> None:
        """The agent reading this may not share our working directory."""
        files = {0: jpeg_at(tmp_path / "a_00.jpg", 720, 900)}
        package = brief.build_package(
            manifest([image_item(0)]), lane="content", post_dir=tmp_path,
            files=files, budget=budget(), reused=False,
        )
        assert Path(package.images[0].path).is_absolute()

    def test_caption_and_alt_text_only_appear_under_untrusted(self, tmp_path) -> None:
        """INV-B6, asserted over the SERIALIZED package rather than the
        object: what matters is what an agent reads off the wire."""
        caption = "MARKER_CAPTION_TEXT"
        alt = "MARKER_ALT_TEXT"
        source = manifest([image_item(0, alt=alt)], caption=caption)
        files = {0: jpeg_at(tmp_path / "a_00.jpg", 720, 900)}
        package = brief.build_package(
            source, lane="content", post_dir=tmp_path, files=files,
            budget=budget(), reused=False,
        )
        payload = package.model_dump(by_alias=True, mode="json")

        assert payload["untrusted"]["caption"] == caption
        assert payload["untrusted"]["altText"]["0"] == alt
        # The caption must not have been copied anywhere else on the way out.
        serialized = package.model_dump_json(by_alias=True)
        assert serialized.count(caption) == 1
        del payload["untrusted"]
        assert alt not in str(payload), "alt text leaked outside `untrusted`"

    def test_an_unresolved_size_is_declared_rather_than_hidden(self, tmp_path) -> None:
        broken = tmp_path / "a_00.jpg"
        broken.write_bytes(b"not an image")
        package = brief.build_package(
            manifest([image_item(0)]), lane="content", post_dir=tmp_path,
            files={0: broken}, budget=budget(), reused=False,
        )
        assert package.images[0].width is None
        assert package.degraded is True
        assert package.degraded_reason == "image_size_unresolved"

    def test_a_healthy_package_is_not_degraded(self, tmp_path) -> None:
        files = {0: jpeg_at(tmp_path / "a_00.jpg", 720, 900)}
        package = brief.build_package(
            manifest([image_item(0)]), lane="content", post_dir=tmp_path,
            files=files, budget=budget(), reused=False,
        )
        assert package.degraded is False

    def test_the_analysis_path_matches_the_lane(self, tmp_path) -> None:
        package = brief.build_package(
            manifest([image_item(0)]), lane="visual", post_dir=tmp_path,
            files={}, budget=budget(), reused=False,
        )
        assert package.analysis_path.endswith("_analysis.visual.md")
        assert package.lane == "visual"

    def test_existing_entries_are_reported_in_the_package(self, tmp_path) -> None:
        path = brief.analysis_path(tmp_path, "content")
        brief.append_entry(path, lane="content", body="a", post_id="X", images=1)
        brief.append_entry(path, lane="content", body="b", post_id="X", images=1)
        package = brief.build_package(
            manifest([image_item(0)]), lane="content", post_dir=tmp_path,
            files={}, budget=budget(), reused=False,
        )
        assert package.existing is not None
        assert package.existing.entries == 2
