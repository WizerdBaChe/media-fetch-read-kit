"""Read an X post and the author's own thread out of the rendered page.

Measured 2026-10-02 (docs/spike-09-x-page-read.md): in mfp's own Chrome,
logged out, the document answers 200 and the page renders the focal post, the
author's continuation posts and a few replies as `<article>` blocks. The page
makes no data request that carries the thread, so the rendered DOM is the only
source -- the weaker of the proposal's two candidates, chosen by measurement
rather than preference.

Three things about that DOM decide the shape of this module:

* **No stable test ids.** `data-testid` matched nothing. What is stable enough
  to anchor on is structural: `<article>`, the `/<handle>/status/<id>` links,
  the first `<div dir="auto">` outside any link (the post's words), and
  `data-engagement-action="reply"` (the reply count). Class names are
  Tailwind utilities and are never read.
* **"Outside any link" is load-bearing** (measured 2026-12-22). The display
  name now sits in a `<div dir="auto">` of its own, inside the link to the
  profile, ahead of the words. Reading the first such `div` returned the
  author's NAME as the post's text, on every post, with nothing failing.
* **A picture is owned by the link beside it, not by being on the page**
  (P-88). Each picture is an `<img>` followed by a
  `/<handle>/status/<id>/photo/<n>` link. That link says whose picture it is
  and which one, so a quoted post's picture is never taken as this post's,
  and an `<img>` with no such link is counted and reported, never guessed.
* **Identity is the status id, never position** (P-88). A page renders other
  people's posts beside the one asked for, and the focal post appears more
  than once. The focal post is the article whose id equals the URL's.
* **Time is in the id.** The page shows 「9月30日」 and 「18 小時」, which are
  localised and relative. An X status id is a snowflake: its high bits are the
  creation time in milliseconds, so timestamps and gaps are computed rather
  than parsed from prose (P-77).

Nothing here judges meaning (D-88/D-149): it returns structure and the
author's words, which stay untrusted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from mfp.models import Variant

#: Milliseconds from the Unix epoch to the snowflake epoch X counts from.
_SNOWFLAKE_EPOCH_MS = 1288834974657

_STATUS_HREF_RE = re.compile(r"^/([A-Za-z0-9_]+)/status/(\d+)(?:[/?#]|$)")
_PHOTO_HREF_RE = re.compile(r"^/([A-Za-z0-9_]+)/status/(\d+)/photo/(\d+)(?:[/?#]|$)")
_VIDEO_HREF_RE = re.compile(r"^/([A-Za-z0-9_]+)/status/(\d+)/video/(\d+)(?:[/?#]|$)")

#: Where X serves a post's media. Profile photos, emoji and link-card previews
#: live under other paths of the same host and are NOT media of the post.
_MEDIA_HOST = "pbs.twimg.com"
_PICTURE_PATH = "/media/"
_POSTER_PATHS = ("/ext_tw_video_thumb/", "/amplify_video_thumb/", "/tweet_video_thumb/")

#: `format` as the page states it -> the file's extension.
_PICTURE_FORMATS = {"jpg": "jpg", "jpeg": "jpg", "png": "png", "webp": "webp"}

#: The renditions X serves of one picture and the box each fits in, measured
#: 2026-12-22 on two pictures of different shapes: the long side is scaled to
#: the box and never up. `4096x4096` answered with the original's own size.
_RENDITION_BOXES = (("large", 2048), ("medium", 1200), ("900x900", 900), ("small", 680))

#: What X puts in `alt` when the author wrote no description, in the languages
#: a page has been seen or is documented in. A miss is harmless -- one word of
#: X's own ends up beside the author's -- so this is a tidy-up and not a gate.
_PLACEHOLDER_ALTS = frozenset({"圖片", "图片", "图像", "圖像", "Image", "画像", "이미지"})

_COUNT_RE = re.compile(r"^\d[\d,]*$")


@dataclass(frozen=True)
class XPicture:
    """One picture the page links to a post by number."""

    #: As the page states it, `name=large` and all; only the path and the
    #: format are read from it.
    src: str
    #: The original's size, from the `<img>`'s own attributes.
    width: int | None
    height: int | None
    alt: str | None
    #: `<n>` of `/photo/<n>`, 1-based.
    number: int = 0


@dataclass(frozen=True)
class XArticle:
    """One `<article>` on the page, as the page rendered it."""

    status_id: str
    handle: str
    #: The post's words, or None when the article carries none.
    text: str | None
    #: A control inside the words was still present: the text is clipped.
    clipped: bool
    #: The reply count the page printed, when it is a plain integer. A
    #: localised abbreviation (「1.2萬」) is None, not a guess (P-72).
    replies: int | None
    #: The pictures linked to THIS post, in the order X numbers them.
    pictures: tuple[XPicture, ...] = ()
    #: Video players and posters. Not read here; yt-dlp is the video path.
    videos: int = 0
    #: Pictures with no photo link to say whose they are.
    unowned: int = 0
    #: Pictures linked to another post, i.e. a quoted one.
    foreign: int = 0
    #: The `<n>` of every `/photo/<n>` link naming this post, drawn or not.
    linked: frozenset[int] = frozenset()

    @property
    def unloaded(self) -> int:
        """Pictures the page links to this post and did not draw."""
        return len(self.linked - {picture.number for picture in self.pictures})

    @property
    def number(self) -> int:
        return int(self.status_id)


def status_time(status_id: str) -> datetime:
    """The creation time an X status id encodes."""
    return datetime.fromtimestamp(
        ((int(status_id) >> 22) + _SNOWFLAKE_EPOCH_MS) / 1000, tz=timezone.utc
    )


class _ArticleParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.articles: list[_Raw] = []
        self._current: _Raw | None = None
        self._article_depth = 0
        self._body_div_depth = 0
        self._button_depth = 0
        self._link_depth = 0
        #: The photo link being read, when the picture is INSIDE it.
        self._open_photo: tuple[str, int] | None = None
        #: The picture waiting for the link that says whose it is.
        self._waiting: XPicture | None = None
        self._counting = False
        self._in_reply_action = False

    # -- structure ------------------------------------------------------------

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name: (value or "") for name, value in attrs}
        if tag == "article":
            if self._current is None:
                self._current = _Raw()
            self._article_depth += 1
            return
        current = self._current
        if current is None:
            return

        if tag == "a":
            self._link_depth += 1
            self._read_link(current, attributes.get("href", ""))
        elif tag == "div":
            if self._body_div_depth:
                self._body_div_depth += 1
            elif (
                attributes.get("dir") == "auto"
                and not self._link_depth
                and not current.body_done
            ):
                self._body_div_depth = 1
                current.body_started = True
        elif tag == "button" and self._body_div_depth:
            self._button_depth += 1
            current.clipped = True
        elif tag == "br" and self._body_div_depth:
            current.parts.append("\n")
        elif tag == "img":
            if self._body_div_depth and attributes.get("alt"):
                # An emoji is an <img> whose alt is the character.
                current.parts.append(attributes["alt"])
            self._read_image(current, attributes)
        elif tag == "video":
            current.videos += 1

        action = attributes.get("data-engagement-action")
        if action is not None:
            self._in_reply_action = action == "reply"
        if (
            tag == "span"
            and self._in_reply_action
            # The marker attribute was gone by 2026-12-22; `dir="ltr"` is on
            # the count in both the old markup and the new.
            and ("data-animated-count-visual" in attributes or attributes.get("dir") == "ltr")
            and current.reply_text is None
        ):
            self._counting = True
            current.reply_text = ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "article" and self._current is not None:
            self._article_depth -= 1
            if self._article_depth == 0:
                self._drop_waiting(self._current)
                self.articles.append(self._current)
                self._current = None
                self._body_div_depth = 0
                self._button_depth = 0
                self._link_depth = 0
                self._open_photo = None
                self._counting = False
                self._in_reply_action = False
            return
        if self._current is None:
            return
        if tag == "div" and self._body_div_depth:
            self._body_div_depth -= 1
            if self._body_div_depth == 0:
                self._current.body_done = True
        elif tag == "a" and self._link_depth:
            self._link_depth -= 1
            self._open_photo = None
        elif tag == "button" and self._button_depth:
            self._button_depth -= 1
        elif tag == "span" and self._counting:
            self._counting = False

    # -- links and pictures ---------------------------------------------------

    def _read_link(self, current: _Raw, href: str) -> None:
        photo = _PHOTO_HREF_RE.match(href)
        if photo:
            owner, number = photo.group(2), int(photo.group(3))
            current.media_links.append((photo.group(1), owner))
            current.photo_links.append((owner, number))
            self._open_photo = (owner, number)
            if self._waiting is not None:
                current.pictures.append((owner, replace(self._waiting, number=number)))
                self._waiting = None
            return
        # A picture's own link is the next one after it. Any other link in
        # between means it had none, and the photo link further on is about
        # a different picture.
        self._drop_waiting(current)
        video = _VIDEO_HREF_RE.match(href)
        if video:
            current.media_links.append((video.group(1), video.group(2)))
            return
        match = _STATUS_HREF_RE.match(href)
        if match:
            current.status_links.append((match.group(1), match.group(2)))

    def _read_image(self, current: _Raw, attributes: dict[str, str]) -> None:
        source = attributes.get("src", "")
        split = urlsplit(source)
        if split.scheme != "https" or split.hostname != _MEDIA_HOST:
            return
        if split.path.startswith(_POSTER_PATHS):
            current.videos += 1
            return
        if not split.path.startswith(_PICTURE_PATH):
            return
        alt = attributes.get("alt", "").strip()
        picture = XPicture(
            src=source,
            width=_dimension(attributes.get("width")),
            height=_dimension(attributes.get("height")),
            alt=alt if alt and alt not in _PLACEHOLDER_ALTS else None,
        )
        if self._open_photo is not None:
            owner, number = self._open_photo
            current.pictures.append((owner, replace(picture, number=number)))
            return
        self._drop_waiting(current)
        self._waiting = picture

    def _drop_waiting(self, current: _Raw) -> None:
        """The picture that was waiting never got its link."""
        if self._waiting is not None:
            current.unowned += 1
            self._waiting = None

    def handle_data(self, data: str) -> None:
        current = self._current
        if current is None:
            return
        if self._counting:
            current.reply_text = (current.reply_text or "") + data
        elif self._body_div_depth and not self._button_depth:
            current.parts.append(data)


@dataclass
class _Raw:
    status_links: list[tuple[str, str]] = field(default_factory=list)
    #: `/photo/<n>` and `/video/<n>` links, kept apart from `status_links`: a
    #: quoted post with four pictures has more of them than the post around
    #: it has links to itself, and would win the count below.
    media_links: list[tuple[str, str]] = field(default_factory=list)
    #: `(status id, <n>)` of every photo link, whether or not it had a picture.
    photo_links: list[tuple[str, int]] = field(default_factory=list)
    parts: list[str] = field(default_factory=list)
    clipped: bool = False
    #: `(status id the photo link names, picture)`.
    pictures: list[tuple[str, XPicture]] = field(default_factory=list)
    videos: int = 0
    unowned: int = 0
    reply_text: str | None = None
    body_started: bool = False
    body_done: bool = False


def _dimension(raw: str | None) -> int | None:
    return int(raw) if raw and raw.isdigit() and int(raw) > 0 else None


def _own_pictures(raw: _Raw, status_id: str) -> tuple[XPicture, ...]:
    """The pictures whose link names this post, once each, in X's order."""
    own: dict[int, XPicture] = {}
    for owner, picture in raw.pictures:
        if owner == status_id:
            own.setdefault(picture.number, picture)
    return tuple(own[number] for number in sorted(own))


