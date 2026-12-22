"""Bilibili's own API as a stand-in for yt-dlp's page read (D-168).

Since late October 2026 bilibili.com no longer embeds
`window.__INITIAL_STATE__` in the video page it serves a non-browser client,
and yt-dlp's extractor stops at `Unable to extract initial state`
(docs/probe-bilibili-initial-state-2026-10-28.md). The upstream fix,
yt-dlp PR #17898, reads the same facts from the WBI-signed
`x/web-interface/wbi/view/detail` endpoint instead; it was still unmerged on
2026-10-29. This module does the same read, so `mfp` works now and steps
aside the day yt-dlp works again: it runs ONLY after yt-dlp has failed with
that exact message.

It builds a dict in the shape of a `yt-dlp --dump-json` object and hands it
to `manifest_from_dump`, so row classification, container pairing, audio
choice and danmaku all go through the code yt-dlp output already goes
through. Nothing here decides quality.

What it does not do: log in or carry cookies (D-2), so the ceiling is what
Bilibili serves an anonymous viewer (measured 480p on 2026-10-29, the same
as yt-dlp without cookies); bangumi/festival/interactive videos; a
multi-part video's other parts (the URL's `?p=` part, or part 1).
"""

from __future__ import annotations

import hashlib
import re
import time
import urllib.parse
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import httpx

#: yt-dlp's own words for the failure this module stands in for. Matched on
#: yt-dlp's ERROR line only, never anywhere else in stderr.
INITIAL_STATE_FAILURE = "unable to extract initial state"

REFERER = "https://www.bilibili.com/"

NAV_URL = "https://api.bilibili.com/x/web-interface/nav"
DETAIL_URL = "https://api.bilibili.com/x/web-interface/wbi/view/detail"
PLAYURL_URL = "https://api.bilibili.com/x/player/wbi/playurl"

#: `getMixinKey()` from Bilibili's player script, as yt-dlp carries it.
MIXIN_KEY_ENC_TAB: tuple[int, ...] = (
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
    61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
    36, 20, 34, 44, 52,
)

#: DASH, every codec, 4K/HDR/Dolby flags -- the value yt-dlp sends. What an
#: anonymous viewer actually gets is the server's call, not this number's.
FNVAL_DASH_ALL = 4048

#: API codes that mean "refused on purpose", reported as the HTTP status
#: `classify_failure` already reads as a block (-412 is Bilibili's spelling of
#: 412; -352 is its risk-control refusal, yt-dlp's "please wait and try
#: later"). Every other non-zero code stays unclassified.
_BLOCK_CODES: frozenset[int] = frozenset({-412, -352})

_MIME_EXT = {"video/mp4": "mp4", "audio/mp4": "m4a", "video/webm": "webm", "audio/webm": "weba"}

_BVID_RE = re.compile(r"/video/(BV[0-9A-Za-z]{10})", re.I)
_AVID_RE = re.compile(r"/video/av(\d+)", re.I)

GetJson = Callable[[str, dict[str, Any]], Any]

#: The two mirrors an overseas viewer was given, measured 2026-12-22: every
#: stream names one as `baseUrl` and the other as `backupUrl`, and which is
#: which changes from one answer to the next.
AKAMAI_MIRROR = "upos-hz-mirrorakam.akamaized.net"
COSOV_MIRROR = "upos-sz-mirrorcosov.bilivideo.com"


class BilibiliApiError(Exception):
    """The fallback could not produce a payload.

    `lines` is written in yt-dlp's stderr dialect (`ERROR: ...`, `HTTP Error
    NNN`, `TransportError`) on purpose, so the adapter classifies it with the
    same `classify_failure` and no second table exists (D-155).
    """

    def __init__(self, message: str, *, lines: list[str]) -> None:
        super().__init__(message)
        self.lines = lines


def is_initial_state_failure(error_lines: list[str]) -> bool:
    return any(INITIAL_STATE_FAILURE in line.lower() for line in error_lines)


