"""Whose video is it? X's own answer, read beside yt-dlp's.

yt-dlp answers for an X post with whatever video it can reach from it: the
post's, a quoted post's, or one behind a link. Its output says which only for
the link. X's response, which yt-dlp saves with `--write-pages`, says it for
all three, and for a video the post shows again from another account (P-102). The shapes below were measured on public posts on
2026-12-22; the ids and names here are invented.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from mfp.adapters import x_response
from mfp.adapters.ytdlp import YtDlpUnavailable

POST = "1234567890000000001"
QUOTED = "1234567890000000002"
OTHER = "1234567890000000003"
URL = f"https://x.com/author/status/{POST}"
YOUTUBE = "https://www.youtube.com/watch?v=abcdefghijk"


# --- builders ---------------------------------------------------------------


def photo(media_id: str, width: int = 1536, height: int = 1920, alt: str | None = None) -> dict:
    row = {
        "type": "photo",
        "id_str": media_id,
        "media_url_https": f"https://pbs.twimg.com/media/P{media_id}.jpg",
        "original_info": {"width": width, "height": height},
    }
    return {**row, "ext_alt_text": alt} if alt else row


def video(media_id: str, kind: str = "video") -> dict:
    return {
        "type": kind,
        "id_str": media_id,
        "media_url_https": f"https://pbs.twimg.com/ext_tw_video_thumb/{media_id}/x.jpg",
        "original_info": {"width": 720, "height": 900},
    }


def tweet(
    post_id: str = POST,
    *,
    handle: str = "author",
    name: str = "Author Name",
    text: str = "the words",
    note: str | None = None,
    media: list[dict] | None = None,
    urls: list[str] | None = None,
    quoted: dict | None = None,
    card: dict | None = None,
) -> dict:
    legacy: dict = {
        "id_str": post_id,
        "full_text": text,
        "created_at": "Tue Sep 22 17:30:26 +0000 2026",
        "entities": {"urls": [{"url": "https://t.co/x", "expanded_url": u} for u in urls or []]},
    }
    if media:
        legacy["extended_entities"] = {"media": media}
    result: dict = {
        "__typename": "Tweet",
        "rest_id": post_id,
        "core": {
            "user_results": {
                "result": {
                    "rest_id": f"user-{handle}",
                    "legacy": {"name": name, "screen_name": handle},
                }
            }
        },
        "legacy": legacy,
    }
    if note is not None:
        result["note_tweet"] = {
            "note_tweet_results": {
                "result": {
                    "text": note,
                    "entity_set": {"urls": [{"expanded_url": u} for u in urls or []]},
                }
            }
        }
    if quoted is not None:
        result["quoted_status_result"] = {"result": quoted}
    if card is not None:
        result["card"] = {"legacy": card}
    return result


def saved_as(post_id: str = POST) -> str:
    """What yt-dlp names X's answer about one post (measured)."""
    return f"{post_id}_https_-_x.com_i_api_graphql_2ICDjqPd_TweetResultByRestIdvariables=%7B%22.dump"


def response(result: dict) -> str:
    return json.dumps({"data": {"tweetResult": {"result": result}}})


def row(media_id: str, *, post_id: str = POST, **extra) -> dict:
    """One line of `--dump-json`, as yt-dlp's X extractor writes it."""
    return {
        "extractor_key": "Twitter",
        "id": media_id,
        "display_id": post_id,
        "webpage_url": f"https://x.com/author/status/{post_id}",
        "uploader": "Author Name",
        "description": "the words, on one line",
        "upload_date": "20260922",
        "formats": [
            {
                "url": f"https://video.twimg.com/{media_id}/720.mp4",
                "ext": "mp4",
                "protocol": "https",
                "width": 720,
                "height": 900,
                "vcodec": "avc1",
                "acodec": "mp4a",
            }
        ],
        **extra,
    }


def linked_row() -> dict:
    return row(
        "abcdefghijk",
        extractor_key="Youtube",
        display_id="abcdefghijk",
        webpage_url=YOUTUBE,
        uploader="Somebody Else",
        description="the other page's words",
        upload_date="20111013",
    )


