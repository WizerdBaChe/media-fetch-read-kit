"""D-168: the Bilibili official-API fallback behind yt-dlp.

Rung 0 (example tests). The API answers below are cut down from real
answers captured 2026-10-29 for BV1DemoV4ex1 (anonymous, no cookies); the
WBI vector is the public worked example of Bilibili's signing scheme.
"""

from __future__ import annotations

import copy

import pytest

from mfp.adapters import bilibili_api
from mfp.adapters.bilibili_api import (
    BilibiliApiError,
    fetch_payload,
    is_initial_state_failure,
    mixin_key,
    sign_wbi,
    video_ref,
)
from mfp.adapters.ytdlp import YtDlpAdapter, YtDlpUnavailable
from mfp.config import AppConfig
from mfp.errors import RateLimitedError, UpstreamStructureChange, UpstreamUnreachable
from mfp.adapters.base import FetchContext

URL = "https://www.bilibili.com/video/BV1DemoV4ex1"
INITIAL_STATE_STDERR = (
    "WARNING: [BiliBili] something harmless\n"
    "ERROR: [BiliBili] 1DemoV4ex1: Unable to extract initial state; please report this issue"
)

NAV = {
    "code": -101,
    "message": "账号未登录",
    "data": {
        "wbi_img": {
            "img_url": "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png",
            "sub_url": "https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png",
        }
    },
}

VIEW = {
    "bvid": "BV1DemoV4ex1",
    "aid": 1,
    "title": "示範影片標題",
    "desc": "示範影片說明",
    "owner": {"mid": 10000001, "name": "demo_uploader"},
    "pubdate": 1615036674,
    "duration": 765,
    "cid": 100000001,
    "pic": "http://i0.hdslb.com/bfs/archive/x.jpg",
    "pages": [{"cid": 100000001, "page": 1, "part": "p1", "duration": 765}],
}
DETAIL = {"code": 0, "message": "0", "data": {"View": VIEW, "Tags": [{"tag_name": "標籤甲"}, {"tag_name": "標籤乙"}]}}

CDN = "https://upos-sz-mirrorcosov.bilivideo.com/upgcxcode/96/06/100000001"
PLAYURL = {
    "code": 0,
    "message": "0",
    "data": {
        "dash": {
            "video": [
                {"id": 32, "width": 852, "height": 480, "codecs": "avc1.64001F",
                 "mimeType": "video/mp4", "bandwidth": 402887, "baseUrl": f"{CDN}-1-100047.m4s?a=1"},
                {"id": 16, "width": 640, "height": 360, "codecs": "avc1.64001E",
                 "mimeType": "video/mp4", "bandwidth": 180709, "baseUrl": f"{CDN}-1-100046.m4s?a=1"},
            ],
            "audio": [
                {"id": 30216, "codecs": "mp4a.40.2", "mimeType": "audio/mp4",
                 "bandwidth": 67283, "baseUrl": f"{CDN}-1-30216.m4s?a=1"},
                {"id": 30280, "codecs": "mp4a.40.2", "mimeType": "audio/mp4",
                 "bandwidth": 130859, "baseUrl": f"{CDN}-1-30280.m4s?a=1"},
            ],
        }
    },
}


def _fake_api(*, detail=DETAIL, playurl=PLAYURL, calls=None):
    answers = {
        bilibili_api.NAV_URL: NAV,
        bilibili_api.DETAIL_URL: detail,
        bilibili_api.PLAYURL_URL: playurl,
    }

    def get_json(url, params):
        if calls is not None:
            calls.append((url, dict(params)))
        answer = answers[url]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return get_json


class _BudgetSpy:
    def __init__(self) -> None:
        self.acquired: list[str] = []

    def acquire(self, platform: str) -> None:
        self.acquired.append(platform)


def _ctx(**overrides) -> FetchContext:
    return FetchContext(
        budget=_BudgetSpy(),  # type: ignore[arg-type]
        config=AppConfig(),
        output_root="D:/out",
        **overrides,
    )


def _failing_ytdlp(stderr: str):
    def probe(url, *, platform, **_):
        raise YtDlpUnavailable("yt-dlp exited 1", stderr=stderr)

    return probe


# --- signing ---------------------------------------------------------------


def test_wbi_signature_matches_the_public_worked_example() -> None:
    key = mixin_key(NAV["data"]["wbi_img"]["img_url"], NAV["data"]["wbi_img"]["sub_url"])
    assert key == "ea1db124af3c7062474693fa704f4ff8"
    signed = sign_wbi({"foo": "114", "bar": "514", "zab": 1919810}, key, now=1702204169)
    assert signed["w_rid"] == "8f6f2b5b3d485fe1886cec6a0be8c5d4"
    assert signed["wts"] == "1702204169"


