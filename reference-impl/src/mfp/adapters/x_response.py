"""X's own answer about a post, read beside yt-dlp's.

For an X post yt-dlp returns whatever video it can reach from it: the post's
own, one in the post it quotes, or, when there is neither, one on the first
page it links to. The first two look the same in its output, and the third
arrives under the other page's author, words and date. A fourth is in the
post's own media list and still not its own: a post can show another account's
video. All were filed as the post's own (P-102, the X form of P-88).

To answer at all, yt-dlp asks X for the post, and X's response lists the post's
media, the quoted post and the links separately. `--write-pages` makes the same
run save that response, so reading it costs no request and no browser. This
module runs yt-dlp that way and settles for every video whose it is.

What it does with one that is not the post's own is the user's ruling of
2026-12-22: fetch it all the same, and say where it is from (`MediaOrigin`).

The response is not a published format. When it is missing or has moved, the
videos come as yt-dlp gave them, with a note that nobody checked whose they
are: never a guess, and never a failure of a download that used to work.
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

from mfp import logs
from mfp.adapters import ytdlp
from mfp.adapters.x_extract import XPicture, picture_variants, status_time
from mfp.inputs import identify
from mfp.models import (
    ExcludedFormats,
    Manifest,
    ManifestSource,
    MediaItem,
    MediaOrigin,
)

#: Runs yt-dlp in the given folder, which is where `--write-pages` writes.
PageRunner = Callable[[list[str], Path], Any]

#: Larger than any answer about one post (measured 3-16 KB).
_MAX_PAGE_BYTES = 4 * 1024 * 1024

_VIDEO_TYPES = frozenset({"video", "animated_gif"})

#: Ids below this were handed out in sequence, before 2010-11-04, and hold no
#: time to read.
_FIRST_TIMED_ID = 29_700_859_247

NOT_CHECKED = (
    "X's own answer about this post could not be used, so whose video this is "
    "was not checked (it can be one the post quotes), pictures beside it are not "
    "listed, and a long text can be cut short"
)
NOT_LISTED = (
    "X's own answer does not list this video, so whose video this is was not "
    "checked: it can be one the post quotes"
)
WORDS_MISSING = (
    "X's own answer about this post could not be used, so the post's words are "
    "missing, and so are any pictures of its own"
)


@dataclass(frozen=True)
class XMedia:
    media_id: str
    #: `photo`, `video` or `animated_gif`, as X names them.
    type: str
    src: str = ""
    width: int | None = None
    height: int | None = None
    alt: str | None = None
    #: The post it was first posted in, when that is another account's.
    origin: MediaOrigin | None = None


@dataclass(frozen=True)
class XPost:
    """One post as X's response describes it."""

    post_id: str
    handle: str | None = None
    name: str | None = None
    text: str | None = None
    #: `YYYYMMDD` in UTC, the form yt-dlp's `upload_date` has.
    date: str | None = None
    links: tuple[str, ...] = ()
    media: tuple[XMedia, ...] = ()
    quoted: "XPost | None" = None
    #: The post's card as text. An ad's video is listed nowhere else, and a
    #: card has no one shape, so the video's id is looked for in all of it.
    card: str = ""

    @property
    def url(self) -> str:
        return f"https://x.com/{self.handle or 'i'}/status/{self.post_id}"

    def owns(self, media_id: str) -> bool:
        """Whether the post shows it, listed or inside its card.

        For a card with no media of its own to name, yt-dlp uses the post's id.
        """
        return (
            media_id == self.post_id
            or any(one.media_id == media_id for one in self.media)
            or (bool(media_id) and media_id in self.card)
        )

    def videos(self) -> int:
        return sum(1 for one in self.media if one.type in _VIDEO_TYPES)

    def origin_of(self, media_id: str) -> MediaOrigin | None:
        return next((one.origin for one in self.media if one.media_id == media_id), None)


# --- reading the response ----------------------------------------------------


def _at(value: Any, *path: str) -> Any:
    """`value[a][b]...`, or None where the shape is not that."""
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _rows(value: Any) -> list[dict]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _unwrapped(result: Any) -> dict | None:
    """The post itself, out of the wrapper X puts around a limited one."""
    inner = _at(result, "tweet")
    chosen = inner if isinstance(inner, dict) else result
    return chosen if isinstance(chosen, dict) else None


def _web_links(entities: Any) -> tuple[str, ...]:
    found: list[str] = []
    for row in _rows(_at(entities, "urls")):
        target = _text(row.get("expanded_url"))
        if target and urlsplit(target).scheme in ("http", "https") and target not in found:
            found.append(target)
    return tuple(found)