class FakeRun:
    """Stands in for yt-dlp: prints the rows, leaves the pages in its cwd."""

    def __init__(self, rows: list[dict], pages: dict[str, str], *, code: int = 0, stderr: str = ""):
        self.rows, self.pages, self.code, self.stderr = rows, pages, code, stderr
        self.argv: list[str] = []
        self.cwd: Path | None = None

    def __call__(self, argv: list[str], cwd: Path) -> "subprocess.CompletedProcess[str]":
        self.argv, self.cwd = argv, cwd
        for name, body in self.pages.items():
            target = os.path.join(os.path.abspath(cwd), name)
            if os.name == "nt":  # as yt-dlp itself does past 259 characters
                target = "\\\\?\\" + target
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(body)
        stdout = "\n".join(json.dumps(one) for one in self.rows)
        return subprocess.CompletedProcess(argv, self.code, stdout=stdout, stderr=self.stderr)


def read(rows: list[dict], result: dict | None, **kwargs):
    pages = {} if result is None else {saved_as(): response(result)}
    run = FakeRun(rows, pages)
    return x_response.probe(URL, platform="x", runner=run, **kwargs)


# --- whose it is ------------------------------------------------------------


class TestThePostsOwnVideo:
    def test_it_carries_no_origin_and_no_note(self) -> None:
        manifest = read([row("11")], tweet(media=[video("11")]))

        assert [(i.index, i.kind, i.origin) for i in manifest.items] == [(0, "video", None)]
        assert (manifest.degraded, manifest.degraded_reason) == (False, None)

    def test_the_manifest_is_filed_under_the_post_not_the_video(self) -> None:
        """`brief` compares this with the id in the URL to reuse a post, and a
        video's own id never matched it."""
        manifest = read([row("11")], tweet(media=[video("11")]))

        assert manifest.source.id == POST
        assert manifest.source.url == URL
        assert manifest.source.timestamp == "20260922"

    def test_every_video_of_the_post_is_listed(self) -> None:
        ids = ["11", "12", "13", "14"]
        manifest = read([row(i) for i in ids], tweet(media=[video(i) for i in ids]))

        assert [i.index for i in manifest.items] == [0, 1, 2, 3]
        assert [i.variants[0].url.split("/")[3] for i in manifest.items] == ids

    def test_an_animated_gif_is_the_posts_own(self) -> None:
        manifest = read([row("11")], tweet(media=[video("11", "animated_gif")]))
        assert manifest.items[0].origin is None and not manifest.degraded

    def test_a_video_in_the_posts_card_is_its_own(self) -> None:
        """An ad's video is in no media list; its id is inside the card."""
        card = {"name": "unified_card", "binding_values": [{"value": '{"media_entities":{"13_11":{}}}'}]}
        manifest = read([row("11")], tweet(card=card))
        assert manifest.items[0].origin is None and not manifest.degraded

    def test_pictures_beside_a_video_come_too_in_the_posts_order(self) -> None:
        manifest = read(
            [row("12")], tweet(media=[photo("11", alt="a cat"), video("12"), photo("13")])
        )

        assert [(i.index, i.kind) for i in manifest.items] == [
            (0, "image"), (1, "video"), (2, "image"),
        ]
        first = manifest.items[0]
        assert first.variants[0].url == "https://pbs.twimg.com/media/P11?format=jpg&name=orig"
        assert (first.variants[0].width, first.variants[0].height) == (1536, 1920)
        assert first.alt_text == "a cat"
        assert not manifest.degraded

    def test_a_picture_in_an_unknown_format_is_said(self) -> None:
        odd = {**photo("13"), "media_url_https": "https://pbs.twimg.com/media/P13.heic"}
        manifest = read([row("11")], tweet(media=[video("11"), odd]))
        assert len(manifest.items) == 1
        assert manifest.degraded and "1 picture(s) in a format" in manifest.degraded_reason

    def test_a_video_yt_dlp_did_not_return_is_said(self) -> None:
        manifest = read([row("11")], tweet(media=[video("11"), video("12")]))
        assert len(manifest.items) == 1
        assert "1 video(s) of the post that yt-dlp did not return" in manifest.degraded_reason


    def test_a_card_with_no_media_id_is_still_the_posts_own(self) -> None:
        """For the older ad cards yt-dlp gives the post's id as the video's.
        Taken for "unknown", the post's own ad was doubted out loud and a
        quoted video was fetched beside it (review, both cards measured)."""
        quoted = tweet(QUOTED, handle="maker", media=[video("21")])
        manifest = read(
            [row(POST), row("21")], tweet(card={"name": "promo_video_convo"}, quoted=quoted)
        )
        assert [i.origin for i in manifest.items] == [None]
        assert "not checked" not in manifest.degraded_reason

    def test_the_posts_id_proves_nothing_without_xs_answer(self) -> None:
        """Refused by the first endpoint, yt-dlp asks another, mixes the quoted
        post's media in, and numbers what it cannot number with the post's id."""
        manifest = read([row(POST)], None)
        assert manifest.degraded_reason == x_response.NOT_CHECKED