def video_ref(url: str) -> tuple[dict[str, str], int | None] | None:
    """(`{"bvid": ...}` or `{"aid": ...}`, the `?p=` part) for a video URL."""
    split = urllib.parse.urlsplit(url)
    query = dict(urllib.parse.parse_qsl(split.query))
    part: int | None = None
    if query.get("p", "").isdigit() and int(query["p"]) >= 1:
        part = int(query["p"])
    if match := _BVID_RE.search(split.path):
        bvid = match.group(1)
        return {"bvid": "BV" + bvid[2:]}, part
    if match := _AVID_RE.search(split.path):
        return {"aid": match.group(1)}, part
    if query.get("bvid", "").upper().startswith("BV"):
        return {"bvid": "BV" + query["bvid"][2:]}, part
    return None


def mixin_key(img_url: str, sub_url: str) -> str:
    lookup = "".join(u.rpartition("/")[2].partition(".")[0] for u in (img_url, sub_url))
    return "".join(lookup[i] for i in MIXIN_KEY_ENC_TAB if i < len(lookup))[:32]


def sign_wbi(params: dict[str, Any], key: str, *, now: float | None = None) -> dict[str, str]:
    """WBI signature: sorted, filtered, urlencoded, md5 with the mixin key."""
    signed = dict(params, wts=round(time.time() if now is None else now))
    clean = {
        k: "".join(ch for ch in str(v) if ch not in "!'()*")
        for k, v in sorted(signed.items())
    }
    clean["w_rid"] = hashlib.md5(
        (urllib.parse.urlencode(clean) + key).encode()
    ).hexdigest()
    return clean


def backup_urls(url: str, stated: Any = None) -> list[str]:
    """The other mirrors holding the bytes `url` names, best first (P-100).

    `stated` is playurl's own `backupUrl` list. yt-dlp reads only `baseUrl`
    (its master branch too, 2026-12-22), so on that path the second mirror is
    derived: a URL signed for the Akamai mirror is accepted unchanged by the
    other one -- 206, same total. The reverse is refused with 403 (Akamai
    wants its own `hdnts` token), so nothing is derived for a COSOV URL. A
    derived URL that stops being accepted costs one refused request, after
    the first mirror had already failed.
    """
    if isinstance(stated, list):
        named = [u for u in stated if isinstance(u, str) and u.startswith("https://")]
        if named:
            return named
    split = urllib.parse.urlsplit(url)
    if split.scheme == "https" and split.netloc == AKAMAI_MIRROR:
        return [urllib.parse.urlunsplit(split._replace(netloc=COSOV_MIRROR))]
    return []


def _stated_backups(row: dict[str, Any]) -> Any:
    return row.get("backupUrl") or row.get("backup_url")


def _ext_of(mime: Any, fallback: str) -> str:
    return _MIME_EXT.get(str(mime or "").lower(), fallback)


def formats_from_playinfo(data: dict[str, Any]) -> list[dict[str, Any]]:
    """yt-dlp-shaped `formats` rows from a playurl `data` object.

    DASH only. A `durl` (legacy FLV/MP4) answer is not translated: it is
    what a logged-in or very old video gets, and none was observed for an
    anonymous request.
    """
    headers = {"Referer": REFERER}
    dash = data.get("dash") if isinstance(data.get("dash"), dict) else {}
    audios = [a for a in dash.get("audio") or [] if isinstance(a, dict)]
    rows: list[dict[str, Any]] = []
    for audio in audios:
        url = audio.get("baseUrl") or audio.get("base_url")
        if not url:
            continue
        rows.append({
            "url": url,
            "backup_urls": _stated_backups(audio),
            "ext": _ext_of(audio.get("mimeType") or audio.get("mime_type"), "m4a"),
            "acodec": str(audio.get("codecs") or "").lower() or None,
            "vcodec": "none",
            "tbr": (audio.get("bandwidth") or 0) / 1000 or None,
            "format_id": str(audio.get("id") or ""),
            "protocol": "https",
            "http_headers": headers,
        })
    for video in dash.get("video") or []:
        if not isinstance(video, dict):
            continue
        url = video.get("baseUrl") or video.get("base_url")
        if not url:
            continue
        rows.append({
            "url": url,
            "backup_urls": _stated_backups(video),
            "ext": _ext_of(video.get("mimeType") or video.get("mime_type"), "mp4"),
            "width": video.get("width"),
            "height": video.get("height"),
            "vcodec": video.get("codecs"),
            "acodec": "none" if audios else None,
            "tbr": (video.get("bandwidth") or 0) / 1000 or None,
            "format_id": str(video.get("id") or ""),
            "protocol": "https",
            "http_headers": headers,
        })
    return rows