def _shown_from(row: dict, user_id: str | None) -> MediaOrigin | None:
    """Whose media this is, when the post shows another account's.

    X then names the post it was first in (`source_status_id_str`) and its
    account, and `expanded_url` leads there. An account showing its own earlier
    video again has nothing to credit to anybody else.
    """
    source_id = _text(row.get("source_status_id_str"))
    if source_id is None or not source_id.isdigit():
        return None
    if user_id is not None and _text(row.get("source_user_id_str")) == user_id:
        return None
    account = _at(row, "additional_media_info", "source_user", "user_results", "result", "legacy")
    handle = _text(_at(account, "screen_name"))
    if handle is None:
        path = urlsplit(_text(row.get("expanded_url")) or "").path.split("/")
        handle = path[1] if path[2:4] == ["status", source_id] else None
    return MediaOrigin(
        relation="reused",
        url=XPost(source_id, handle=handle).url,
        author=_text(_at(account, "name")) or handle,
    )


def _date(created_at: Any) -> str | None:
    """`Tue Sep 22 17:30:26 +0000 2026` as `20260922`, or None."""
    try:
        when = datetime.strptime(created_at, "%a %b %d %H:%M:%S %z %Y")
    except (TypeError, ValueError):
        return None
    return when.astimezone(timezone.utc).strftime("%Y%m%d")


def _post(result: Any, *, with_quoted: bool = True) -> XPost | None:
    result = _unwrapped(result)
    legacy = _at(result, "legacy")
    post_id = _text(_at(result, "rest_id"))
    if post_id is None or not isinstance(legacy, dict):
        return None
    if legacy.get("retweeted_status_result") is not None:
        # yt-dlp answers for the reposted post. What X lists where for one was
        # never measured, so it is not read as if it were an ordinary post.
        return None

    user = _at(result, "core", "user_results", "result", "legacy")
    user_id = _text(_at(result, "core", "user_results", "result", "rest_id"))
    note = _at(result, "note_tweet", "note_tweet_results", "result")
    # `full_text` is cut near 280 characters and says so nowhere; a long
    # post's words are in the note. Only the short form is HTML-escaped.
    whole = _text(_at(note, "text"))
    short = _text(legacy.get("full_text"))
    media = tuple(
        XMedia(
            media_id=row["id_str"],
            type=str(row.get("type") or ""),
            src=_text(row.get("media_url_https")) or "",
            width=_number(_at(row, "original_info", "width")),
            height=_number(_at(row, "original_info", "height")),
            alt=_text(row.get("ext_alt_text")),
            origin=_shown_from(row, user_id),
        )
        for row in _rows(_at(legacy, "extended_entities", "media"))
        if _text(row.get("id_str"))
    )
    card = result.get("card") if result else None
    return XPost(
        post_id=post_id,
        handle=_text(_at(user, "screen_name")),
        name=_text(_at(user, "name")),
        text=whole or (html.unescape(short) if short else None),
        date=_date(legacy.get("created_at")),
        links=_web_links(_at(note, "entity_set") if whole else legacy.get("entities")),
        media=media,
        quoted=(
            _post(_at(result, "quoted_status_result", "result"), with_quoted=False)
            if with_quoted
            else None
        ),
        card=json.dumps(card) if card else "",
    )


def read_post(folder: Path, post_id: str) -> XPost | None:
    """X's answer about `post_id` among the pages yt-dlp saved, or None.

    The same folder holds whatever else the run opened, a linked page included,
    and that page's owner chooses what is in it. So a file counts only when
    yt-dlp's name for it says it came from X and was asked for this post, and
    its content has to name the post too. The name is not proof: it starts with
    the last part of the page's address, which a site can choose. Two files
    that both claim to be the answer are therefore neither.
    """
    found: list[XPost] = []
    named = re.compile(
        rf"{re.escape(post_id)}_https_-_(?:[a-z.]+\.)?(?:x|twitter)\.com_.*TweetResultByRestId"
    )
    root = _extended(folder)
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if not named.match(name):
            continue
        try:
            if os.path.getsize(path) > _MAX_PAGE_BYTES:
                continue
            with open(path, encoding="utf-8", errors="replace") as handle:
                result = _at(json.load(handle), "data", "tweetResult", "result")
        except (OSError, json.JSONDecodeError):
            continue
        post = _post(result)
        if post is not None and post.post_id == post_id:
            found.append(post)
    return found[0] if len(found) == 1 else None


# --- whose video -------------------------------------------------------------


@dataclass
class _Sorted:
    """yt-dlp's rows, by whose they are."""

    own: list[dict] = field(default_factory=list)
    quoted: list[dict] = field(default_factory=list)
    linked: list[dict] = field(default_factory=list)
    #: On this post's page, and nothing says whether it is the post's or the
    #: quoted one's.
    untold: list[dict] = field(default_factory=list)