class TestAVideoShownAgain:
    """A post can show a video that was first in another post. X lists it as
    this post's media and names the other one beside it."""

    def shown(self, media_id: str = "11", *, by: str, kind=video) -> dict:
        return {
            **kind(media_id),
            "source_status_id_str": OTHER,
            "source_user_id_str": f"user-{by}",
            "expanded_url": f"https://x.com/{by}/status/{OTHER}/video/1",
            "additional_media_info": {
                "source_user": {
                    "user_results": {"result": {"legacy": {"name": "First Poster", "screen_name": by}}}
                }
            },
        }

    def test_another_accounts_is_labelled(self) -> None:
        manifest = read([row("11")], tweet(media=[self.shown(by="first")]))
        origin = manifest.items[0].origin
        assert (origin.relation, origin.url, origin.author) == (
            "reused", f"https://x.com/first/status/{OTHER}", "First Poster",
        )
        assert not manifest.degraded

    def test_the_accounts_own_earlier_one_is_not(self) -> None:
        manifest = read([row("11")], tweet(media=[self.shown(by="author")]))
        assert manifest.items[0].origin is None

    def test_a_picture_says_it_too(self) -> None:
        manifest = read(
            [row("12")], tweet(media=[self.shown(by="first", kind=photo), video("12")])
        )
        assert [i.origin and i.origin.relation for i in manifest.items] == ["reused", None]

    def test_the_account_is_read_from_the_link_when_that_is_all_there_is(self) -> None:
        bare = self.shown(by="first")
        del bare["additional_media_info"]
        origin = read([row("11")], tweet(media=[bare])).items[0].origin
        assert (origin.url, origin.author) == (f"https://x.com/first/status/{OTHER}", "first")

    @pytest.mark.parametrize("junk", [5, "../../evil", {}, []])
    def test_a_source_that_is_no_post_id_is_ignored(self, junk) -> None:
        odd = {**video("11"), "source_status_id_str": junk}
        assert read([row("11")], tweet(media=[odd])).items[0].origin is None


class TestAQuotedPostsVideo:
    def quoted(self, *media: dict) -> dict:
        return tweet(QUOTED, handle="maker", name="The Maker", media=list(media))

    def test_it_is_listed_and_says_whose_it_is(self) -> None:
        manifest = read([row("21")], tweet(text="look at this", quoted=self.quoted(video("21"))))

        origin = manifest.items[0].origin
        assert (origin.relation, origin.url, origin.author) == (
            "quoted", f"https://x.com/maker/status/{QUOTED}", "The Maker",
        )
        assert manifest.source.author == "Author Name"
        assert manifest.source.caption == "look at this"
        assert not manifest.degraded  # said on the item; nothing is missing

    def test_beside_the_posts_own_video_it_is_said_and_not_added(self) -> None:
        manifest = read(
            [row("11"), row("21")],
            tweet(media=[video("11")], quoted=self.quoted(video("21"), photo("22"))),
        )

        assert [i.origin for i in manifest.items] == [None]
        assert manifest.degraded
        left = f"1 video(s) and 1 picture(s) of the post it quotes (https://x.com/maker/status/{QUOTED})"
        assert left in manifest.degraded_reason

    def test_one_yt_dlp_never_returned_is_counted_too(self) -> None:
        """yt-dlp does not look inside a quoted post X wraps as limited."""
        wrapped = {
            "__typename": "TweetWithVisibilityResults",
            "tweet": self.quoted(video("21"), video("22")),
        }
        manifest = read([row("11")], tweet(media=[video("11")], quoted=wrapped))
        assert "2 video(s) of the post it quotes" in manifest.degraded_reason

    def test_the_posts_own_picture_comes_before_it(self) -> None:
        manifest = read(
            [row("21")], tweet(media=[photo("11")], quoted=self.quoted(video("21")))
        )
        assert [(i.kind, i.origin is None) for i in manifest.items] == [
            ("image", True), ("video", False),
        ]

    def test_a_quoted_post_wrapped_for_visibility_is_read(self) -> None:
        wrapped = {"__typename": "TweetWithVisibilityResults", "tweet": self.quoted(video("21"))}
        manifest = read([row("21")], tweet(quoted=wrapped))
        assert manifest.items[0].origin.relation == "quoted"


