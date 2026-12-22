"""Tests for `mfp.adapters.x_extract` -- reading an X post out of its page.

The pages here are BUILT, not captured: a real X page names a third party and
must not enter git (the proposal's fixture section; P-88 and P-89 are why the
shape matters). `article` reproduces the structure measured on 2026-12-22 --
the display name in a `<div dir="auto">` inside the profile link, the words in
the next one outside any link, pictures as an `<img>` followed by its
`/photo/<n>` link, `data-engagement-action="reply"` -- and nothing else, so a
test can only pass by reading those. `article_2026_10` is the shape measured on
2026-10-02, kept because a page may still be served it. The tests at the end
run the extractor against real uncommitted captures when they exist, which is
the only place the builder's claim to resemble X is ever checked.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from mfp.adapters.x_extract import (
    author_chain,
    XPicture,
    locate_focal,
    picture_variants,
    read_articles,
    reply_counts,
    status_time,
)

#: Real shape: ids a few ms apart, 2026-09-30 09:55 UTC.
A = "2105234950559500000"
B = "2105234950911800000"
C = "2105234951343900000"
D = "2105234951780000000"
STRANGER = "2105365704933600000"

RAW_X = Path(__file__).resolve().parents[1] / "fixtures" / "_raw" / "x"
RAW = RAW_X / "s1" / "page_expanded.html"
RAW_PICTURES = RAW_X / "p0" / "page.html"


def photo(
    media_id: str,
    owner: str,
    number: int | None,
    *,
    size: tuple[int, int] | None = (1336, 3840),
    alt: str = "圖片",
    fmt: str = "jpg",
) -> str:
    """One picture as the page draws it: the image, then the link naming whose
    it is. `number=None` leaves the link out."""
    dimensions = f'width="{size[0]}" height="{size[1]}" ' if size else ""
    link = (
        f'<a href="/author/status/{owner}/photo/{number}"><span>VIEW</span></a>'
        if number is not None
        else ""
    )
    return (
        f'<div inert=""><div><img {dimensions}alt="{alt}" '
        f'src="https://pbs.twimg.com/media/{media_id}?format={fmt}&amp;name=large">'
        f"</div></div>{link}"
    )


def article(
    status_id: str,
    handle: str,
    text: str | None,
    *,
    replies: str | None = None,
    clipped: bool = False,
    pictures: str = "",
    quote: str = "",
    name: str = "DISPLAY NAME",
) -> str:
    href = f"/{handle}/status/{status_id}"
    body = ""
    if text is not None:
        button = '<button type="button">SHOW MORE</button>' if clipped else ""
        body = f'<div dir="auto" lang="zh" class="x">{text}{button}</div>'
    count = (
        '<div data-engagement-action="reply"><button type="button"><span>'
        f'<span dir="ltr">{replies}</span></span></button></div>'
        if replies is not None
        else ""
    )
    return (
        f'<article><a href="/{handle}"><img src="https://pbs.twimg.com/profile_images/1/a.png"></a>'
        f'<a href="/{handle}"><div dir="auto">{name}</div></a>'
        f'<a href="{href}">time</a>{body}{pictures}{quote}{count}'
        f'<a href="{href}">views</a></article>'
    )


def article_2026_10(
    status_id: str,
    handle: str,
    text: str | None,
    *,
    replies: str | None = None,
    clipped: bool = False,
    images: tuple[str, ...] = (),
    quote_of: str | None = None,
) -> str:
    href = f"/{handle}/status/{status_id}"
    body = ""
    if text is not None:
        button = '<button type="button">SHOW MORE</button>' if clipped else ""
        body = f'<div dir="auto" class="x">{text}{button}</div>'
    count = (
        f'<div data-engagement-action="reply"><a href="{href}">'
        f'<span data-animated-count-visual="true">{replies}</span></a></div>'
        if replies is not None
        else ""
    )
    pictures = "".join(f'<img src="{src}">' for src in images)
    quote = (
        f'<div><a href="/someone/status/{quote_of}">quoted</a></div>' if quote_of else ""
    )
    return (
        f'<article><a href="/{handle}"><img src="https://pbs.twimg.com/profile_images/1/a.png"></a>'
        f'<a href="{href}">time</a>{body}{pictures}{quote}{count}'
        f'<a href="{href}">views</a></article>'
    )


def page(*articles: str) -> str:
    return "<html><body>" + "".join(articles) + "</body></html>"


class TestFocalIsFoundById:
    def test_a_stranger_rendered_first_is_not_the_post(self) -> None:
        html = page(
            article(STRANGER, "stranger", "someone else"),
            article(A, "author", "the post"),
        )
        found = locate_focal(read_articles(html), A)
        assert found is not None and found.handle == "author" and found.text == "the post"

    def test_the_id_in_the_url_decides_not_the_first_article(self) -> None:
        html = page(article(B, "author", "second"), article(A, "author", "first"))
        assert locate_focal(read_articles(html), A).text == "first"  # type: ignore[union-attr]

    def test_a_page_without_the_post_has_no_focal(self) -> None:
        assert locate_focal(read_articles(page(article(B, "author", "x"))), A) is None

    def test_a_post_rendered_twice_is_one_post_and_keeps_the_copy_with_words(self) -> None:
        html = page(
            article(A, "author", None),  # the sticky-header copy has no body
            article(A, "author", "the words"),
        )
        articles = read_articles(html)
        assert [a.status_id for a in articles] == [A]
        assert articles[0].text == "the words"

    def test_an_article_naming_no_status_is_not_a_post(self) -> None:
        html = page("<article><a href='/promo'>an ad</a></article>", article(A, "author", "x"))
        assert [a.status_id for a in read_articles(html)] == [A]


class TestChain:
    def test_the_authors_run_is_the_chain_in_order(self) -> None:
        html = page(
            article(A, "author", "1"),
            article(B, "author", "2"),
            article(C, "Author", "3"),  # handle case differs; same account
            article(STRANGER, "stranger", "reply"),
        )
        articles = read_articles(html)
        chain = author_chain(articles, locate_focal(articles, A))  # type: ignore[arg-type]
        assert [a.status_id for a in chain] == [A, B, C]

    def test_another_accounts_post_ends_the_chain(self) -> None:
        html = page(
            article(A, "author", "1"),
            article(STRANGER, "stranger", "reply"),
            article(D, "author", "an answer to the stranger"),
        )
        articles = read_articles(html)
        chain = author_chain(articles, locate_focal(articles, A))  # type: ignore[arg-type]
        assert [a.status_id for a in chain] == [A]

    def test_posts_above_a_focal_reply_are_not_collected(self) -> None:
        html = page(article(A, "author", "root"), article(B, "author", "the asked-for reply"),
                    article(C, "author", "next"))
        articles = read_articles(html)
        chain = author_chain(articles, locate_focal(articles, B))  # type: ignore[arg-type]
        assert [a.status_id for a in chain] == [B, C]

    def test_a_post_with_no_continuation_is_a_chain_of_one(self) -> None:
        html = page(article(A, "author", "alone"), article(STRANGER, "stranger", "reply"))
        articles = read_articles(html)
        assert len(author_chain(articles, locate_focal(articles, A))) == 1  # type: ignore[arg-type]

    def test_negative_control_collapsed_handles_over_collect(self) -> None:
        """If this passes, handles stopped being a relation (P-89).

        The page below is the SAME page as the stranger test with every handle
        collapsed to one literal -- what the redactor did before P-89. The
        chain builder then cannot tell the author from a stranger and takes
        both. A fixture redacted that way would report a false chain.
        """
        html = page(
            article(A, "user", "1"),
            article(B, "user", "2"),
            article(STRANGER, "user", "a stranger's reply"),
        )
        articles = read_articles(html)
        chain = author_chain(articles, locate_focal(articles, A))  # type: ignore[arg-type]
        assert [a.status_id for a in chain] == [A, B, STRANGER]


class TestTheWords:
    """P-101: the author's display name was returned as the post's text."""

    def test_the_display_name_is_not_the_post(self) -> None:
        only = read_articles(page(article(A, "author", "the words", name="A Name")))[0]
        assert only.text == "the words"

    def test_a_post_without_words_has_none_rather_than_the_name(self) -> None:
        html = page(article(A, "author", None, pictures=photo("m1", A, 1)))
        only = read_articles(html)[0]
        assert only.text is None and len(only.pictures) == 1

    def test_a_link_inside_the_words_is_still_words(self) -> None:
        html = page(article(A, "author", 'see <a href="/hashtag/x">#x</a> now'))
        assert read_articles(html)[0].text == "see #x now"

    def test_the_october_markup_still_reads_the_same(self) -> None:
        html = page(article_2026_10(A, "author", "the words", replies="11"))
        only = read_articles(html)[0]
        assert (only.text, only.replies) == ("the words", 11)


class TestPictures:
    def test_every_linked_picture_is_read_in_xs_order(self) -> None:
        drawn = photo("m2", A, 2, size=(2251, 1634)) + photo("m1", A, 1, alt="a chart")
        only = read_articles(page(article(A, "author", "look", pictures=drawn)))[0]
        assert [(p.number, p.width, p.height, p.alt) for p in only.pictures] == [
            (1, 1336, 3840, "a chart"),
            (2, 2251, 1634, None),  # X's own placeholder is not the author's
        ]
        assert (only.unowned, only.foreign, only.videos) == (0, 0, 0)

    def test_a_quoted_posts_picture_is_never_this_posts(self) -> None:
        quoted = photo("q1", STRANGER, 1) + photo("q2", STRANGER, 2) + photo("q3", STRANGER, 3)
        html = page(article(A, "author", "quoting", pictures=photo("m1", A, 1), quote=quoted))
        only = read_articles(html)[0]
        # Three links to the quoted post against two to its own: identity must
        # not be put to that vote.
        assert only.status_id == A
        assert [p.src.split("/media/")[1].split("?")[0] for p in only.pictures] == ["m1"]
        assert only.foreign == 3

    def test_a_picture_without_a_link_is_counted_and_not_taken(self) -> None:
        drawn = photo("m0", A, None) + photo("m1", A, 1) + photo("m2", A, None)
        only = read_articles(page(article(A, "author", "look", pictures=drawn)))[0]
        assert [p.number for p in only.pictures] == [1]
        assert "/media/m1?" in only.pictures[0].src
        assert only.unowned == 2

    def test_a_picture_inside_its_link_is_read_too(self) -> None:
        inside = (
            f'<a href="/author/status/{A}/photo/1">'
            '<img width="10" height="20" src="https://pbs.twimg.com/media/in?format=png&amp;name=small"></a>'
        )
        only = read_articles(page(article(A, "author", "x", pictures=inside)))[0]
        assert [(p.number, p.width) for p in only.pictures] == [(1, 10)]
        assert only.unowned == 0

    def test_only_xs_own_media_host_counts(self) -> None:
        elsewhere = (
            '<img src="https://evil.test/pbs.twimg.com/media/x?format=jpg">'
            '<img src="https://pbs.twimg.com/card_img/1/x?format=jpg">'
            '<img src="http://pbs.twimg.com/media/x?format=jpg">'
            f'<a href="/author/status/{A}/photo/1">v</a>'
        )
        only = read_articles(page(article(A, "author", "x", pictures=elsewhere)))[0]
        assert (only.pictures, only.unowned) == ((), 0)

    def test_two_copies_of_one_post_keep_the_words_and_the_pictures(self) -> None:
        html = page(
            article(A, "author", None, pictures=photo("m1", A, 1)),
            article(A, "author", "the words"),
        )
        articles = read_articles(html)
        assert len(articles) == 1
        assert articles[0].text == "the words" and len(articles[0].pictures) == 1


class TestPicturesThatAreMissing:
    def only(self, pictures: str, **more):
        return read_articles(page(article(A, "author", "x", pictures=pictures, **more)))[0]

    def test_a_link_without_its_picture_is_counted(self) -> None:
        found = self.only(
            photo("m1", A, 1) + f'<a href="/author/status/{A}/photo/2"></a>'
        )
        assert [p.number for p in found.pictures] == [1] and found.unloaded == 1

    def test_a_picture_does_not_wait_past_another_link(self) -> None:
        """An unlinked picture must not be claimed by the photo link of a
        later one that did not load."""
        found = self.only(
            photo("other", A, None)
            + '<a href="/somebody">NAME</a>'
            + f'<a href="/author/status/{A}/photo/1"></a>'
        )
        assert found.pictures == ()
        assert (found.unowned, found.unloaded) == (1, 1)

    def test_two_copies_of_a_post_are_put_together(self) -> None:
        html = page(
            article(A, "author", "x", pictures=photo("m1", A, 1)),
            article(A, "author", "x", pictures=photo("m1", A, 1) + photo("m2", A, 2)),
        )
        (found,) = read_articles(html)
        assert [p.number for p in found.pictures] == [1, 2] and found.unloaded == 0


class TestPictureVariants:
    #: The first two rows are what X answered with on 2026-12-22, each size
    #: downloaded and measured, except 680x494, which follows the same rule and
    #: was not downloaded. The last two are the rule at its edge.
    @pytest.mark.parametrize(
        ("size", "expected"),
        [
            ((1336, 3840), [(1336, 3840), (713, 2048), (418, 1200), (313, 900), (237, 680)]),
            ((2251, 1634), [(2251, 1634), (2048, 1487), (1200, 871), (900, 653), (680, 494)]),
            # Nothing is scaled up, so a rung the original fits in is left out.
            ((1000, 500), [(1000, 500), (900, 450), (680, 340)]),
            ((680, 400), [(680, 400)]),
        ],
    )
    def test_the_sizes_are_the_ones_x_serves(self, size, expected) -> None:
        picture = XPicture("https://pbs.twimg.com/media/m1?format=jpg&name=large", *size, None)
        variants = picture_variants(picture)
        assert [(v.width, v.height) for v in variants] == expected
        assert variants[0].url == "https://pbs.twimg.com/media/m1?format=jpg&name=orig"
        assert {v.ext for v in variants} == {"jpg"}

    def test_a_page_that_states_no_size_gets_the_original_and_no_invented_number(self) -> None:
        picture = XPicture("https://pbs.twimg.com/media/m1?format=png&name=small", None, None, None)
        only, = picture_variants(picture)
        assert only.url.endswith("name=orig") and only.width is None and only.ext == "png"

    def test_a_suffix_states_the_format_when_the_query_does_not(self) -> None:
        picture = XPicture("https://pbs.twimg.com/media/m1.jpg", None, None, None)
        assert picture_variants(picture)[0].url == (
            "https://pbs.twimg.com/media/m1?format=jpg&name=orig"
        )

    def test_an_unknown_format_is_not_guessed(self) -> None:
        picture = XPicture("https://pbs.twimg.com/media/m1?format=heif", 10, 10, None)
        assert picture_variants(picture) == []


class TestFields:
    def test_a_quoted_post_does_not_become_the_articles_identity(self) -> None:
        quote = f'<div><a href="/someone/status/{STRANGER}">quoted</a></div>'
        html = page(article(A, "author", "quoting", quote=quote))
        assert [a.status_id for a in read_articles(html)] == [A]

    def test_a_clipped_post_says_so_and_does_not_read_the_buttons_label(self) -> None:
        html = page(article(A, "author", "start of a long post", clipped=True))
        only = read_articles(html)[0]
        assert only.clipped is True
        assert only.text == "start of a long post"

    def test_a_video_is_counted_and_a_profile_photo_is_not(self) -> None:
        poster = '<img src="https://pbs.twimg.com/ext_tw_video_thumb/1/img/a.jpg"><video></video>'
        html = page(
            article(A, "author", "with a video", pictures=poster),
            article(B, "author", "without"),
        )
        a, b = read_articles(html)
        assert (a.videos, b.videos) == (2, 0)
        assert (b.pictures, b.unowned) == ((), 0)

    def test_a_plain_reply_count_is_read_and_an_abbreviation_is_not_guessed(self) -> None:
        html = page(
            article(A, "author", "x", replies="1,204"),
            article(B, "author", "y", replies="1.2萬"),
            article(C, "author", "z"),
        )
        assert [a.replies for a in read_articles(html)] == [1204, None, None]

    def test_br_and_emoji_alt_text_are_part_of_the_words(self) -> None:
        html = page(
            '<article><a href="/au/status/' + A + '">t</a>'
            '<div dir="auto">line one<br>line two <img alt="🕊️" src="e.svg"></div></article>'
        )
        assert read_articles(html)[0].text == "line one\nline two 🕊️"


class TestReplyCounts:
    def test_stated_is_the_focal_count_and_seen_is_everything_off_the_chain(self) -> None:
        html = page(
            article(A, "author", "1", replies="11"),
            article(B, "author", "2"),
            article(STRANGER, "stranger", "r"),
        )
        articles = read_articles(html)
        chain = author_chain(articles, locate_focal(articles, A))  # type: ignore[arg-type]
        assert reply_counts(articles, chain) == (11, 1)

    def test_a_page_that_states_nothing_and_shows_nothing_says_nothing(self) -> None:
        articles = read_articles(page(article(A, "author", "x")))
        assert reply_counts(articles, articles) == (None, None)


class TestStatusTime:
    def test_the_id_carries_the_time(self) -> None:
        # The page printed 「下午5:55 · 2026年9月30日」 in UTC+8 for this id.
        when = status_time(A)
        assert (when.year, when.month, when.day, when.hour, when.minute) == (2026, 9, 30, 9, 55)

    def test_ids_in_a_thread_order_by_time(self) -> None:
        assert status_time(A) < status_time(B) < status_time(C)


@pytest.mark.skipif(not RAW.exists(), reason="needs tests/fixtures/_raw/x (uncommitted capture)")
class TestRealCapture:
    """The builder claims to resemble X; this is where that is checked."""

    def test_the_measured_thread_is_read_whole(self) -> None:
        articles = read_articles(RAW.read_text(encoding="utf-8"))
        focal = locate_focal(articles, A)
        assert focal is not None
        chain = author_chain(articles, focal)
        assert len(chain) == 10
        assert not any(a.clipped for a in chain)  # the capture was taken after expanding
        assert reply_counts(articles, chain) == (11, 1)


@pytest.mark.skipif(
    not RAW_PICTURES.exists(), reason="needs tests/fixtures/_raw/x (uncommitted capture)"
)
class TestRealPictureCapture:
    def test_the_measured_picture_post_is_read_whole(self) -> None:
        articles = read_articles(RAW_PICTURES.read_text(encoding="utf-8"))
        focal = articles[0]  # the capture's own post; its id names a person
        assert [p.number for p in focal.pictures] == list(range(1, 21))
        assert (focal.unowned, focal.foreign, focal.videos) == (0, 0, 0)
        assert focal.replies == 62
        assert all(picture_variants(p) and p.width and p.height for p in focal.pictures)

    def test_no_post_on_it_reads_as_its_authors_name(self) -> None:
        """The words were the display name for all four posts (P-101). The name
        is the text of the profile link, so it can be compared, not guessed."""
        html = RAW_PICTURES.read_text(encoding="utf-8")
        for article_ in read_articles(html):
            names = {
                re.sub(r"<[^>]+>", "", inner).strip()
                for inner in re.findall(
                    rf'<a [^>]*href="/{article_.handle}"[^>]*>(.*?)</a>', html, re.DOTALL
                )
            } - {""}
            assert names, "the page names no author: this check would prove nothing"
            assert article_.text and article_.text not in names
