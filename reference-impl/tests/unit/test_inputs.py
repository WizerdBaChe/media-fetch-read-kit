"""Table-driven tests for `mfp.inputs` (PSM Batch 2 GUI §5, §13).

`inputs.py` is where untrusted pasted text first enters the system, so it
carries the same 100% coverage bar as `naming.py`. Every case named in the
PSM §13 input row has a test here, including the user's own glued-URL
example verbatim.
"""

from __future__ import annotations

import pytest

from mfp.inputs import (
    ParseResult,
    extract_urls,
    identify,
    normalize,
    parse,
)

IG = "https://www.instagram.com/p/DemoPostA01/"
IG_REEL = "https://www.instagram.com/reel/DemoPostB02/"
TH = "https://www.threads.com/@demo_threads_user/post/DemoPostJ09"
TH_SHARE = "https://www.threads.com/share/DemoShrA03/"


# --- extraction --------------------------------------------------------------


def test_extract_glued_urls_the_users_own_example() -> None:
    # Verbatim shape from the user's real paste: an igsh value running
    # straight into the next scheme with no separator.
    raw = (
        "https://www.instagram.com/p/DemoPostA01/?igsh=ZGVtbw"
        "https://www.instagram.com/reel/DemoPostB02/?igsh=NmI3"
    )
    urls, glued, _ = extract_urls(raw)
    assert len(urls) == 2
    assert glued == 1
    assert urls[0].endswith("igsh=ZGVtbw")
    assert urls[1].startswith("https://www.instagram.com/reel/")


def test_extract_three_glued_urls_counts_two_splits() -> None:
    raw = IG + IG_REEL + TH
    urls, glued, _ = extract_urls(raw)
    assert len(urls) == 3
    assert glued == 2


def test_extract_url_from_surrounding_prose() -> None:
    raw = f"看這個影片 {IG} 很讚"
    urls, glued, extracted = extract_urls(raw)
    assert urls == [IG]
    assert glued == 0
    assert extracted == 1


def test_bare_url_line_is_not_counted_as_extracted() -> None:
    urls, _, extracted = extract_urls(f"  {IG}  ")
    assert urls == [IG]
    assert extracted == 0


TRAILING_CASES = [
    pytest.param(f"{IG}.", IG, id="trailing-period"),
    pytest.param(f"{IG},", IG, id="trailing-comma"),
    pytest.param(f"看這個{IG}!", IG, id="trailing-bang"),
    pytest.param(f'"{IG}"', IG, id="trailing-quote"),
    pytest.param(f"({IG})", IG, id="unbalanced-close-paren-stripped"),
]


@pytest.mark.parametrize("raw, expected", TRAILING_CASES)
def test_trailing_punctuation_is_stripped(raw: str, expected: str) -> None:
    urls, _, _ = extract_urls(raw)
    assert urls == [expected]


def test_balanced_bracket_inside_url_survives() -> None:
    # A URL that genuinely contains a bracket pair must not be truncated.
    url = "https://example.com/a(b)c"
    urls, _, _ = extract_urls(url)
    assert urls == [url]


def test_extract_returns_nothing_for_text_without_urls() -> None:
    urls, glued, extracted = extract_urls("這裡完全沒有網址")
    assert (urls, glued, extracted) == ([], 0, 0)


def test_extract_handles_multiple_lines() -> None:
    urls, _, _ = extract_urls(f"{IG}\n{IG_REEL}\n\n{TH}")
    assert len(urls) == 3


# --- identification ----------------------------------------------------------