def _page_id(row: dict) -> str | None:
    """The X post whose page this row was read from, or None for any other page."""
    if str(row.get("extractor_key") or "").lower() != "twitter":
        return None
    if row.get("display_id"):
        return str(row["display_id"])
    split = urlsplit(str(row.get("webpage_url") or ""))
    identified = identify(split.hostname or "", split.path, {})
    return identified[1] if identified and identified[0] == "x" else None


def _sort(rows: list[dict], post_id: str, post: XPost | None) -> _Sorted:
    found = _Sorted()
    for row in rows:
        media_id = str(row.get("id") or "")
        if _page_id(row) != post_id and _text(row.get("webpage_url")):
            found.linked.append(row)
        elif post is not None and post.owns(media_id):
            found.own.append(row)
        elif post is not None and post.quoted is not None and post.quoted.owns(media_id):
            found.quoted.append(row)
        else:
            found.untold.append(row)
    return found


def _linked_origin(row: dict, posts: Mapping[str, XPost]) -> MediaOrigin:
    """The page the video is on, which for a link to an X post can be one more
    step away: that post may itself quote or show somebody else's video."""
    page = str(row["webpage_url"])
    author = _text(row.get("uploader")) or _text(row.get("channel"))
    there = posts.get(_page_id(row) or "")
    if there is not None:
        media_id = str(row.get("id") or "")
        shown = there.origin_of(media_id)
        if shown is not None:
            page, author = shown.url, shown.author
        elif not there.owns(media_id) and there.quoted is not None and there.quoted.owns(media_id):
            page, author = there.quoted.url, there.quoted.name
    return MediaOrigin(relation="linked", url=page, author=author)


def _count(videos: int, pictures: int) -> str:
    parts = [f"{videos} video(s)"] if videos else []
    return " and ".join(parts + ([f"{pictures} picture(s)"] if pictures else []))


def manifest_from_rows(
    rows: list[dict],
    posts: Mapping[str, XPost],
    *,
    url: str,
    post_id: str,
    audio_language: str | None = None,
    caption_language: str | None = None,
) -> Manifest:
    """One manifest for the post: its own media first, then what it leads to.

    `posts` are X's answers by post id: the post's own, and any X post it links
    to. Either can be absent.

    A post with a video of its own yields its own media only; a quoted video
    beside it is counted in the note, as a quoted picture already is on the
    page-reading path. Without one, the quoted or linked video is what the
    post leads to, and it comes with its origin.
    """
    post = posts.get(post_id)
    found = _sort(rows, post_id, post)
    items: list[MediaItem] = []
    excluded: dict[str, int] = {}
    notes: list[str] = []
    unconfirmed = False
    unusable = 0

    def add(row: dict, origin: MediaOrigin | None = None) -> None:
        nonlocal unconfirmed, unusable
        read = ytdlp.manifest_from_dump(
            row,
            platform="x",
            url=url,
            audio_language=audio_language,
            caption_language=caption_language,
        )
        unconfirmed = unconfirmed or read.captions_unconfirmed
        unusable += not read.items
        for one in read.excluded:
            excluded[one.reason] = excluded.get(one.reason, 0) + one.count
        for item in read.items:
            items.append(item.model_copy(update={"index": len(items), "origin": origin}))

    waiting = {str(row.get("id")): row for row in found.own}
    unknown_pictures = missing_videos = 0
    for one in post.media if post is not None else ():
        if one.type in _VIDEO_TYPES:
            row = waiting.pop(one.media_id, None)
            if row is None:
                missing_videos += 1
            else:
                add(row, one.origin)
        elif one.type == "photo":
            variants = picture_variants(XPicture(one.src, one.width, one.height, one.alt))
            if variants:
                items.append(
                    MediaItem(
                        index=len(items),
                        kind="image",
                        variants=variants,
                        alt_text=one.alt,
                        origin=one.origin,
                    )
                )
            else:
                unknown_pictures += 1
    for row in waiting.values():  # the card's
        add(row)
    for row in found.untold:
        add(row)

    quoted = post.quoted if post is not None else None
    left_videos = 0
    if quoted is not None:
        # Counted from X's list as well: yt-dlp does not open a quoted post
        # that X wraps as limited, and then returns nothing for it.
        left_videos = max(quoted.videos(), len(found.quoted))
        if not found.own:
            whose = MediaOrigin(relation="quoted", url=quoted.url, author=quoted.name)
            for row in found.quoted:
                add(row, quoted.origin_of(str(row.get("id"))) or whose)
            left_videos -= len(found.quoted)
    if found.linked and not (found.own or found.quoted or found.untold):
        # The first only: the rest are a linked playlist's, and expanding one
        # would be the crawl D-2 forbids.
        add(found.linked[0], _linked_origin(found.linked[0], posts))

    if found.untold:
        notes.append(NOT_CHECKED if post is None else NOT_LISTED)
    elif post is None:
        notes.append(WORDS_MISSING)
    if missing_videos:
        notes.append(f"{missing_videos} video(s) of the post that yt-dlp did not return")
    if unusable:
        notes.append(f"{unusable} video(s) offered in no format this build can download")
    if unknown_pictures:
        notes.append(f"{unknown_pictures} picture(s) in a format this build does not know")
    if quoted is not None:
        left = _count(left_videos, sum(1 for one in quoted.media if one.type == "photo"))
        if left:
            notes.append(f"{left} of the post it quotes ({quoted.url}), not fetched")

    logs.annotate(
        xOwner=(
            f"own={len(found.own)} quoted={len(found.quoted)} linked={len(found.linked)} "
            f"untold={len(found.untold)} answer={'read' if post is not None else 'none'}"
        )
    )
    return Manifest(
        source=_source(rows, post, found, url=url, post_id=post_id),
        items=items,
        degraded=bool(notes),
        degraded_reason="; ".join(notes) or None,
        excluded=[
            ExcludedFormats(reason=reason, count=count)
            for reason, count in sorted(excluded.items())
        ],
        captions_unconfirmed=unconfirmed,
    )


