"""Tests for `mfp.adapters.x_extract` -- reading an X post out of its page.

The pages here are BUILT, not captured: a real X page names a third party and
must not enter git (the proposal's fixture section; P-88 and P-89 are why the
shape matters). The builder reproduces the structure measured on 2026-10-02 --
`<article>`, `/<handle>/status/<id>` links, the first `<div dir="auto">`,
`data-engagement-action="reply"` -- and nothing else, so a test can only pass by
reading those. One test runs the extractor against the real uncommitted
capture when it exists, which is the only place the builder's claim to
resemble X is ever checked.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mfp.adapters.x_extract import (
    author_chain,
    locate_focal,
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

RAW = Path(__file__).resolve().parents[1] / "fixtures" / "_raw" / "x" / "s1" / "page_expanded.html"


def article(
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


class TestFields:
    def test_a_quoted_post_does_not_become_the_articles_identity(self) -> None:
        html = page(article(A, "author", "quoting", quote_of=STRANGER))
        assert [a.status_id for a in read_articles(html)] == [A]

    def test_a_clipped_post_says_so_and_does_not_read_the_buttons_label(self) -> None:
        html = page(article(A, "author", "start of a long post", clipped=True))
        only = read_articles(html)[0]
        assert only.clipped is True
        assert only.text == "start of a long post"

    def test_pictures_count_and_profile_photos_do_not(self) -> None:
        html = page(
            article(A, "author", "with a picture", images=("https://pbs.twimg.com/media/x.jpg",)),
            article(B, "author", "without"),
        )
        a, b = read_articles(html)
        assert (a.media, b.media) == (1, 0)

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