def _own_identity(links: list[tuple[str, str]]) -> tuple[str, str] | None:
    """The `(handle, id)` the article is ABOUT.

    An article links to its own status several times (timestamp, view count,
    reply button) and to a quoted post at most once or twice, so the most
    frequent id is the article's own. A tie goes to the first link, which in
    every measured article was the post's own header.
    """
    if not links:
        return None
    counts: dict[str, int] = {}
    for _handle, status_id in links:
        counts[status_id] = counts.get(status_id, 0) + 1
    best = max(counts.values())
    for handle, status_id in links:
        if counts[status_id] == best:
            return handle, status_id
    return None


def _clean_text(parts: list[str]) -> str | None:
    text = "".join(parts).strip()
    return text or None


def read_articles(html: str) -> list[XArticle]:
    """Every distinct post on the page, in page order.

    The same post can be rendered twice (the focal post was, in the probe), so
    duplicates collapse on status id, keeping the copy that has words and, on
    a tie, the one that came first. An `<article>` that names no status of its
    own is not a post (an ad, a placeholder) and is dropped.
    """
    parser = _ArticleParser()
    parser.feed(html)
    parser.close()

    ordered: list[XArticle] = []
    index: dict[str, int] = {}
    for raw in parser.articles:
        identity = _own_identity(raw.status_links or raw.media_links)
        if identity is None:
            continue
        handle, status_id = identity
        reply_text = (raw.reply_text or "").strip()
        article = XArticle(
            status_id=status_id,
            handle=handle,
            text=_clean_text(raw.parts),
            clipped=raw.clipped,
            replies=int(reply_text.replace(",", "")) if _COUNT_RE.match(reply_text) else None,
            pictures=_own_pictures(raw, status_id),
            videos=raw.videos,
            unowned=raw.unowned,
            foreign=sum(1 for owner, _picture in raw.pictures if owner != status_id),
            linked=frozenset(
                number for owner, number in raw.photo_links if owner == status_id
            ),
        )
        seen_at = index.get(status_id)
        if seen_at is None:
            index[status_id] = len(ordered)
            ordered.append(article)
            continue
        kept, other = ordered[seen_at], article
        if kept.text is None and other.text is not None:
            kept, other = other, kept
        # Two copies of one post, and either may have drawn less than the other.
        drawn = {p.number: p for p in (*other.pictures, *kept.pictures)}
        ordered[seen_at] = replace(
            kept,
            pictures=tuple(drawn[number] for number in sorted(drawn)),
            linked=kept.linked | other.linked,
            videos=max(kept.videos, other.videos),
            unowned=max(kept.unowned, other.unowned),
            foreign=max(kept.foreign, other.foreign),
        )
    return ordered