def payload_from_api(
    view: dict[str, Any],
    tags: list[Any],
    playinfo: dict[str, Any],
    *,
    part: int | None,
) -> dict[str, Any]:
    """One yt-dlp-shaped `--dump-json` object from the three API answers."""
    pages = [p for p in view.get("pages") or [] if isinstance(p, dict)]
    multi = len(pages) > 1
    chosen = part if part is not None else (1 if multi else None)
    page = pages[chosen - 1] if chosen and chosen <= len(pages) else None
    cid = (page or {}).get("cid") or view.get("cid")
    title = str(view.get("title") or "")
    if multi and page is not None:
        title += f" p{chosen:02d} {page.get('part') or ''}".rstrip()
    owner = view.get("owner") if isinstance(view.get("owner"), dict) else {}
    pubdate = view.get("pubdate")
    upload_date = (
        datetime.fromtimestamp(pubdate, tz=timezone.utc).strftime("%Y%m%d")
        if isinstance(pubdate, int) and pubdate > 0 else None
    )
    bvid = str(view.get("bvid") or "")
    return {
        "id": f"{bvid}_p{chosen}" if chosen else bvid,
        "title": title,
        "description": view.get("desc") or None,
        "uploader": owner.get("name"),
        "uploader_id": str(owner["mid"]) if owner.get("mid") is not None else None,
        "upload_date": upload_date,
        "timestamp": pubdate if isinstance(pubdate, int) else None,
        "duration": (page or {}).get("duration") or view.get("duration"),
        "thumbnail": view.get("pic"),
        "tags": [t.get("tag_name") for t in tags if isinstance(t, dict) and t.get("tag_name")],
        "extractor": "BiliBili",
        "extractor_key": "BiliBili",
        "formats": formats_from_playinfo(playinfo),
        "subtitles": (
            {"danmaku": [{"ext": "xml", "url": f"https://comment.bilibili.com/{cid}.xml"}]}
            if cid else {}
        ),
        "http_headers": {"Referer": REFERER},
    }


def _api_data(answer: Any, endpoint: str) -> dict[str, Any]:
    if not isinstance(answer, dict):
        raise BilibiliApiError(
            f"{endpoint} answered a {type(answer).__name__}",
            lines=[f"ERROR: [bilibili-api] {endpoint} answered a non-object"],
        )
    code = answer.get("code")
    if code == 0 and isinstance(answer.get("data"), dict):
        return answer["data"]
    message = str(answer.get("message") or "")
    lines = [f"ERROR: [bilibili-api] {endpoint} answered code {code}: {message}"]
    if code in _BLOCK_CODES:
        lines.append(f"ERROR: [bilibili-api] HTTP Error 412: code {code} is a refusal")
    raise BilibiliApiError(f"{endpoint} answered code {code}: {message}", lines=lines)