IDENTIFY_CASES = [
    pytest.param("www.instagram.com", "/p/ABC123/", ("instagram", "ABC123"), id="ig-post"),
    pytest.param("instagram.com", "/reel/ABC123/", ("instagram", "ABC123"), id="ig-reel"),
    pytest.param("instagram.com", "/reels/ABC123", ("instagram", "ABC123"), id="ig-reels"),
    pytest.param("instagram.com", "/tv/ABC123/", ("instagram", "ABC123"), id="ig-tv"),
    # The spelling Instagram hands you when you open a post from a profile.
    # It was refused for a year and the refusal reached a user (2026-09-02):
    # four pasted links, all of this shape, all "not a recognised post URL".
    pytest.param(
        "www.instagram.com", "/demo.user.three/p/ABC123/",
        ("instagram", "ABC123"), id="ig-post-under-a-profile",
    ),
    pytest.param(
        "instagram.com", "/demo.user.three/reel/ABC123/",
        ("instagram", "ABC123"), id="ig-reel-under-a-profile",
    ),
    pytest.param(
        "instagram.com", "/demo.user.three/reels/", None,
        id="ig-profile-reels-tab-is-not-a-post",
    ),
    pytest.param("instagram.com", "/demo_travel_office/", None, id="ig-profile-is-not-a-post"),
    pytest.param("instagram.com", "/", None, id="ig-root-is-not-a-post"),
    pytest.param("www.threads.com", "/@u.name/post/XYZ", ("threads", "XYZ"), id="th-post"),
    pytest.param("threads.net", "/@u/post/XYZ/", ("threads", "XYZ"), id="th-net-host"),
    pytest.param("threads.com", "/share/CODE9/", ("threads", "share:CODE9"), id="th-share"),
    pytest.param("threads.com", "/@someone", None, id="th-profile-is-not-a-post"),
    pytest.param("youtu.be", "/demo-Vid-02", ("youtube", "demo-Vid-02"), id="yt-short-host"),
    pytest.param("youtu.be", "/", None, id="yt-short-host-empty"),
    pytest.param("www.youtube.com", "/shorts/abc", ("youtube", "abc"), id="yt-shorts"),
    pytest.param("www.youtube.com", "/feed/subscriptions", None, id="yt-feed-is-not-a-post"),
    pytest.param("x.com", "/someone/status/1234567", ("x", "1234567"), id="x-status"),
    pytest.param("twitter.com", "/someone/status/9/", ("x", "9"), id="x-legacy-host"),
    pytest.param("x.com", "/someone", None, id="x-profile-is-not-a-post"),
    pytest.param("www.bilibili.com", "/video/BV1xx/", ("bilibili", "BV1xx"), id="bili-video"),
    pytest.param("b23.tv", "/abc123", ("bilibili", "short:abc123"), id="bili-short"),
    pytest.param("b23.tv", "/", None, id="bili-short-empty"),
    pytest.param("bilibili.com", "/anime", None, id="bili-non-video"),
    # O-10: an unknown host is delegated to yt-dlp, not refused.
    pytest.param("example.com", "/", None, id="unknown-host-bare-domain"),
]


@pytest.mark.parametrize("host, path, expected", IDENTIFY_CASES)
def test_identify(host: str, path: str, expected: tuple[str, str] | None) -> None:
    assert identify(host, path, {}) == expected


def test_identify_youtube_watch_needs_the_v_param() -> None:
    assert identify("www.youtube.com", "/watch", {"v": "abc"}) == ("youtube", "abc")
    assert identify("www.youtube.com", "/watch", {}) is None


# --- normalization -----------------------------------------------------------


def test_normalize_strips_tracking_and_keeps_identity() -> None:
    result = normalize(f"{IG}?igsh=ZGVtby1zaGFyZQ")
    assert result is not None
    item, stripped = result
    assert item.platform == "instagram"
    assert item.post_id == "DemoPostA01"
    assert item.canonical_url == IG
    assert stripped == ["igsh"]


def test_normalize_never_mutates_source_url() -> None:
    pasted = f"{IG}?igsh=xx&img_index=3"
    result = normalize(pasted)
    assert result is not None
    assert result[0].source_url == pasted


def test_normalize_preserves_img_index_as_hint_but_not_in_identity() -> None:
    result = normalize(f"{IG}?img_index=3&igsh=xx")
    assert result is not None
    item, _ = result
    assert item.hint_index == 3
    assert "img_index" not in item.canonical_url


def test_normalize_ignores_non_numeric_img_index() -> None:
    result = normalize(f"{IG}?img_index=abc")
    assert result is not None
    assert result[0].hint_index is None