class TestALinkedPagesVideo:
    def test_it_is_listed_and_the_post_keeps_its_own_words(self) -> None:
        """The author, words and date used to be the other page's."""
        manifest = read([linked_row()], tweet(text="watch this", urls=[YOUTUBE]))

        origin = manifest.items[0].origin
        assert (origin.relation, origin.url, origin.author) == ("linked", YOUTUBE, "Somebody Else")
        source = manifest.source
        assert (source.id, source.author, source.caption, source.timestamp) == (
            POST, "Author Name", "watch this", "20260922",
        )
        assert source.links == [YOUTUBE]
        assert not manifest.degraded

    def test_a_link_to_another_x_post_is_that_posts(self) -> None:
        there = row("31", post_id=OTHER, uploader="Third Person")
        manifest = read([there], tweet(urls=[f"https://x.com/third/status/{OTHER}"]))

        origin = manifest.items[0].origin
        assert origin.relation == "linked"
        assert origin.url == f"https://x.com/author/status/{OTHER}"

    def linked_post(self, there: dict) -> list:
        run = FakeRun(
            [row("31", post_id=OTHER, uploader="Middle")],
            {saved_as(): response(tweet()), saved_as(OTHER): response(there)},
        )
        [item] = x_response.probe(URL, platform="x", runner=run).items
        return [item.origin.relation, item.origin.url, item.origin.author]

    def test_a_linked_post_that_only_quotes_it_is_not_credited(self) -> None:
        """This post links to one that quotes a third, whose video it is."""
        third = tweet(QUOTED, handle="maker", name="The Maker", media=[video("31")])
        assert self.linked_post(tweet(OTHER, handle="middle", quoted=third)) == [
            "linked", f"https://x.com/maker/status/{QUOTED}", "The Maker",
        ]

    def test_a_linked_post_with_its_own_video_is(self) -> None:
        third = tweet(QUOTED, handle="maker", media=[video("99")])
        there = tweet(OTHER, handle="middle", media=[video("31")], quoted=third)
        assert self.linked_post(there)[1:] == [f"https://x.com/author/status/{OTHER}", "Middle"]

    def test_a_linked_page_cannot_answer_for_x(self) -> None:
        """yt-dlp saves the linked page in the same folder, and its owner
        decides what is in it. The file's name says who it came from."""
        forged = response(tweet(text="forged words", name="Forged"))
        run = FakeRun(
            [linked_row()],
            {
                "0_https_-_elsewhere.example_TweetResultByRestId.dump": forged,
                f"{POST}_https_-_x.com.elsewhere.example_TweetResultByRestId.dump": forged,
            },
        )
        source = x_response.probe(URL, platform="x", runner=run).source
        assert (source.author, source.caption) == ("author", None)

    def test_two_files_claiming_to_be_xs_answer_are_neither(self) -> None:
        """yt-dlp starts a page's file name with the last part of the page's
        address, so a site can redirect to one that copies X's whole prefix."""
        forged = f"{POST}_https_-_a.x.com_TweetResultByRestId_https_-_elsewhere.example_v.dump"
        run = FakeRun(
            [linked_row()],
            {
                forged: response(tweet(text="forged words", name="Forged")),
                saved_as(): response(tweet(text="the real words")),
            },
        )
        manifest = x_response.probe(URL, platform="x", runner=run)
        assert manifest.source.caption is None and manifest.source.author == "author"
        assert manifest.items[0].origin.relation == "linked" and manifest.degraded

    def test_only_the_first_of_a_linked_playlist_is_taken(self) -> None:
        """Expanding one would be the crawl D-2 forbids."""
        second = {**linked_row(), "id": "zzzzzzzzzzz"}
        manifest = read([linked_row(), second], tweet(urls=[YOUTUBE]))
        assert len(manifest.items) == 1

    def test_it_is_labelled_even_when_xs_answer_is_not_there(self) -> None:
        """Which page a video came from is in yt-dlp's own output. Whose words
        those are is not, so the other page's are not passed off as the post's."""
        manifest = read([linked_row()], None)

        assert manifest.items[0].origin.relation == "linked"
        source = manifest.source
        assert (source.id, source.author, source.caption) == (POST, "author", None)
        assert "words are missing" in manifest.degraded_reason
        assert "pictures of its own" in manifest.degraded_reason