def _default_get_json(client: httpx.Client) -> GetJson:
    def get(url: str, params: dict[str, Any]) -> Any:
        endpoint = url.rsplit("/", 1)[-1]
        try:
            response = client.get(url, params=params)
        except httpx.TransportError as exc:
            raise BilibiliApiError(
                f"{endpoint}: {type(exc).__name__}: {exc}",
                lines=[f"ERROR: [bilibili-api] {endpoint}: TransportError ({type(exc).__name__})"],
            ) from exc
        if response.status_code != 200:
            raise BilibiliApiError(
                f"{endpoint}: HTTP {response.status_code}",
                lines=[f"ERROR: [bilibili-api] {endpoint}: HTTP Error {response.status_code}"],
            )
        try:
            return response.json()
        except ValueError as exc:
            raise BilibiliApiError(
                f"{endpoint}: not JSON",
                lines=[f"ERROR: [bilibili-api] {endpoint} answered something that is not JSON"],
            ) from exc

    return get


def fetch_payload(
    url: str,
    *,
    get_json: GetJson | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    """nav (WBI keys) -> view/detail -> playurl, as one yt-dlp-shaped payload.

    Three requests to api.bilibili.com, no cookies. Raises
    `BilibiliApiError` on every failure.
    """
    ref = video_ref(url)
    if ref is None:
        raise BilibiliApiError(
            "not a Bilibili video URL this fallback reads",
            lines=["ERROR: [bilibili-api] the URL names no BV/av video id"],
        )
    ids, part = ref

    client: httpx.Client | None = None
    if get_json is None:
        from mfp.download import DEFAULT_USER_AGENT, new_http_client

        client = new_http_client(
            headers={"User-Agent": user_agent or DEFAULT_USER_AGENT, "Referer": REFERER},
            follow_redirects=True,
            timeout=httpx.Timeout(connect=10.0, read=20.0, write=10.0, pool=10.0),
        )
        get_json = _default_get_json(client)
    try:
        # nav answers code -101 (not logged in) and still carries the keys,
        # so its code is not checked; only the keys are.
        nav = get_json(NAV_URL, {})
        wbi = (nav.get("data") or {}).get("wbi_img") if isinstance(nav, dict) else None
        img_url = (wbi or {}).get("img_url")
        sub_url = (wbi or {}).get("sub_url")
        if not img_url or not sub_url:
            raise BilibiliApiError(
                "nav carried no WBI keys",
                lines=["ERROR: [bilibili-api] nav carried no wbi_img keys"],
            )
        key = mixin_key(img_url, sub_url)

        detail = _api_data(get_json(DETAIL_URL, sign_wbi(dict(ids), key)), "view/detail")
        view = detail.get("View")
        if not isinstance(view, dict) or not view.get("bvid"):
            raise BilibiliApiError(
                "view/detail carried no View",
                lines=["ERROR: [bilibili-api] view/detail carried no View object"],
            )
        tags = detail.get("Tags") if isinstance(detail.get("Tags"), list) else []

        pages = [p for p in view.get("pages") or [] if isinstance(p, dict)]
        if part is not None and part > max(len(pages), 1):
            raise BilibiliApiError(
                f"part {part} does not exist ({len(pages)} parts)",
                lines=[f"ERROR: [bilibili-api] part p={part} not in {len(pages)} parts"],
            )
        index = (part or 1) - 1
        cid = pages[index].get("cid") if index < len(pages) else view.get("cid")
        playinfo = _api_data(
            get_json(
                PLAYURL_URL,
                sign_wbi(
                    {"bvid": view["bvid"], "cid": cid, "fnval": FNVAL_DASH_ALL, "try_look": 1},
                    key,
                ),
            ),
            "playurl",
        )
    finally:
        if client is not None:
            client.close()

    return payload_from_api(view, tags, playinfo, part=part)


__all__ = [
    "AKAMAI_MIRROR",
    "BilibiliApiError",
    "COSOV_MIRROR",
    "INITIAL_STATE_FAILURE",
    "backup_urls",
    "fetch_payload",
    "formats_from_playinfo",
    "is_initial_state_failure",
    "mixin_key",
    "payload_from_api",
    "sign_wbi",
    "video_ref",
]