def test_normalize_keeps_meaningful_youtube_v_param() -> None:
    result = normalize("https://www.youtube.com/watch?v=demo-Vid-02&feature=share&t=42")
    assert result is not None
    item, stripped = result
    assert item.canonical_url == "https://www.youtube.com/watch?v=demo-Vid-02"
    assert stripped == ["feature", "t"]


def test_normalize_upgrades_scheme_and_lowercases_host() -> None:
    result = normalize("HTTP://WWW.Instagram.COM/p/DemoPostA01/")
    assert result is not None
    assert result[0].canonical_url == IG


TRAILING_SLASH_CASES = [
    pytest.param("https://www.instagram.com/p/ABC", "https://www.instagram.com/p/ABC/", id="ig-adds"),
    pytest.param("https://www.instagram.com/p/ABC/", "https://www.instagram.com/p/ABC/", id="ig-keeps"),
    pytest.param("https://x.com/u/status/9/", "https://x.com/u/status/9", id="x-drops"),
    pytest.param("https://x.com/u/status/9", "https://x.com/u/status/9", id="x-already-bare"),
]


@pytest.mark.parametrize("raw, expected", TRAILING_SLASH_CASES)
def test_normalize_canonicalizes_trailing_slash(raw: str, expected: str) -> None:
    result = normalize(raw)
    assert result is not None
    assert result[0].canonical_url == expected


def test_normalize_strips_utm_and_nc_prefixed_params() -> None:
    result = normalize(f"{IG}?utm_source=x&utm_medium=y&_nc_sid=z")
    assert result is not None
    assert result[1] == ["_nc_sid", "utm_medium", "utm_source"]


def test_normalize_routes_an_unknown_host_to_generic() -> None:
    """O-10 ruled 2026-08-12: delegate to yt-dlp rather than refuse."""
    result = normalize("https://news.example.com/article/1")
    assert result is not None
    assert result[0].platform == "generic"
    assert result[0].canonical_url == "https://news.example.com/article/1"


def test_a_generic_id_is_marked_provisional() -> None:
    """Like the Threads `share:` case -- probe time rewrites it with the real
    id from yt-dlp. A stable-looking invented id would be a lie."""
    result = normalize("https://news.example.com/article/hello-world")
    assert result is not None
    assert result[0].post_id.startswith("url:")
    assert "hello-world" in result[0].post_id


def test_two_generic_urls_sharing_a_last_segment_stay_distinct() -> None:
    """Without the digest these would merge into one task under INV-1."""
    a = normalize("https://a.example.com/x/watch")
    b = normalize("https://b.example.com/y/watch")
    assert a is not None and b is not None
    assert a[0].post_id != b[0].post_id


def test_the_same_generic_url_yields_the_same_id() -> None:
    """Identity has to be stable or a re-paste creates a second task."""
    first = normalize("https://news.example.com/article/1")
    second = normalize("https://news.example.com/article/1?utm_source=x")
    assert first is not None and second is not None
    assert first[0].post_id == second[0].post_id


def test_a_bare_unknown_domain_is_still_refused() -> None:
    """Far more likely a home page than a post, and handing yt-dlp a site root
    is how one paste turns into a crawl."""
    assert normalize("https://news.example.com/") is None
    assert normalize("https://news.example.com") is None


def test_o10_does_not_relax_the_known_host_guard() -> None:
    """D-2: a known platform's profile page must still be refused, or a paste
    becomes an account-wide crawl."""
    assert normalize("https://www.instagram.com/demo_travel_office/") is None
    assert normalize("https://www.youtube.com/@someone") is None
    assert normalize("https://x.com/someone") is None


def test_the_profile_prefix_is_navigation_not_identity() -> None:
    """`/<user>/p/ABC/` and `/p/ABC/` are ONE post, so they must canonicalize
    to one URL.

    Not for INV-1's sake: identity is `(platform, postId)` and the shortcode
    is the same either way, so the queue merges them with or without this.
    What needs the agreement is `canonicalUrl` -- `runs.key_for` files a run
    under that string, so two spellings would be two source keys for one
    post, and an analysis made from one link would not be found from the
    other.
    """
    from mfp import runs

    long_form, _ = normalize("https://www.instagram.com/demo.user.three/p/DemoPostA01/")
    short_form, _ = normalize(IG)
    assert long_form.post_id == short_form.post_id
    assert long_form.canonical_url == short_form.canonical_url == IG
    # The consequence the docstring names, asserted rather than described.
    assert runs.key_for(long_form.canonical_url) == runs.key_for(short_form.canonical_url)