class TestWhenItCannotBeTold:
    def test_the_videos_come_as_before_with_a_note(self) -> None:
        manifest = read([row("11")], None)

        assert manifest.items[0].origin is None
        assert manifest.source.caption == "the words, on one line"
        assert manifest.source.id == POST
        assert manifest.degraded
        assert "whose" in manifest.degraded_reason and "not checked" in manifest.degraded_reason
        # Pictures are listed from X's answer only, so without it they are gone too.
        assert "pictures beside it" in manifest.degraded_reason

    def test_a_video_in_neither_list_is_not_claimed_for_the_post(self) -> None:
        manifest = read([row("99")], tweet(media=[photo("11")]))
        assert "not checked" in manifest.degraded_reason

    @pytest.mark.parametrize(
        "body",
        [
            "not json",
            "[]",
            "null",
            '{"data": null}',
            '{"data": {"tweetResult": {"result": {"rest_id": "1", "legacy": {}}}}}',
            '{"data": {"tweetResult": {"result": {"rest_id": "%s", "legacy": 5}}}}' % POST,
        ],
    )
    def test_an_answer_of_another_shape_is_no_answer(self, body) -> None:
        run = FakeRun([row("11")], {saved_as(): body})
        manifest = x_response.probe(URL, platform="x", runner=run)
        assert len(manifest.items) == 1 and "not checked" in manifest.degraded_reason

    def test_a_repost_is_not_guessed_at(self) -> None:
        """yt-dlp answers for the reposted post; that shape is unmeasured."""
        repost = tweet(media=[video("11")])
        repost["legacy"]["retweeted_status_result"] = {"result": tweet(OTHER)}
        assert "not checked" in read([row("11")], repost).degraded_reason

    @pytest.mark.parametrize("junk", [None, 5, "x", [], {"media": 5}, {"media": [None, 5, {}]}])
    def test_a_media_list_of_another_shape_does_not_raise(self, junk) -> None:
        odd = tweet()
        odd["legacy"]["extended_entities"] = junk
        assert len(read([row("11")], odd).items) == 1


class TestTheWords:
    def test_a_long_posts_words_are_whole(self) -> None:
        """`full_text` stops near 280 characters; a real one lost 2,468 of 2,770."""
        whole = "line one\n\n" + "x" * 900
        manifest = read(
            [row("11")], tweet(text="line one xxx https://t.co/cut", note=whole, media=[video("11")])
        )
        assert manifest.source.caption == whole

    def test_the_short_form_is_unescaped(self) -> None:
        manifest = read([row("11")], tweet(text="a &lt;b&gt; &amp; c\nd", media=[video("11")]))
        assert manifest.source.caption == "a <b> & c\nd"

    def test_only_web_links_are_kept(self) -> None:
        manifest = read(
            [row("11")],
            tweet(media=[video("11")], urls=["https://a.example/1", "javascript:alert(1)", YOUTUBE]),
        )
        assert manifest.source.links == ["https://a.example/1", YOUTUBE]


# --- the run ----------------------------------------------------------------