def test_wbi_signature_strips_the_characters_bilibili_strips() -> None:
    key = "k" * 32
    assert sign_wbi({"q": "a!b'c(d)e*"}, key, now=1)["q"] == "abcde"


# --- URL reading -----------------------------------------------------------


@pytest.mark.parametrize(
    "url,expected",
    [
        (URL, ({"bvid": "BV1DemoV4ex1"}, None)),
        ("https://www.bilibili.com/video/bv1DemoV4ex1/?p=3&t=4", ({"bvid": "BV1DemoV4ex1"}, 3)),
        ("https://www.bilibili.com/en/video/BV1DemoW5eF2", ({"bvid": "BV1DemoW5eF2"}, None)),
        ("https://www.bilibili.com/video/av170001", ({"aid": "170001"}, None)),
        ("https://www.bilibili.com/festival/x?bvid=BV1DemoV4ex1", ({"bvid": "BV1DemoV4ex1"}, None)),
        ("https://www.bilibili.com/video/BV1DemoV4ex1?p=0", ({"bvid": "BV1DemoV4ex1"}, None)),
        ("https://www.bilibili.com/bangumi/play/ep1", None),
    ],
)
def test_video_ref_reads_the_id_and_part(url, expected) -> None:
    assert video_ref(url) == expected


def test_only_the_initial_state_error_line_triggers_the_fallback() -> None:
    assert is_initial_state_failure(["ERROR: [BiliBili] x: Unable to extract initial state"])
    assert not is_initial_state_failure(["ERROR: [BiliBili] x: HTTP Error 412: Precondition Failed"])


# --- payload ---------------------------------------------------------------


def test_payload_is_shaped_like_yt_dlp_dump_json() -> None:
    calls: list = []
    payload = fetch_payload(URL, get_json=_fake_api(calls=calls))
    assert [c[0] for c in calls] == [
        bilibili_api.NAV_URL, bilibili_api.DETAIL_URL, bilibili_api.PLAYURL_URL,
    ]
    assert calls[2][1]["cid"] == "100000001" and calls[2][1]["fnval"] == "4048"
    assert all("w_rid" in c[1] for c in calls[1:])
    assert payload["id"] == "BV1DemoV4ex1"
    assert payload["uploader"] == "demo_uploader"
    assert payload["upload_date"] == "20210306"
    assert payload["tags"] == ["標籤甲", "標籤乙"]
    assert payload["subtitles"]["danmaku"][0]["url"] == "https://comment.bilibili.com/100000001.xml"
    videos = [f for f in payload["formats"] if f["vcodec"] != "none"]
    audios = [f for f in payload["formats"] if f["vcodec"] == "none"]
    assert len(videos) == 2 and len(audios) == 2
    assert all(f["acodec"] == "none" for f in videos)
    assert {f["ext"] for f in audios} == {"m4a"}
    assert all(f["http_headers"] == {"Referer": "https://www.bilibili.com/"} for f in payload["formats"])


def test_a_multi_part_video_reads_the_asked_part() -> None:
    view = dict(VIEW, pages=[
        {"cid": 11, "page": 1, "part": "first", "duration": 10},
        {"cid": 22, "page": 2, "part": "second", "duration": 20},
    ])
    detail = {"code": 0, "data": {"View": view, "Tags": []}}
    calls: list = []
    payload = fetch_payload(URL + "?p=2", get_json=_fake_api(detail=detail, calls=calls))
    assert calls[2][1]["cid"] == "22"
    assert payload["id"] == "BV1DemoV4ex1_p2"
    assert payload["title"].endswith("p02 second")
    assert payload["duration"] == 20

    with pytest.raises(BilibiliApiError):
        fetch_payload(URL + "?p=3", get_json=_fake_api(detail=detail))


# --- adapter wiring --------------------------------------------------------


def test_adapter_falls_back_on_initial_state_and_pairs_dash_audio() -> None:
    ctx = _ctx()
    adapter = YtDlpAdapter(
        probe_fn=_failing_ytdlp(INITIAL_STATE_STDERR),
        bilibili_payload_fn=lambda url: fetch_payload(url, get_json=_fake_api()),
    )
    manifest = adapter.probe(URL, ctx)
    assert ctx.budget.acquired == ["bilibili", "bilibili"]  # yt-dlp's slot + the fallback's
    item = manifest.items[0]
    assert {(v.width, v.height) for v in item.variants} == {(852, 480), (640, 360)}
    assert all(v.needs_mux for v in item.variants)
    assert item.audio is not None and item.audio.bitrate == 130859
    assert item.audio.request_headers == {"Referer": "https://www.bilibili.com/"}
    assert [s.kind for s in item.sidecars] == ["danmaku"]
    assert manifest.source.id == "BV1DemoV4ex1"
    assert manifest.source.author == "demo_uploader"


# --- the second mirror (P-100) ----------------------------------------------