def test_normalize_rejects_url_without_host() -> None:
    assert normalize("https:///p/ABC/") is None


def test_normalize_rejects_malformed_url() -> None:
    # An invalid IPv6 literal is the standard way to make urlsplit raise.
    assert normalize("https://[not-an-ipv6/p/ABC/") is None


def test_normalize_threads_share_id_is_marked_provisional() -> None:
    result = normalize(TH_SHARE)
    assert result is not None
    assert result[0].post_id == "share:DemoShrA03"


# --- the whole pipeline ------------------------------------------------------


def test_parse_the_full_user_scenario() -> None:
    raw = (
        f"{IG}?igsh=ZGVtbw{IG_REEL}?igsh=NmI3\n"
        f"看這個影片 https://www.instagram.com/p/DemoPostH08/ 很讚\n"
    )
    result = parse(raw)
    assert len(result.items) == 3
    assert result.report.glued == 1
    assert result.report.extracted == 1
    assert result.report.tracking_stripped == ["igsh"]
    assert result.report.duplicates_in_batch == 0
    assert result.report.already_in_queue == 0


def test_parse_dedups_same_post_with_different_tracking_params() -> None:
    result = parse(f"{IG}?igsh=aaa\n{IG}?igsh=bbb\n{IG}?img_index=2")
    assert len(result.items) == 1
    assert result.report.duplicates_in_batch == 2


def test_parse_counts_items_already_in_queue() -> None:
    result = parse(f"{IG}\n{IG_REEL}", known_ids={("instagram", "DemoPostA01")})
    assert [i.post_id for i in result.items] == ["DemoPostB02"]
    assert result.report.already_in_queue == 1
    assert result.report.duplicates_in_batch == 0


def test_parse_known_ids_defaults_to_empty() -> None:
    assert len(parse(IG).items) == 1


def test_parse_reports_unrecognized_verbatim() -> None:
    """After O-10 an unknown *host* is accepted, so the thing that still lands
    in `unrecognized` is a known platform's non-post page (the D-2 guard)."""
    bad = "https://www.instagram.com/some_account/"
    result = parse(f"{IG}\n{bad}")
    assert len(result.items) == 1
    assert result.report.unrecognized == [bad]


def test_parse_accepts_an_unknown_host_as_generic() -> None:
    result = parse(f"{IG}\nhttps://news.example.com/article/1")
    assert [item.platform for item in result.items] == ["instagram", "generic"]
    assert result.report.unrecognized == []


def test_parse_empty_input_returns_empty_result() -> None:
    result = parse("")
    assert result.items == []
    assert result.report.unrecognized == []


def test_parse_text_with_no_urls_never_raises() -> None:
    result = parse("這是一段完全沒有網址的中文文字 🎉")
    assert result.items == []


def test_parse_echoes_back_text_that_contained_no_url() -> None:
    """PSM §5 error paths.

    Returning an empty report here is a silent failure: the GUI's report strip
    renders nothing and the paste box is cleared, so the user's text disappears
    with no account of why.
    """
    raw = "這是一段完全沒有網址的中文文字 🎉"
    assert parse(raw).report.unrecognized == [raw]


def test_whitespace_only_input_is_not_echoed_as_a_failure() -> None:
    """An empty box is not a mistake worth reporting."""
    for blank in ("", "   ", "\n\n\t"):
        assert parse(blank).report.unrecognized == []


def test_a_very_long_no_url_paste_is_truncated_in_the_echo() -> None:
    """Echoing a megabyte back would put it in every SSE frame."""
    raw = "沒有網址" * 500
    echoed = parse(raw).report.unrecognized[0]
    assert len(echoed) <= 501
    assert echoed.endswith("…")