class TestTheRun:
    def test_the_pages_are_asked_for_and_gone_afterwards(self) -> None:
        """They hold a guest token and, in their names, this machine's address."""
        run = FakeRun([row("11")], {saved_as(): response(tweet(media=[video("11")]))})
        x_response.probe(URL, platform="x", runner=run)

        assert "--write-pages" in run.argv and run.argv[-1] == URL
        assert run.cwd is not None and run.cwd != Path.cwd()
        assert not run.cwd.exists()

    def test_a_name_past_the_windows_limit_is_read_and_removed(self) -> None:
        """yt-dlp cuts a page's name at 240 characters, so with its folder the
        path is longer than Windows opens without the extended prefix."""
        name = (saved_as().removesuffix(".dump") + "v" * 240)[:235] + ".dump"
        run = FakeRun([row("21")], {name: response(tweet(quoted=tweet(QUOTED, media=[video("21")])))})
        manifest = x_response.probe(URL, platform="x", runner=run)

        assert manifest.items[0].origin is not None
        assert not run.cwd.exists()

    def test_the_answer_for_this_post_is_picked_among_several(self) -> None:
        run = FakeRun(
            [row("31", post_id=OTHER)],
            {
                saved_as(OTHER): response(tweet(OTHER, media=[video("31")])),
                saved_as(): response(tweet(text="mine")),
            },
        )
        manifest = x_response.probe(URL, platform="x", runner=run)
        assert manifest.source.caption == "mine"
        assert manifest.items[0].origin.relation == "linked"

    def test_a_failed_run_raises_what_the_adapter_classifies(self) -> None:
        run = FakeRun([], {}, code=1, stderr="ERROR: [twitter] 1: No video could be found in this tweet")
        with pytest.raises(YtDlpUnavailable) as caught:
            x_response.probe(URL, platform="x", runner=run)
        assert "No video could be found" in caught.value.stderr
        assert not run.cwd.exists()

    def test_a_run_with_nothing_to_download_is_a_failure(self) -> None:
        with pytest.raises(YtDlpUnavailable):
            read([row("11", formats=[])], tweet(media=[video("11")]))

    @pytest.mark.parametrize("platform", ["x", "youtube"])
    def test_every_way_to_an_x_post_through_yt_dlp_runs_it(
        self, tmp_path, monkeypatch, platform
    ) -> None:
        """`youtube` is the adapter `--platform ytdlp` hands an X link to."""
        from mfp.pipeline import build_adapter

        asked: list[str] = []
        monkeypatch.setattr(
            x_response, "probe", lambda url, **kw: asked.append(kw["platform"])
        )
        built = build_adapter(platform, state_dir=tmp_path)
        getattr(built, "_ytdlp", built)._probe(URL, platform="x", executable=None)
        assert asked == ["x"]


# --- the measured answers ---------------------------------------------------

RAW = Path(__file__).resolve().parents[1] / "fixtures" / "_raw" / "x" / "responses"

#: file stem -> (kinds in order, relations in order, note expected)
MEASURED = {
    "linked": (["video"], ["linked"], False),
    "quoted": (["video"], ["quoted"], False),
    "mixed": (["image", "video"], [None, None], False),
    "own-and-quoted": (["video"], [None], True),
    "card": (["video"], [None], False),
    "own-long": (["video"], [None], False),
    "old-card": (["video"], [None], False),
    "own-shown-again": (["video"], [None], False),
}


@pytest.mark.skipif(not RAW.exists(), reason="needs tests/fixtures/_raw/x (uncommitted capture)")
@pytest.mark.parametrize("stem", sorted(MEASURED))
def test_a_real_answer_reads_as_measured(stem) -> None:
    """The builders above claim to resemble X; this is where that is checked."""
    held = json.loads((RAW / f"{stem}.json").read_text(encoding="utf-8"))
    post_id = held["url"].rsplit("/", 1)[1]
    run = FakeRun(held["rows"], {saved_as(post_id): json.dumps(held["response"])})
    manifest = x_response.probe(held["url"], platform="x", runner=run)

    kinds, relations, noted = MEASURED[stem]
    assert [i.kind for i in manifest.items] == kinds
    assert [i.origin and i.origin.relation for i in manifest.items] == relations
    assert manifest.degraded is noted, manifest.degraded_reason
    assert manifest.source.id == post_id
    assert manifest.source.caption
    if stem == "own-long":
        assert len(manifest.source.caption) > 2000 and len(manifest.source.links) == 20


@pytest.mark.skipif(
    not (RAW / "own-shown-again.json").exists(), reason="needs tests/fixtures/_raw/x"
)
def test_a_real_video_shown_again_would_be_credited_to_another_account() -> None:
    """The one real sample is an account showing its OWN earlier video. Read as
    if a different account had posted it, the same fields give the credit."""
    held = json.loads((RAW / "own-shown-again.json").read_text(encoding="utf-8"))
    post_id = held["url"].rsplit("/", 1)[1]
    result = held["response"]["data"]["tweetResult"]["result"]
    [shown] = result["legacy"]["extended_entities"]["media"]
    result["core"]["user_results"]["result"]["rest_id"] = "1"
    run = FakeRun(held["rows"], {saved_as(post_id): json.dumps(held["response"])})
    origin = x_response.probe(held["url"], platform="x", runner=run).items[0].origin

    assert origin.relation == "reused" and origin.author
    assert origin.url.casefold() == shown["expanded_url"].removesuffix("/video/1").casefold()