def picture_variants(picture: XPicture) -> list[Variant]:
    """Every rendition X serves of one picture, best first.

    Sizes are computed from the original's, which the page states; a rendition
    whose box the original already fits in would be the same picture again and
    is left out. A page that states no size gives the original alone: the
    size policy compares numbers, and an invented one would be believed.
    """
    split = urlsplit(picture.src)
    stem, dot, suffix = split.path.rpartition(".")
    stated = parse_qs(split.query).get("format", [suffix if dot else ""])[0].lower()
    ext = _PICTURE_FORMATS.get(stated)
    if ext is None:
        return []
    path = stem if dot and suffix.lower() in _PICTURE_FORMATS else split.path
    base = f"https://{_MEDIA_HOST}{path}?format={stated}&name="

    width, height = picture.width, picture.height
    variants = [Variant(url=f"{base}orig", ext=ext, width=width, height=height)]
    if width is None or height is None:
        return variants
    longest = max(width, height)
    for name, box in _RENDITION_BOXES:
        if longest > box:
            variants.append(
                Variant(
                    url=f"{base}{name}",
                    ext=ext,
                    width=int(width * box / longest + 0.5),
                    height=int(height * box / longest + 0.5),
                )
            )
    return variants


def locate_focal(articles: list[XArticle], post_id: str) -> XArticle | None:
    """The article whose status id is the URL's, or None -- never "the first"."""
    return next((a for a in articles if a.status_id == post_id), None)