def test_text_with_a_url_does_not_echo_the_whole_input() -> None:
    """The echo is for total failure only, not for surrounding prose."""
    result = parse("看這個 https://www.instagram.com/p/ABC123/ 很讚")
    assert result.report.unrecognized == []
    assert len(result.items) == 1


def test_parse_handles_a_large_paste() -> None:
    # 200 distinct posts pasted at once (PSM §13).
    raw = "\n".join(f"https://www.instagram.com/p/POST{i:04d}/" for i in range(200))
    result = parse(raw)
    assert len(result.items) == 200
    assert result.report.duplicates_in_batch == 0


def test_parse_result_serializes_camel_case() -> None:
    dumped = parse(f"{IG}?img_index=3").model_dump(by_alias=True)
    assert dumped["items"][0]["hintIndex"] == 3
    assert dumped["items"][0]["canonicalUrl"] == IG
    assert dumped["report"]["trackingStripped"] == []
    assert dumped["report"]["duplicatesInBatch"] == 0


def test_parse_is_pure_and_repeatable() -> None:
    raw = f"{IG}?igsh=xx\n{TH}"
    assert parse(raw).model_dump() == parse(raw).model_dump()


def test_parse_result_is_the_declared_type() -> None:
    assert isinstance(parse(IG), ParseResult)


# --- blocked platforms -------------------------------------------------------
#
# The block is supplied by the caller, never computed here: deciding it needs
# yt-dlp's version, and reading that would cost this module the purity its
# docstring promises. These tests therefore also pin that the signature stays
# an argument rather than an import.

YT = "https://www.youtube.com/watch?v=demoVideo01"
BLOCK = {"youtube": "ytdlp_below_minimum"}


def test_nothing_is_blocked_by_default() -> None:
    """The common case, and the one that must not regress: with no block
    supplied, a YouTube link is an ordinary item."""
    result = parse(YT)

    assert result.report.blocked == []
    assert [item.platform for item in result.items] == ["youtube"]


def test_a_blocked_platform_is_reported_and_dropped() -> None:
    result = parse(YT, blocked_platforms=BLOCK)

    assert result.items == []
    assert len(result.report.blocked) == 1
    entry = result.report.blocked[0]
    assert entry.platform == "youtube"
    assert entry.reason == "ytdlp_below_minimum"
    # The user's own input back, not our canonicalization of it.
    assert entry.url == YT


def test_the_rest_of_the_paste_still_goes_through() -> None:
    """The reason this is a filter and not a refusal: eleven good links in a
    batch of twelve are still eleven downloads."""
    result = parse(f"{IG}\n{YT}\n{TH}", blocked_platforms=BLOCK)

    assert [item.platform for item in result.items] == ["instagram", "threads"]
    assert [entry.platform for entry in result.report.blocked] == ["youtube"]


def test_a_blocked_link_is_not_also_called_unrecognized() -> None:
    """The two mean opposite things. `unrecognized` is "we do not know what
    this is"; blocked is "we know exactly what it is and cannot fetch it"."""
    result = parse(YT, blocked_platforms=BLOCK)

    assert result.report.unrecognized == []


def test_the_same_blocked_link_twice_is_reported_once() -> None:
    result = parse(f"{YT}\n{YT}", blocked_platforms=BLOCK)

    assert len(result.report.blocked) == 1
    assert result.report.duplicates_in_batch == 1


def test_blocking_one_platform_does_not_block_another() -> None:
    result = parse(f"{YT}\n{IG}", blocked_platforms={"instagram": "ytdlp_unusable"})

    assert [item.platform for item in result.items] == ["youtube"]
    assert [entry.platform for entry in result.report.blocked] == ["instagram"]


def test_blocked_serializes_camel_case() -> None:
    dumped = parse(YT, blocked_platforms=BLOCK).model_dump(by_alias=True)

    assert dumped["report"]["blocked"] == [
        {"platform": "youtube", "reason": "ytdlp_below_minimum", "url": YT}
    ]


def test_parse_stays_pure_with_a_block_supplied() -> None:
    raw = f"{IG}\n{YT}"
    assert (
        parse(raw, blocked_platforms=BLOCK).model_dump()
        == parse(raw, blocked_platforms=BLOCK).model_dump()
    )