def _source(
    rows: list[dict], post: XPost | None, found: _Sorted, *, url: str, post_id: str
) -> ManifestSource:
    """The post the URL names, whoever the video belongs to.

    yt-dlp's own author, words and date are the post's only for a row read
    from the post's page. For a linked page they are that page's, and they
    used to be filed as the post's.
    """
    row = next((one for one in rows if one not in found.linked), {})
    handle = urlsplit(url).path.strip("/").split("/")[0]
    author = (
        (post.name or post.handle if post is not None else None)
        or _text(row.get("uploader"))
        or (handle if handle not in ("", "i") else None)
    )
    return ManifestSource(
        platform="x",
        url=url,
        id=post_id,
        author=author,
        caption=(
            post.text if post is not None
            else _text(row.get("description")) or _text(row.get("title"))
        ),
        timestamp=(
            _text(row.get("upload_date"))
            or (post.date if post is not None else None)
            or (
                status_time(post_id).strftime("%Y%m%d")
                if int(post_id) >= _FIRST_TIMED_ID
                else None
            )
        ),
        links=list(post.links) if post is not None else [],
    )


# --- the run -----------------------------------------------------------------


def _extended(folder: Path) -> str:
    """The folder's path in the form Windows opens at any length.

    yt-dlp cuts a page's file name at 240 characters and writes through this
    form itself, so without it the file is there and cannot be opened, or
    deleted.
    """
    whole = os.path.abspath(folder)
    return f"\\\\?\\{whole}" if os.name == "nt" else whole


def _run_in(argv: list[str], folder: Path) -> Any:
    return ytdlp.default_runner(argv, cwd=folder)


def probe(
    url: str,
    *,
    platform: str,
    executable: str | None = None,
    runner: PageRunner | None = None,
    audio_language: str | None = None,
    caption_language: str | None = None,
) -> Manifest:
    """`ytdlp.probe` for an X post: same arguments, same failures, one run.

    The saved pages hold a guest token and, in their names, this machine's
    address, so the folder is this run's own and goes when the run ends.
    """
    split = urlsplit(url)
    identified = identify(split.hostname or "", split.path, {})
    if identified is None or identified[0] != "x":
        raise ytdlp.YtDlpUnavailable(f"{url} is not an X post URL")
    post_id = identified[1]

    argv = ytdlp.build_argv(url, executable=executable, platform=platform)
    argv.insert(-1, "--write-pages")
    run = runner or _run_in
    folder = Path(tempfile.mkdtemp(prefix="mfp-x-"))
    try:
        rows = ytdlp.dump_rows(argv, lambda one: run(one, folder))
        asked = {post_id, *(page for row in rows if (page := _page_id(row)))}
        posts = {one: post for one in asked if (post := read_post(folder, one))}
    finally:
        shutil.rmtree(_extended(folder), ignore_errors=True)

    manifest = manifest_from_rows(
        rows,
        posts,
        url=url,
        post_id=post_id,
        audio_language=audio_language,
        caption_language=caption_language,
    )
    if not manifest.items:
        raise ytdlp.YtDlpUnavailable("yt-dlp returned no downloadable formats")
    return manifest


__all__ = [
    "NOT_CHECKED",
    "NOT_LISTED",
    "WORDS_MISSING",
    "XMedia",
    "XPost",
    "manifest_from_rows",
    "probe",
    "read_post",
]