def author_chain(articles: list[XArticle], focal: XArticle) -> list[XArticle]:
    """The focal post and the author's own posts that follow it directly.

    Contiguous in page order and the same account, with ids that keep rising.
    Contiguity is the point: the self-thread renders as one run, and the
    author's reply to some commenter further down is the same account but not
    a continuation. Ancestors above a focal reply are not collected.
    """
    start = articles.index(focal)
    chain = [focal]
    for article in articles[start + 1 :]:
        if article.handle.lower() != focal.handle.lower():
            break
        if article.number <= chain[-1].number:
            break
        chain.append(article)
    return chain


def reply_counts(
    articles: list[XArticle], chain: list[XArticle]
) -> tuple[int | None, int | None]:
    """`(stated, seen)`: what the page prints against what it shipped.

    Never derived from each other (the Threads rule). `seen` counts posts on
    the page that are not part of the chain, which for a logged-out page is a
    handful; `stated` is the focal post's printed reply count.
    """
    stated = chain[0].replies
    in_chain = {article.status_id for article in chain}
    seen = sum(1 for article in articles if article.status_id not in in_chain)
    return stated, (seen if (stated is not None or seen) else None)


__all__ = [
    "XArticle",
    "XPicture",
    "author_chain",
    "locate_focal",
    "picture_variants",
    "read_articles",
    "reply_counts",
    "status_time",
]