AKAMAI = "https://upos-hz-mirrorakam.akamaized.net/upgcxcode/96/06/100000001-1-30280.m4s"
COSOV = "https://upos-sz-mirrorcosov.bilivideo.com/upgcxcode/96/06/100000001-1-30280.m4s"


@pytest.mark.parametrize("key", ["backupUrl", "backup_url"])
def test_the_mirror_playurl_names_reaches_the_variant(key: str) -> None:
    playurl = copy.deepcopy(PLAYURL)
    for kind in ("audio", "video"):
        for row in playurl["data"]["dash"][kind]:
            row[key] = [f"{AKAMAI}?hdnts=2"]
    adapter = YtDlpAdapter(
        probe_fn=_failing_ytdlp(INITIAL_STATE_STDERR),
        bilibili_payload_fn=lambda url: fetch_payload(url, get_json=_fake_api(playurl=playurl)),
    )
    item = adapter.probe(URL, _ctx()).items[0]
    assert item.audio.backup_urls == [f"{AKAMAI}?hdnts=2"]
    assert all(v.backup_urls == [f"{AKAMAI}?hdnts=2"] for v in item.variants)


@pytest.mark.parametrize(
    ("url", "stated", "expected"),
    [
        # yt-dlp drops `backupUrl`, so the other mirror is derived; the query
        # is the signature and travels whole.
        (f"{AKAMAI}?a=1&hdnts=2", None, [f"{COSOV}?a=1&hdnts=2"]),
        # The reverse was refused with 403: Akamai wants a token of its own.
        (f"{COSOV}?a=1", None, []),
        ("https://rr1---sn.googlevideo.com/videoplayback?a=1", None, []),
        # What the platform states wins, and nothing but https is accepted.
        (f"{AKAMAI}?a=1", [f"{COSOV}?a=9"], [f"{COSOV}?a=9"]),
        (f"{COSOV}?a=1", ["http://plain.test/x", 7, None], []),
        (f"{AKAMAI}?a=1", [], [f"{COSOV}?a=1"]),
    ],
)
def test_backup_mirrors(url: str, stated, expected: list[str]) -> None:
    assert bilibili_api.backup_urls(url, stated) == expected


def test_other_bilibili_failures_never_reach_the_fallback() -> None:
    called: list[str] = []
    adapter = YtDlpAdapter(
        probe_fn=_failing_ytdlp("ERROR: [BiliBili] x: HTTP Error 412: Precondition Failed"),
        bilibili_payload_fn=lambda url: called.append(url) or {},
    )
    with pytest.raises(RateLimitedError):
        adapter.probe(URL, _ctx())
    assert called == []


def test_the_initial_state_line_on_another_platform_does_not_trigger_it() -> None:
    called: list[str] = []
    adapter = YtDlpAdapter(
        probe_fn=_failing_ytdlp(INITIAL_STATE_STDERR),
        bilibili_payload_fn=lambda url: called.append(url) or {},
    )
    with pytest.raises(UpstreamStructureChange):
        adapter.probe("https://www.youtube.com/watch?v=abc", _ctx())
    assert called == []


@pytest.mark.parametrize(
    "failure,expected",
    [
        ({"code": -352, "message": "风控校验失败"}, RateLimitedError),
        ({"code": -412, "message": "请求被拦截"}, RateLimitedError),
        ({"code": -404, "message": "啥都木有"}, UpstreamStructureChange),
    ],
)
def test_an_api_refusal_is_classified_from_its_code(failure, expected) -> None:
    adapter = YtDlpAdapter(
        probe_fn=_failing_ytdlp(INITIAL_STATE_STDERR),
        bilibili_payload_fn=lambda url: fetch_payload(url, get_json=_fake_api(detail=failure)),
    )
    with pytest.raises(expected) as caught:
        adapter.probe(URL, _ctx())
    assert str(failure["code"]) in str(caught.value)


def test_a_transport_failure_in_the_fallback_is_unreachable() -> None:
    def broken(url):
        raise BilibiliApiError(
            "nav: ConnectError",
            lines=["ERROR: [bilibili-api] nav: TransportError (ConnectError)"],
        )

    adapter = YtDlpAdapter(probe_fn=_failing_ytdlp(INITIAL_STATE_STDERR), bilibili_payload_fn=broken)
    with pytest.raises(UpstreamUnreachable):
        adapter.probe(URL, _ctx())


def test_a_fallback_with_no_formats_is_not_a_success() -> None:
    empty = {"code": 0, "data": {"dash": {"video": [], "audio": []}}}
    adapter = YtDlpAdapter(
        probe_fn=_failing_ytdlp(INITIAL_STATE_STDERR),
        bilibili_payload_fn=lambda url: fetch_payload(url, get_json=_fake_api(playurl=empty)),
    )
    with pytest.raises(UpstreamStructureChange):
        adapter.probe(URL, _ctx())
