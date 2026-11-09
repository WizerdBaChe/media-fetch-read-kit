"""Tests for `mfp.adapters.instagram.extract` (PSM §5.4, M3).

The fixtures here are synthetic, built to the field names and value shapes
recorded by spike-01 and spike-02 -- including the DASH `<Representation>`
attributes measured verbatim in spike-02 §2. That is a deliberate boundary:
the *algorithm* is specified from observation, but nothing here proves the
algorithm matches a live page today. That proof needs real captured
fixtures, which is M2's remaining half (`mfp capture`).

Every trap in §5.4 gets a test that FAILS if the guard is removed, because
three of the four traps produce silently wrong output rather than an error.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from mfp.errors import NoMediaInPost, UpstreamStructureChange
from mfp.adapters.instagram.extract import (
    author_chain,
    build_item,
    canonical_post_code,
    classify_image_candidates,
    dash_variants,
    expires_at_from_url,
    extract_items,
    extract_items_or_raise,
    extract_post,
    find_media_nodes,
    locate_post_node,
    outbound_links,
    post_metadata,
    unshim_link,
    height_from_tag,
    image_variants,
    is_signed_media_url,
    iter_script_payloads,
    original_size_from_crop,
    parse_stp,
    progressive_video_variants,
    quality_tag,
    reply_counts,
    unescape_script_json,
)

CDN = "https://scontent-lax3-1.cdninstagram.com"

#: A real-shaped signature pair. `oe` is hex unix seconds (spike-02 §7).
OE = "6A7D6456"  # 2026-08-13T06:29:42+00:00
SIG = f"oh=00_AYA&oe={OE}&_nc_cat=110"


def signed(path: str, extra: str = "") -> str:
    return f"{CDN}/{path}?{SIG}{extra}"


def script(payload: object) -> str:
    """Wrap a payload the way the page does: escaped slashes inside a tag."""
    return f"<script type=\"application/json\">{json.dumps(payload).replace('/', chr(92) + '/')}</script>"


def image_node(count: int = 2, **extra) -> dict:
    return {
        "media_type": 1,
        "image_versions2": {
            "candidates": [
                {"url": signed(f"img{i}.heic"), "width": 1440 - i * 400, "height": 1800 - i * 500}
                for i in range(count)
            ]
        },
        **extra,
    }


def video_node(**extra) -> dict:
    return {
        "media_type": 2,
        "video_versions": [
            {"url": signed("v720.mp4"), "width": 720, "height": 1280, "type": 101},
            {"url": signed("v480.mp4"), "width": 480, "height": 854, "type": 102},
        ],
        **extra,
    }


# --- TRAP-1: unescape before anything ----------------------------------------


class TestUnescape:
    def test_restores_escaped_slashes(self) -> None:
        assert unescape_script_json(r"https:\/\/x.com\/a") == "https://x.com/a"

    def test_a_payload_is_unreadable_without_it(self) -> None:
        """The failure mode is zero matches, which reads as 'the page
        changed' and sends the reader off to rewrite the extractor."""
        html = script(image_node())
        assert r"\/" in html
        assert extract_items(html), "escaped payload must still parse"


# --- TRAP-4: the signature predicate -----------------------------------------


class TestSignaturePredicate:
    def test_accepts_a_url_carrying_both_oh_and_oe(self) -> None:
        assert is_signed_media_url(signed("a.jpg"))

    @pytest.mark.parametrize(
        "query",
        [
            "oh=00_AYA",  # oe missing
            f"oe={OE}",  # oh missing
            "_nc_cat=110",  # neither
        ],
    )
    def test_rejects_a_url_missing_either_half(self, query: str) -> None:
        assert not is_signed_media_url(f"{CDN}/a.jpg?{query}")

    def test_rejects_the_entity_mangled_copy(self) -> None:
        """THE trap. `amp;oh=` looks like a perfectly normal URL and fails
        only at download time with 403 Bad URL hash. Measured: one carousel
        page yielded 149 regex-found image URLs, most of them this."""
        mangled = f"{CDN}/a.jpg?_nc_cat=110&amp;oh=00_AYA&amp;oe={OE}"
        assert not is_signed_media_url(mangled)

    def test_rejects_site_ui_assets(self) -> None:
        """TRAP-3: static.cdninstagram.com serves Instagram's own chrome."""
        assert not is_signed_media_url(f"https://static.cdninstagram.com/x.png?{SIG}")

    @pytest.mark.parametrize("value", [None, 42, "", "not a url", "ftp://x/a.jpg?" + SIG])
    def test_rejects_anything_that_is_not_an_http_url(self, value) -> None:
        assert not is_signed_media_url(value)

    def test_an_unsigned_candidate_never_reaches_variants(self) -> None:
        """Dropping it is correct: writing it to the manifest hands the user
        a 0-byte file hours later with nothing on screen to explain it."""
        node = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [
                    {"url": signed("good.jpg"), "width": 1440, "height": 1800},
                    {"url": f"{CDN}/bad.jpg?_nc_cat=110", "width": 1440, "height": 1800},
                ]
            },
        }
        variants = image_variants(node)
        assert [v.url for v in variants] == [signed("good.jpg")]


# --- §5.7 expiry --------------------------------------------------------------


class TestExpiry:
    def test_decodes_oe_as_hex_unix_seconds(self) -> None:
        result = expires_at_from_url(signed("a.jpg"))
        assert result == datetime.fromtimestamp(int(OE, 16), timezone.utc).isoformat()

    def test_every_variant_carries_it(self) -> None:
        for variant in image_variants(image_node()):
            assert variant.expires_at is not None

    @pytest.mark.parametrize(
        "url", [f"{CDN}/a.jpg?oh=x", f"{CDN}/a.jpg?oh=x&oe=zzzz", f"{CDN}/a.jpg?oh=x&oe="]
    )
    def test_an_undecodable_oe_records_nothing_rather_than_a_wrong_time(self, url) -> None:
        """A bogus expiry would make `fetch` refuse links that are fine."""
        assert expires_at_from_url(url) is None

    def test_an_absurd_timestamp_does_not_crash(self) -> None:
        assert expires_at_from_url(f"{CDN}/a.jpg?oh=x&oe=FFFFFFFFFFFFFFFF") is None


# --- §5.4 step 6: quality labels ---------------------------------------------


class TestQualityTag:
    def test_decodes_the_efg_parameter(self) -> None:
        import base64

        tag = "CLIPS.C3.720.dash_baseline_1_v1"
        efg = base64.b64encode(json.dumps({"vencode_tag": tag}).encode()).decode().rstrip("=")
        assert quality_tag(f"{CDN}/a.mp4?{SIG}&efg={efg}") == tag

    def test_a_missing_or_broken_efg_is_not_an_error(self) -> None:
        """It is a labelling aid. A missing label must never stop a
        downloadable variant from being offered."""
        assert quality_tag(signed("a.mp4")) is None
        assert quality_tag(f"{CDN}/a.mp4?{SIG}&efg=!!!notbase64") is None

    @pytest.mark.parametrize(
        ("tag", "expected"),
        [
            ("CLIPS.C3.720.dash_baseline_1_v1", 720),
            ("CAROUSEL_ITEM.xpids.1440.sdr.regular_photo.C3", 1440),
            ("NO.DIGITS.HERE", None),
            (None, None),
        ],
    )
    def test_reads_the_resolution_out_of_the_tag(self, tag, expected) -> None:
        assert height_from_tag(tag) == expected


# --- §5.4 step 6b: the `stp` transform tokens (M0, D-93) ----------------------

#: The venncode tag the real carousel carries at ITEM level. Shared by all
#: thirteen candidates, and `1122` is the original's WIDTH -- which is what
#: made using it as a per-variant height produce one rung for the whole menu.
CAROUSEL_TAG = "CAROUSEL_ITEM.xpids.1122.sdr.regular_photo.C3"

#: The thirteen `stp` values measured on one carousel item, 2026-08-25, in
#: the order the payload lists them (`docs/spike-05-image-ladder.md`).
MEASURED_STP: tuple[str, ...] = (
    "dst-jpg_e35_tt6",
    "dst-jpg_e35_p720x720_tt6",
    "dst-jpg_e35_p640x640_sh2.08_tt6",
    "dst-jpg_e35_p480x480_tt6",
    "dst-jpg_e35_p320x320_tt6",
    "dst-jpg_e35_p240x240_tt6",
    "c0.140.1122.1122a_dst-jpg_e35_s1080x1080_tt6",
    "c0.140.1122.1122a_dst-jpg_e35_s750x750_sh2.08_tt6",
    "c0.140.1122.1122a_dst-jpg_e35_s640x640_sh2.08_tt6",
    "c0.140.1122.1122a_dst-jpg_e35_s480x480_tt6",
    "c0.140.1122.1122a_dst-jpg_e35_s320x320_tt6",
    "c0.140.1122.1122a_dst-jpg_e35_s240x240_tt6",
    "c0.140.1122.1122a_dst-jpg_e35_s150x150_tt6",
)

#: What downloading all thirteen actually reported, same order. This is the
#: positive control: the static parser has to reproduce a measurement.
MEASURED_SIZES: tuple[tuple[int, int], ...] = (
    (1122, 1402),
    (720, 900),
    (640, 800),
    (480, 600),
    (320, 400),
    (240, 300),
    (1080, 1080),
    (750, 750),
    (640, 640),
    (480, 480),
    (320, 320),
    (240, 240),
    (150, 150),
)


def efg_for(tag: str) -> str:
    import base64

    return base64.b64encode(json.dumps({"vencode_tag": tag}).encode()).decode().rstrip("=")


def ig_photo_candidate(stp: str, *, tag: str = CAROUSEL_TAG) -> dict:
    """The measured Instagram photo shape: `url` ONLY, no dimension fields."""
    return {"url": signed("photo.heic", extra=f"&stp={stp}&efg={efg_for(tag)}")}


def ig_photo_node(stps: tuple[str, ...] = MEASURED_STP) -> dict:
    return {
        "media_type": 1,
        "image_versions2": {"candidates": [ig_photo_candidate(s) for s in stps]},
    }


class TestStpTransform:
    def test_reads_the_square_token(self) -> None:
        stp = parse_stp(signed("a.heic", extra="&stp=c0.140.1122.1122a_dst-jpg_e35_s750x750_tt6"))
        assert stp is not None
        assert stp.kind == "square"
        assert stp.box == (750, 750)
        assert stp.crop == (0, 140, 1122, 1122)

    def test_a_url_with_no_resize_token_is_the_original(self) -> None:
        stp = parse_stp(signed("a.heic", extra="&stp=dst-jpg_e35_tt6"))
        assert stp is not None
        assert stp.kind == "original"
        assert stp.box is None

    def test_no_stp_parameter_at_all_is_not_an_error(self) -> None:
        """Threads and Reel covers carry real width/height instead."""
        assert parse_stp(signed("a.heic")) is None

    def test_a_square_box_is_still_aspect_when_the_letter_says_p(self) -> None:
        """THE regression case for the classifier.

        `p720x720` is a square box that yields a 720x900 image. A classifier
        keyed on `width == height` passes every other test in this file and
        fails only this one -- and in production it would mark every
        aspect-preserving rung as a crop, so the exclusion below would throw
        away the entire usable ladder and leave only square crops.
        """
        stp = parse_stp(signed("a.heic", extra="&stp=dst-jpg_e35_p720x720_tt6"))
        assert stp is not None
        assert stp.box == (720, 720)
        assert stp.kind == "aspect"

    def test_the_sharpening_token_is_not_mistaken_for_a_size(self) -> None:
        """`sh2.08` starts with `s` and sits in the same underscore list."""
        stp = parse_stp(signed("a.heic", extra="&stp=dst-jpg_e35_sh2.08_tt6"))
        assert stp is not None
        assert stp.kind == "original"

    @pytest.mark.parametrize(
        ("crop", "expected"),
        [
            ((0, 140, 1122, 1122), (1122, 1402)),
            ((0, 0, 800, 800), (800, 800)),
            # Not full-width: the crop says nothing about the original's width.
            ((30, 140, 1122, 1122), None),
            (None, None),
        ],
    )
    def test_original_size_from_crop(self, crop, expected) -> None:
        assert original_size_from_crop(crop) == expected


class TestImageSizesComeFromTheCandidate:
    def test_every_measured_rendition_is_reproduced_without_a_request(self) -> None:
        """The positive control: parse what downloading actually reported.

        Thirteen rows, thirteen sizes, zero network. If this drifts, the
        token grammar moved and `brief`'s ranged-GET fallback is what should
        be carrying the load -- not a quietly wrong number.
        """
        classified = classify_image_candidates(ig_photo_node())
        kept = {(v.width, v.height) for v in classified.renditions}
        aspect_rows = set(MEASURED_SIZES[:6])
        assert kept == aspect_rows
        assert classified.square_crops_dropped == 7

    def test_a_variant_never_takes_its_height_from_the_item_tag(self) -> None:
        """The original defect, as a regression case.

        The tag says 1122 and is identical on all thirteen candidates. Before
        the fix every variant reported height=1122, the sort key tied, and
        `policy.choose` fell to list position zero -- so `--policy smallest`
        returned the same file as `best` on every Instagram photo post.

        The shape here is deliberately one the `stp` path CANNOT resolve (a
        non-square box, no sibling crop token), because that is the only way
        to observe the tag itself. Asserting the ladder instead would pass
        with the tag fallback still wired in, merely shadowed by `stp` --
        which is a gate that cannot see the property it is trusted for
        (P-38): break the parser later and the defect returns silently.
        """
        node = ig_photo_node(stps=("dst-jpg_e35_p640x480_tt6",))
        assert quality_tag(node["image_versions2"]["candidates"][0]["url"]) == CAROUSEL_TAG
        assert height_from_tag(CAROUSEL_TAG) == 1122  # the number is right there
        assert [(v.width, v.height) for v in image_variants(node)] == [(None, None)]

    def test_the_whole_ladder_is_ordered_and_real(self) -> None:
        variants = image_variants(ig_photo_node())
        assert sorted(v.height for v in variants) == [300, 400, 600, 800, 900, 1402]

    def test_the_policy_engine_can_see_more_than_one_rung(self) -> None:
        """The property that separates broken from fixed.

        Deliberately NOT "1122 is gone": after the fix 1122 is a CORRECT rung,
        because the original really is 1122x1402. The defect was that the menu
        collapsed to ONE entry, so the count is what the test asserts.
        """
        variants = image_variants(ig_photo_node())
        assert len({(v.width, v.height) for v in variants}) == 6

    def test_an_aspect_rung_uses_the_originals_ratio(self) -> None:
        variants = image_variants(ig_photo_node())
        by_width = {v.width: v.height for v in variants}
        assert by_width[720] == 900  # not 720: the box is square, the image is not
        assert by_width[640] == 800
        assert by_width[240] == 300

    def test_an_aspect_rung_with_no_known_original_reports_unknown(self) -> None:
        """No sibling carries a crop box, so the ratio is unknown.

        `None` rather than a guess -- this is exactly the row `brief`'s
        ranged-GET fallback exists to resolve.
        """
        node = ig_photo_node(stps=MEASURED_STP[:6])
        variants = image_variants(node)
        aspect = [v for v in variants if v.url and v.width != 1122]
        assert all(v.width is None and v.height is None for v in aspect[1:])

    def test_a_non_square_p_box_reports_unknown(self) -> None:
        """The short-edge identity is only proven for a square box."""
        node = ig_photo_node(stps=("c0.140.1122.1122a_dst-jpg_e35_s150x150_tt6", "dst-jpg_e35_p640x480_tt6"))
        variants = image_variants(node)
        assert [(v.width, v.height) for v in variants] == [(None, None)]

    def test_a_candidate_with_no_stp_and_no_fields_reports_unknown(self) -> None:
        node = {"media_type": 1, "image_versions2": {"candidates": [{"url": signed("a.heic")}]}}
        variants = image_variants(node)
        assert [(v.width, v.height) for v in variants] == [(None, None)]

    def test_a_declared_row_without_stp_is_not_taken_for_the_original(self) -> None:
        """Review finding, 2026-08-25. `stp` absent is not "this is the whole
        picture" -- it is "no transform was recorded".

        A payload mixing a declared thumbnail with `stp`-only aspect rows
        would otherwise scale every rung off a 150x100 ratio and report
        `p640x640` as 960x640. That is a confident WRONG number, and M1's
        ranged-GET fallback only repairs sizes that are None, so nothing
        downstream would have caught it.
        """
        node = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [
                    {"url": signed("thumb.heic"), "width": 150, "height": 100},
                    ig_photo_candidate("dst-jpg_e35_p640x640_tt6"),
                ]
            },
        }
        sizes = [(v.width, v.height) for v in image_variants(node)]
        assert (960, 640) not in sizes
        assert sizes == [(150, 100), (None, None)]

    def test_a_row_that_says_it_is_the_original_may_declare_the_ratio(self) -> None:
        """The safe half of the same rule: `stp` present and saying
        `original` IS a claim, so its declared size can scale the rungs."""
        node = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [
                    {
                        "url": signed("full.heic", extra="&stp=dst-jpg_e35_tt6"),
                        "width": 1122,
                        "height": 1402,
                    },
                    ig_photo_candidate("dst-jpg_e35_p720x720_tt6"),
                ]
            },
        }
        assert [(v.width, v.height) for v in image_variants(node)] == [
            (1122, 1402),
            (720, 900),
        ]

    def test_crop_boxes_that_disagree_report_unknown(self) -> None:
        """Review finding. Two siblings implying different originals cannot
        both be right, and picking the first is picking arbitrarily."""
        node = ig_photo_node(
            stps=(
                "c0.140.1122.1122a_dst-jpg_e35_s1080x1080_tt6",
                "c0.40.1122.1122a_dst-jpg_e35_s750x750_tt6",
                "dst-jpg_e35_p720x720_tt6",
            )
        )
        assert [(v.width, v.height) for v in image_variants(node)] == [(None, None)]

    def test_a_resize_token_this_grammar_cannot_read_is_not_the_original(self) -> None:
        """Review finding. `original` means "no resize"; an unreadable resize
        token is a different thing and must not borrow the original's size."""
        node = ig_photo_node(
            stps=(
                "c0.140.1122.1122a_dst-jpg_e35_s1080x1080_tt6",
                "dst-jpg_e35_p720x720sh2.08",  # no separator: grammar moved
            )
        )
        assert parse_stp(
            signed("a.heic", extra="&stp=dst-jpg_e35_p720x720sh2.08")
        ).kind == "unknown"
        assert [(v.width, v.height) for v in image_variants(node)] == [(None, None)]

    def test_declared_fields_win_over_the_tokens(self) -> None:
        """Threads and Reel covers carry real dimensions; trust them."""
        node = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [
                    {
                        "url": signed("a.heic", extra="&stp=dst-jpg_e35_p720x720_tt6"),
                        "width": 540,
                        "height": 960,
                    }
                ]
            },
        }
        assert [(v.width, v.height) for v in image_variants(node)] == [(540, 960)]


class TestSquareCropsAreNotRenditions:
    def test_crops_are_excluded_when_an_aspect_candidate_exists(self) -> None:
        classified = classify_image_candidates(ig_photo_node())
        assert len(classified.renditions) == 6
        assert classified.square_crops_dropped == 7
        assert all(v.width != v.height for v in classified.renditions)

    def test_a_square_only_item_keeps_its_squares(self) -> None:
        """A square original's square rendition is the whole picture."""
        classified = classify_image_candidates(ig_photo_node(stps=MEASURED_STP[6:]))
        assert len(classified.renditions) == 7
        assert classified.square_crops_dropped == 0

    def test_a_declared_square_with_no_token_is_judged_by_geometry(self) -> None:
        """Threads serves both ladders too, without `stp` to say so."""
        node = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [
                    {"url": signed("tall.heic"), "width": 640, "height": 1136},
                    {"url": signed("sq.heic"), "width": 640, "height": 640},
                ]
            },
        }
        classified = classify_image_candidates(node)
        assert [(v.width, v.height) for v in classified.renditions] == [(640, 1136)]
        assert classified.square_crops_dropped == 1

    def test_the_exclusion_is_counted_on_the_manifest_not_silent(self) -> None:
        post = extract_post(script({"items": [ig_photo_node()]}))
        assert [(e.reason, e.count) for e in post.excluded] == [
            ("square_crop_not_rendition", 7)
        ]

    def test_nothing_is_excluded_when_nothing_was_dropped(self) -> None:
        post = extract_post(script({"items": [image_node()]}))
        assert post.excluded == []

    def test_video_variants_still_use_the_tag_fallback(self) -> None:
        """The tag is per-representation there, and the fields are usually
        absent -- removing it from the video path would lose real rungs."""
        node = {
            "media_type": 2,
            "video_versions": [
                {"url": signed("v.mp4", extra=f"&efg={efg_for('CLIPS.C3.720.dash_baseline_1_v1')}")}
            ],
        }
        assert [v.height for v in progressive_video_variants(node)] == [720]


# --- §5.4 step 3: node location by key presence ------------------------------


class TestNodeLocation:
    def test_finds_a_single_image_post(self) -> None:
        assert len(find_media_nodes({"items": [image_node()]})) == 1

    def test_finds_a_single_video_post(self) -> None:
        assert len(find_media_nodes({"data": {"xdt": video_node()}})) == 1

    def test_a_carousel_returns_every_child(self) -> None:
        payload = {"data": {"media": {"carousel_media": [image_node() for _ in range(13)]}}}
        assert len(find_media_nodes(payload)) == 13

    def test_the_carousel_wins_over_the_containers_own_keys(self) -> None:
        """A carousel container also carries the first child's keys at the
        top level on some payload shapes. Checking video_versions first
        would turn a 13-item post into a 1-item post."""
        container = {
            "media_type": 8,
            "carousel_media": [image_node() for _ in range(13)],
            "image_versions2": {"candidates": [{"url": signed("cover.jpg")}]},
        }
        assert len(find_media_nodes({"root": container})) == 13

    def test_location_does_not_depend_on_nesting_depth(self) -> None:
        """The payload's shape has moved before and will again; the field
        names are the stable part."""
        deep = {"a": {"b": {"c": [{"d": {"e": video_node()}}]}}}
        assert len(find_media_nodes(deep)) == 1

    def test_an_unrelated_payload_yields_nothing(self) -> None:
        assert find_media_nodes({"config": {"csrf": "x"}}) == []


# --- §5.4 step 4: item building ----------------------------------------------


class TestBuildItem:
    def test_an_image_post_yields_ordered_variants(self) -> None:
        item = build_item(image_node(count=3), 0)
        assert item is not None
        assert item.kind == "image"
        assert len(item.variants) == 3
        assert item.variants[0].width == 1440

    def test_a_video_post_yields_progressive_variants_with_audio(self) -> None:
        item = build_item(video_node(), 0)
        assert item is not None
        assert item.kind == "video"
        assert all(v.has_audio and not v.needs_mux for v in item.variants)

    def test_the_kind_never_comes_from_the_file_extension(self) -> None:
        """TRAP-2: images are served as `....heic?stp=dst-jpg_e35_tt6` — a
        .heic URL delivering JPEG bytes."""
        item = build_item(image_node(), 0)
        assert item is not None
        assert item.kind == "image"
        assert item.variants[0].url.endswith(".heic?" + SIG)
        assert item.variants[0].ext == "jpg"

    def test_alt_text_is_carried_when_present(self) -> None:
        item = build_item(image_node(accessibility_caption="a cat"), 0)
        assert item is not None and item.alt_text == "a cat"

    def test_a_node_whose_urls_were_all_dropped_yields_no_item(self) -> None:
        """An item with no variants is a row the user can select and cannot
        download."""
        node = {"media_type": 1, "image_versions2": {"candidates": [{"url": f"{CDN}/x.jpg"}]}}
        assert build_item(node, 0) is None

    def test_carousel_index_follows_position(self) -> None:
        html = script({"m": {"carousel_media": [image_node(), video_node(), image_node()]}})
        items = extract_items(html)
        assert [i.index for i in items] == [0, 1, 2]
        assert [i.kind for i in items] == ["image", "video", "image"]


# --- spike-02 §2: DASH is where 1080p lives ----------------------------------


DASH_MANIFEST = f"""<MPD>
  <Period><AdaptationSet>
    <Representation id="854106290973489v" mimeType="video/mp4" codecs="vp09.00.21.08.00.01.01.01.00"
        width="360" height="640" bandwidth="257825"><BaseURL>{signed("d360.mp4")}</BaseURL></Representation>
    <Representation id="854106290973822v" mimeType="video/mp4" codecs="vp09"
        width="540" height="960" bandwidth="646381"><BaseURL>{signed("d540.mp4")}</BaseURL></Representation>
    <Representation id="854106290973156v" mimeType="video/mp4" codecs="vp09"
        width="720" height="1280" bandwidth="1111616"><BaseURL>{signed("d720.mp4")}</BaseURL></Representation>
    <Representation id="854106290973823v" mimeType="video/mp4" codecs="vp09"
        width="1080" height="1920" bandwidth="1498296"><BaseURL>{signed("d1080.mp4")}</BaseURL></Representation>
    <Representation id="854106290973854a" mimeType="audio/mp4" codecs="mp4a.40.2"
        bandwidth="73755"><BaseURL>{signed("a.m4a")}</BaseURL></Representation>
  </AdaptationSet></Period>
</MPD>"""


class TestDash:
    def test_expands_every_video_representation(self) -> None:
        variants = dash_variants(DASH_MANIFEST)
        assert [v.height for v in variants] == [640, 960, 1280, 1920]

    def test_carries_the_bandwidth_as_bitrate(self) -> None:
        assert dash_variants(DASH_MANIFEST)[3].bitrate == 1498296

    def test_audio_only_tracks_are_not_offered_as_variants(self) -> None:
        assert all(v.ext == "mp4" and v.has_audio is False for v in dash_variants(DASH_MANIFEST))
        assert len(dash_variants(DASH_MANIFEST)) == 4

    def test_every_dash_variant_needs_muxing(self) -> None:
        """The tracks are separate, which is what makes ffmpeg a hard
        dependency of `best` rather than an optional extra (§14.1)."""
        assert all(v.needs_mux for v in dash_variants(DASH_MANIFEST))

    def test_this_is_the_only_place_1080p_exists(self) -> None:
        """Measured (spike-02 §2): progressive tops out at 720p while DASH
        carries 1080p. A `best` policy reading only `video_versions` hands
        over 720p while claiming it is the best available."""
        node = video_node(video_dash_manifest=DASH_MANIFEST)
        progressive_max = max(v.height or 0 for v in progressive_video_variants(node))
        item = build_item(node, 0)
        assert item is not None
        assert progressive_max == 1280
        assert max(v.height or 0 for v in item.variants) == 1920

    def test_an_unsigned_base_url_is_dropped_like_any_other(self) -> None:
        manifest = f'<Representation mimeType="video/mp4" width="1080" height="1920">' \
                   f"<BaseURL>{CDN}/nosig.mp4</BaseURL></Representation>"
        assert dash_variants(manifest) == []

    def test_a_representation_without_a_base_url_is_skipped(self) -> None:
        manifest = '<Representation mimeType="video/mp4" width="1080"></Representation>'
        assert dash_variants(manifest) == []

    def test_no_manifest_is_not_an_error(self) -> None:
        assert dash_variants(None) == []
        assert dash_variants("") == []


# --- end to end over page HTML -----------------------------------------------


class TestExtractItems:
    def test_reads_a_carousel_out_of_a_page(self) -> None:
        html = f"<html><head>{script({'x': 1})}</head><body>" \
               f"{script({'d': {'carousel_media': [image_node() for _ in range(13)]}})}</body></html>"
        assert len(extract_items(html)) == 13

    def test_ignores_ordinary_javascript(self) -> None:
        html = f"<script>window.x = 1;</script>{script({'d': video_node()})}"
        assert len(extract_items(html)) == 1

    def test_a_page_with_no_media_yields_nothing(self) -> None:
        assert extract_items("<html><script>{\"a\":1}</script></html>") == []

    def test_raises_upstream_structure_change_rather_than_returning_empty(self) -> None:
        """§5.4 step 9. Reporting 'no media' would send the user hunting for
        a problem with their link."""
        with pytest.raises(UpstreamStructureChange) as excinfo:
            extract_items_or_raise("<html><script>{}</script></html>", shortcode="DemoPostA01")
        assert "DemoPostA01" in str(excinfo.value)

    def test_does_not_raise_when_media_was_found(self) -> None:
        html = script({"d": video_node()})
        assert len(extract_items_or_raise(html, shortcode="X")) == 1

    def test_a_page_of_only_mangled_urls_raises_rather_than_looking_empty(self) -> None:
        """The two failure modes are indistinguishable from the outside, so
        the message names both."""
        node = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [{"url": f"{CDN}/a.jpg?_nc_cat=1&amp;oh=x&amp;oe={OE}"}]
            },
        }
        with pytest.raises(UpstreamStructureChange, match="TRAP-4"):
            extract_items_or_raise(script({"d": node}), shortcode="X")

    def test_malformed_script_json_is_skipped_not_fatal(self) -> None:
        html = f"<script>{{not json at all</script>{script({'d': video_node()})}"
        assert len(extract_items(html)) == 1

    def test_empty_scripts_are_skipped(self) -> None:
        assert extract_items("<script></script><script>   </script>") == []


class TestScriptPayloads:
    def test_yields_each_json_script(self) -> None:
        html = script({"a": 1}) + script({"b": 2})
        assert list(iter_script_payloads(html)) == [{"a": 1}, {"b": 2}]

    def test_finds_json_embedded_among_other_statements(self) -> None:
        html = '<script>requireLazy(["x"], function(){return {"video_versions":[]}})</script>'
        payloads = list(iter_script_payloads(html))
        assert any("video_versions" in json.dumps(p) for p in payloads)


# --- malformed payloads must be skipped, never crash -------------------------


class TestRobustness:
    def test_a_brace_inside_a_string_does_not_move_the_depth_counter(self) -> None:
        """Without string awareness, any payload containing `"a}b"` slices in
        the wrong place and fails to parse -- which then reads as a structure
        change rather than a bug in the slicer."""
        from mfp.adapters.instagram.extract import balanced_object_slices

        text = 'x = {"caption": "a } b { c", "n": 1};'
        assert json.loads(next(iter(balanced_object_slices(text)))) == {
            "caption": "a } b { c",
            "n": 1,
        }

    def test_an_escaped_quote_inside_a_string_is_handled(self) -> None:
        from mfp.adapters.instagram.extract import balanced_object_slices

        text = r'f({"caption": "she said \"hi\" }", "n": 2})'
        assert json.loads(next(iter(balanced_object_slices(text))))["n"] == 2

    def test_the_candidate_scan_is_bounded(self) -> None:
        """A multi-megabyte page must not turn this quadratic."""
        from mfp.adapters.instagram.extract import balanced_object_slices

        text = "{" * 200
        assert len(list(balanced_object_slices(text, limit=5))) == 0

    def test_a_never_closed_brace_yields_nothing(self) -> None:
        from mfp.adapters.instagram.extract import balanced_object_slices

        assert list(balanced_object_slices('{"a": 1')) == []

    def test_non_dict_candidates_are_skipped(self) -> None:
        node = {
            "media_type": 1,
            "image_versions2": {"candidates": ["not a dict", None, {"url": signed("ok.jpg")}]},
        }
        assert [v.url for v in image_variants(node)] == [signed("ok.jpg")]

    def test_non_dict_video_versions_are_skipped(self) -> None:
        node = {"media_type": 2, "video_versions": ["nope", {"url": signed("ok.mp4")}]}
        assert [v.url for v in progressive_video_variants(node)] == [signed("ok.mp4")]

    def test_a_non_string_alt_text_is_dropped_rather_than_coerced(self) -> None:
        item = build_item(image_node(accessibility_caption={"weird": True}), 0)
        assert item is not None and item.alt_text is None

    def test_a_node_without_media_type_falls_back_to_key_presence(self) -> None:
        """TRAP-2 forbids the extension; key presence is the remaining signal."""
        video = {"video_versions": [{"url": signed("a.mp4")}]}
        image = {"image_versions2": {"candidates": [{"url": signed("a.heic")}]}}
        assert build_item(video, 0).kind == "video"      # type: ignore[union-attr]
        assert build_item(image, 0).kind == "image"      # type: ignore[union-attr]

    def test_a_carousel_with_no_usable_children_is_not_an_item_list(self) -> None:
        payload = {"m": {"carousel_media": [{"media_type": 1}, {"media_type": 2}]}}
        assert extract_items(script(payload)) == []

    def test_non_dict_carousel_children_are_skipped(self) -> None:
        payload = {"m": {"carousel_media": ["junk", image_node()]}}
        assert len(extract_items(script(payload))) == 1

    def test_a_webm_representation_keeps_its_own_extension(self) -> None:
        manifest = (
            f'<Representation mimeType="video/webm" width="1080" height="1920">'
            f"<BaseURL>{signed('a.webm')}</BaseURL></Representation>"
        )
        assert dash_variants(manifest)[0].ext == "webm"


# --- DASH addressing modes (Q6, measured against a live third-party MPD) -----

#: Trimmed verbatim from https://dash.akamaized.net/akamai/bbb_30fps/bbb_30fps.mpd
#: (fetched 2026-08-16). Two properties of it broke the first parser, and
#: neither could have shown up against a hand-built fixture, because a
#: hand-built fixture encodes the same assumptions as the parser:
#:   1. every <Representation> is SELF-CLOSING
#:   2. mimeType lives on the <AdaptationSet>, not the representation
AKAMAI_MPD = """<?xml version="1.0" encoding="utf-8"?>
<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" profiles="urn:mpeg:dash:profile:isoff-live:2011" type="static">
  <Period>
    <AdaptationSet mimeType="video/mp4" contentType="video" subsegmentAlignment="true" par="16:9">
      <SegmentTemplate duration="120" timescale="30"
          media="$RepresentationID$/$RepresentationID$_$Number$.m4v" startNumber="1"
          initialization="$RepresentationID$/$RepresentationID$_0.m4v"/>
      <Representation id="bbb_30fps_1024x576_2500k" codecs="avc1.64001f" bandwidth="3134488" width="1024" height="576"/>
      <Representation id="bbb_30fps_1920x1080_8000k" codecs="avc1.640028" bandwidth="9914554" width="1920" height="1080"/>
      <Representation id="bbb_30fps_3840x2160_12000k" codecs="avc1.640033" bandwidth="14931538" width="3840" height="2160"/>
    </AdaptationSet>
    <AdaptationSet mimeType="audio/mp4" contentType="audio">
      <SegmentTemplate duration="192512" timescale="48000" media="$RepresentationID$/$RepresentationID$_$Number$.m4a"/>
      <Representation id="bbb_a64k" codecs="mp4a.40.5" bandwidth="67071"/>
    </AdaptationSet>
  </Period>
</MPD>"""


class TestDashAddressing:
    def test_reads_self_closing_representations(self) -> None:
        """10 of the live manifest's 11 representations are self-closing, so a
        `<Representation>...</Representation>` pattern matched none of them.
        The first parser found zero on it -- measured, not supposed."""
        from mfp.adapters.instagram.extract import parse_dash_manifest

        assert len(parse_dash_manifest(AKAMAI_MPD)) == 4

    def test_inherits_mime_type_from_the_adaptation_set(self) -> None:
        """It is not on the representation at all in a real manifest, so a
        `mimeType.startswith("video/")` filter reading the representation's
        own attributes rejects everything."""
        from mfp.adapters.instagram.extract import parse_dash_manifest

        reps = parse_dash_manifest(AKAMAI_MPD)
        assert sum(1 for r in reps if r.is_video) == 3
        assert sum(1 for r in reps if not r.is_video) == 1

    def test_a_segment_template_marks_every_child_as_segmented(self) -> None:
        from mfp.adapters.instagram.extract import parse_dash_manifest

        assert {r.addressing for r in parse_dash_manifest(AKAMAI_MPD)} == {"segmented"}

    def test_a_segmented_representation_is_never_offered_as_a_variant(self) -> None:
        """It cannot be fetched with a ranged GET. Offering it would put a
        "2160p" option in front of the user that the download layer cannot
        honour -- the same class of silent lie as TRAP-4."""
        assert dash_variants(AKAMAI_MPD) == []

    def test_what_was_skipped_is_reportable_highest_first(self) -> None:
        """So the omission can be SAID rather than silently applied."""
        from mfp.adapters.instagram.extract import dash_unavailable

        skipped = dash_unavailable(AKAMAI_MPD)
        assert [r.height for r in skipped] == [2160, 1080, 576]

    def test_a_base_url_with_no_segment_addressing_is_a_single_file(self) -> None:
        from mfp.adapters.instagram.extract import parse_dash_manifest

        assert parse_dash_manifest(DASH_MANIFEST)[0].addressing == "single_file"

    def test_a_representation_with_neither_is_unknown_not_downloadable(self) -> None:
        from mfp.adapters.instagram.extract import parse_dash_manifest

        reps = parse_dash_manifest('<Representation mimeType="video/mp4" height="1080"/>')
        assert reps[0].addressing == "unknown"
        assert dash_variants('<Representation mimeType="video/mp4" height="1080"/>') == []


class TestDashXmlHandling:
    def test_an_escaped_ampersand_comes_back_decoded_and_passes_the_predicate(self) -> None:
        """The reason an XML parser is right here rather than a regex. XML
        requires `&` written as `&amp;`, so a regex over the raw text reads
        `amp;oh=`, hits the TRAP-4 predicate, and silently drops every DASH
        URL from a well-formed manifest."""
        xml = (
            '<Representation mimeType="video/mp4" width="1080" height="1920">'
            f"<BaseURL>{CDN}/d.mp4?oh=00_AYA&amp;oe={OE}&amp;_nc_cat=110</BaseURL>"
            "</Representation>"
        )
        variants = dash_variants(xml)
        assert len(variants) == 1
        assert "&amp;" not in variants[0].url
        assert variants[0].expires_at is not None

    def test_a_bare_ampersand_is_repaired_rather_than_refused(self) -> None:
        """Not well-formed, but refusing it turns a cosmetic upstream slip
        into "this post has no 1080p"."""
        xml = (
            '<Representation mimeType="video/mp4" height="1920">'
            f"<BaseURL>{CDN}/d.mp4?oh=00_AYA&oe={OE}</BaseURL></Representation>"
        )
        assert len(dash_variants(xml)) == 1

    def test_namespaced_elements_are_matched(self) -> None:
        from mfp.adapters.instagram.extract import parse_dash_manifest

        assert len(parse_dash_manifest(AKAMAI_MPD)) == 4  # MPD declares a default ns

    def test_genuinely_unreadable_xml_yields_nothing_rather_than_raising(self) -> None:
        from mfp.adapters.instagram.extract import parse_dash_manifest

        assert parse_dash_manifest("<Representation><BaseURL>oops") == []
        assert dash_variants("not xml at all <<<") == []


def canonical(code: str, handle: str = "someone") -> str:
    """The `<link rel="canonical">` a real page carries, in its real order."""
    return f'<link rel="canonical" href="https://www.threads.com/@{handle}/post/{code}">'


def text_post_node(code: str, **extra) -> dict:
    """A Threads text post, shaped as Threads actually serves one.

    `media_type` 19 with an EMPTY candidate list, measured 2026-09-11 on
    `threads.com/share/DemoShrD6/` and on the committed DemoShrA03 capture.
    The empty list is the whole point: the key is present and truthy as a
    dict, so anything testing for the KEY's presence calls this a post with
    pictures.
    """
    return {
        "media_type": 19,
        "code": code,
        "taken_at": 1757425200,
        "caption": {"text": "1/3 ..."},
        "user": {"username": "someone"},
        "image_versions2": {"candidates": []},
        **extra,
    }


class TestCanonicalPostCode:
    """The page's own answer to "which post is this", and the only anchor
    here that does not go through a media node (P-88)."""

    def test_reads_the_canonical_link(self) -> None:
        assert canonical_post_code(canonical("DemoPostF06")) == "DemoPostF06"

    def test_falls_back_to_og_url(self) -> None:
        html = '<meta property="og:url" content="https://www.instagram.com/p/DemoPostA01/">'
        assert canonical_post_code(html) == "DemoPostA01"

    def test_a_share_link_is_not_accepted_as_an_answer(self) -> None:
        """`/share/<code>` is the provisional id we came in with. Returning it
        would resolve a Threads share link to itself and file one post under
        two directories."""
        html = '<link rel="canonical" href="https://www.threads.com/share/DemoShrD6/">'
        assert canonical_post_code(html) is None

    def test_a_page_that_names_no_post_says_so(self) -> None:
        assert canonical_post_code("<html><body>nothing</body></html>") is None


class TestLocatingThePostWithoutMedia:
    def test_a_text_post_is_located_by_identity(self) -> None:
        """The case the media anchor cannot reach: nothing on this page has a
        usable picture, so "the first node with media" has nothing to say."""
        html = canonical("AAA") + script({"d": text_post_node("AAA")})
        assert (locate_post_node(html) or {}).get("code") == "AAA"

    def test_a_lightweight_reference_bearing_the_code_is_not_the_post(self) -> None:
        """The 2026-08-17 counterexample that made matching the shortcode a
        rejected alternative: a captured Instagram page carries the right
        `code` on nodes that are only a reference. `taken_at` is what tells
        them apart, and identity ALONE was never the proposal here."""
        html = canonical("AAA") + script(
            {
                "refs": [{"code": "AAA", "pk": "1"}, {"code": "AAA", "pk": "2", "id": "x"}],
                "post": text_post_node("AAA"),
            }
        )
        node = locate_post_node(html)
        assert node is not None and node.get("taken_at")

    def test_the_identity_pass_beats_a_media_node_in_an_earlier_payload(self) -> None:
        """Two passes over the whole page, not a fallback per payload. A page
        whose first payload holds a recommendation with pictures and whose
        second holds the post must not answer with the recommendation."""
        html = (
            canonical("AAA")
            + script({"rec": video_node(code="ZZZ", taken_at=1757000000)})
            + script({"post": text_post_node("AAA")})
        )
        assert (locate_post_node(html) or {}).get("code") == "AAA"

    def test_without_a_canonical_it_is_the_media_anchor_exactly_as_before(self) -> None:
        """A page that names no post loses nothing: the fallback is the
        behaviour that shipped."""
        html = script({"d": video_node(code="ZZZ", taken_at=1757000000)})
        assert (locate_post_node(html) or {}).get("code") == "ZZZ"


class TestMediaMayNotComeFromAnotherPost:
    """P-88. A Threads page renders other people's posts as recommendations,
    and their media is real, signed and downloadable -- the only thing that
    marks it is the `code` on the node it hangs under."""

    def test_a_video_belonging_to_another_post_is_not_this_posts_media(self) -> None:
        html = (
            canonical("AAA")
            + script({"post": text_post_node("AAA")})
            + script({"rec": video_node(code="ZZZ", taken_at=1757000000)})
        )
        assert extract_items(html) == []

    def test_an_unlabelled_media_node_is_still_ours(self) -> None:
        """Only a STATED disagreement counts. Carousel children and nested
        rendition containers carry no `code` of their own, and rejecting
        those would trade a silent wrong answer for a silent missing one."""
        html = canonical("AAA") + script({"d": video_node()})
        assert len(extract_items(html)) == 1

    def test_the_posts_own_media_is_matched_by_its_own_code(self) -> None:
        html = canonical("AAA") + script({"d": video_node(code="AAA", taken_at=1757425200)})
        assert len(extract_items(html)) == 1

    def test_a_carousel_belonging_to_another_post_is_skipped(self) -> None:
        html = (
            canonical("AAA")
            + script({"rec": {"code": "ZZZ", "taken_at": 1, "carousel_media": [image_node()]}})
            + script({"post": text_post_node("AAA")})
        )
        assert extract_items(html) == []


class TestZeroMediaIsClassifiedNotGuessed:
    """`extract_post_or_raise` was a two-way switch whose `else` asserted a
    cause (P-88, D-155's shape). Each test here pins one row of the table."""

    def test_a_text_only_post_is_not_a_parser_failure(self) -> None:
        """The defect, in one line. exit 5 tells an agent "needs a code fix";
        an ordinary text post is not one."""
        html = canonical("AAA") + script({"d": text_post_node("AAA")})
        with pytest.raises(NoMediaInPost) as excinfo:
            extract_items_or_raise(html, shortcode="AAA")
        assert excinfo.value.exit_code == 3

    def test_a_post_that_offers_media_and_yields_none_is_still_a_structure_change(self) -> None:
        """The negative control, and the row most easily lost: TRAP-4 means
        the candidates EXIST and are unusable. Calling that "no media" would
        hide a real parser failure behind an ordinary-looking answer."""
        mangled = {
            "media_type": 1,
            "code": "AAA",
            "taken_at": 1757425200,
            "image_versions2": {
                "candidates": [{"url": f"{CDN}/a.jpg?_nc_cat=1&amp;oh=x&amp;oe={OE}"}]
            },
        }
        html = canonical("AAA") + script({"d": mangled})
        with pytest.raises(UpstreamStructureChange) as excinfo:
            extract_items_or_raise(html, shortcode="AAA")
        assert excinfo.value.exit_code == 5

    def test_a_page_naming_no_post_at_all_is_still_a_structure_change(self) -> None:
        """The residual bucket, and it now MEANS what it says: nothing on the
        page to point at."""
        with pytest.raises(UpstreamStructureChange) as excinfo:
            extract_items_or_raise("<html><script>{}</script></html>", shortcode="AAA")
        assert excinfo.value.exit_code == 5

    def test_the_empty_candidate_list_is_what_separates_the_two(self) -> None:
        """Both pages carry `image_versions2`. Testing the KEY cannot tell
        them apart; reading the candidate LIST can."""
        empty = canonical("AAA") + script({"d": text_post_node("AAA")})
        offered = canonical("AAA") + script(
            {
                "d": {
                    "media_type": 1,
                    "code": "AAA",
                    "taken_at": 1,
                    "image_versions2": {
                        "candidates": [{"url": f"{CDN}/a.jpg?oh=x&amp;oe={OE}"}]
                    },
                }
            }
        )
        with pytest.raises(NoMediaInPost):
            extract_items_or_raise(empty, shortcode="AAA")
        with pytest.raises(UpstreamStructureChange):
            extract_items_or_raise(offered, shortcode="AAA")


def reply_node(code: str, taken_at: int, *, author: str, to: str, **extra) -> dict:
    """A Threads reply, shaped as the real captures serve one."""
    node = text_post_node(code, taken_at=taken_at, user={"username": author}, **extra)
    node["text_post_app_info"] = {"is_reply": True, "reply_to_author": {"username": to}}
    return node


class TestAuthorChain:
    """Who counts as a continuation, decided by fields rather than by shape.

    The user ruling (2026-09-11) is one sentence -- only the author's own
    self-replies -- and it has four edges, all of which a page really
    contains. Every one of these is a page that exists: a segmented post
    always sits under other people's comments, and the author almost always
    answers some of them.
    """

    def _page(self, *nodes: dict) -> str:
        return canonical("AAA") + script({str(i): n for i, n in enumerate(nodes)})

    def test_the_authors_self_replies_are_the_chain_in_time_order(self) -> None:
        page = self._page(
            text_post_node("AAA", taken_at=100),
            reply_node("CCC", 108, author="someone", to="someone"),
            reply_node("BBB", 103, author="someone", to="someone"),
        )
        assert [n.code for n in author_chain(page)] == ["AAA", "BBB", "CCC"]

    def test_another_persons_reply_is_not_a_continuation(self) -> None:
        page = self._page(
            text_post_node("AAA", taken_at=100),
            reply_node("BBB", 103, author="stranger", to="someone"),
        )
        assert [n.code for n in author_chain(page)] == ["AAA"]

    def test_the_authors_answer_to_a_COMMENTER_is_not_a_continuation(self) -> None:
        """The edge the authorship test alone would get wrong. Same author,
        same thread, and it is a conversation rather than the article --
        `reply_to_author` is what separates them, and it names the commenter.
        """
        page = self._page(
            text_post_node("AAA", taken_at=100),
            reply_node("BBB", 103, author="someone", to="stranger"),
        )
        assert [n.code for n in author_chain(page)] == ["AAA"]

    def test_a_reply_that_predates_the_post_is_not_a_continuation(self) -> None:
        """A page renders the author's other threads too. One of their posts
        that happens to reply to themselves, made BEFORE this one, is not
        part of this piece of writing, and quietly sorting it in front would
        invent a reading order."""
        page = self._page(
            text_post_node("AAA", taken_at=100),
            reply_node("OLD", 40, author="someone", to="someone"),
        )
        assert [n.code for n in author_chain(page)] == ["AAA"]

    def test_a_page_that_names_no_post_yields_no_chain(self) -> None:
        """`[]` rather than a partial answer built on a guessed anchor. P-72's
        rule: a missing list is an error, an empty one is an answer -- and
        this is the missing case, so nothing may be invented for it."""
        assert author_chain("<html><body>nothing</body></html>") == []

    def test_an_ordinary_post_yields_only_itself(self) -> None:
        assert [
            n.code for n in author_chain(self._page(text_post_node("AAA", taken_at=100)))
        ] == ["AAA"]


def with_attachment(node: dict, *pieces: str) -> dict:
    """Attach a Threads long-text attachment, in the real payload's shape."""
    info = node.setdefault("text_post_app_info", {})
    info["snippet_attachment_info"] = {
        "link_preview_attachment": None,
        "text_fragments": {"fragments": [{"plaintext": piece} for piece in pieces]},
    }
    return node


class TestTextAttachment:
    """Measured 2026-10-01 (`DemoPostN13`): a self-reply whose caption is 20
    characters ending 「指令:」 and whose 2,424-character attachment is the
    prompt itself. Reading `caption.text` alone returned the announcement and
    dropped what it announced -- with no error, because nothing was missing
    from the field it looked at."""

    def test_a_continuation_carries_its_attachment_after_its_caption(self) -> None:
        reply = with_attachment(
            reply_node("BBB", 106, author="someone", to="someone", caption={"text": "指令:"}),
            "請幫我做一個工具。",
            "【技術要求】",
        )
        page = canonical("AAA") + script({"0": text_post_node("AAA", taken_at=100), "1": reply})
        assert [n.text for n in author_chain(page)][1] == "指令:\n\n請幫我做一個工具。【技術要求】"

    def test_the_post_itself_carries_its_attachment(self) -> None:
        root = with_attachment(
            text_post_node("AAA", taken_at=100, caption={"text": "caption"}), "body"
        )
        page = canonical("AAA") + script({"0": root})
        assert post_metadata(page).caption == "caption\n\nbody"
        assert author_chain(page)[0].text == "caption\n\nbody"

    def test_an_attachment_without_a_caption_is_still_the_text(self) -> None:
        root = with_attachment(text_post_node("AAA", taken_at=100, caption=None), "body only")
        page = canonical("AAA") + script({"0": root})
        assert post_metadata(page).caption == "body only"

    def test_a_null_attachment_changes_nothing(self) -> None:
        """What every earlier capture carries: 70 of 70 nodes across the three
        prior Threads fixtures have `snippet_attachment_info: null`."""
        root = text_post_node("AAA", taken_at=100, caption={"text": "caption"})
        root["text_post_app_info"] = {"snippet_attachment_info": None}
        page = canonical("AAA") + script({"0": root})
        assert post_metadata(page).caption == "caption"


class TestReplyCounts:
    def test_the_two_counts_are_measured_separately(self) -> None:
        """Never derived from one another: `direct_reply_count` is what the
        platform claims, and the node count is what it shipped. Deriving
        either would let a partial answer look complete."""
        page = canonical("AAA") + script(
            {
                "0": text_post_node(
                    "AAA",
                    taken_at=100,
                    text_post_app_info={"is_reply": False, "direct_reply_count": 41},
                ),
                "1": reply_node("BBB", 103, author="someone", to="someone"),
                "2": reply_node("CCC", 104, author="stranger", to="someone"),
            }
        )
        assert reply_counts(page) == (41, 2)

    def test_a_page_that_states_nothing_reports_nothing(self) -> None:
        page = canonical("AAA") + script({"0": text_post_node("AAA", taken_at=100)})
        assert reply_counts(page) == (None, None)



class TestASameSecondReplyIsNotPartOne:
    """Measured 2026-09-22 (`DemoPostE05`): a self-reply posted in the post's
    own second. The old `(taken_at, code)` key let the reply's code decide."""

    def test_without_pk_the_post_still_leads(self) -> None:
        root = text_post_node("ZZZ", taken_at=100)
        reply = reply_node("AAA", 100, author="someone", to="someone")
        page = canonical("ZZZ") + script({"0": root, "1": reply})
        assert [node.code for node in author_chain(page)] == ["ZZZ", "AAA"]

    def test_pk_orders_same_second_replies(self) -> None:
        root = text_post_node("MMM", taken_at=100, pk="10")
        late = reply_node("AAA", 100, author="someone", to="someone", pk="30")
        early = reply_node("BBB", 100, author="someone", to="someone", pk="20")
        page = canonical("MMM") + script({"0": root, "1": late, "2": early})
        assert [node.code for node in author_chain(page)] == ["MMM", "BBB", "AAA"]

def with_links(node: dict, *uris: str, card: str | None = None) -> dict:
    """Attach link fragments and a preview card, in the real payload's shape."""
    info = node.setdefault("text_post_app_info", {})
    info["text_fragments"] = {
        "fragments": [
            {"fragment_type": "link", "link_fragment": {"uri": uri}, "plaintext": uri}
            for uri in uris
        ]
    }
    info["link_preview_attachment"] = {"url": card} if card else None
    return node


SHIM = "https://l.threads.com/?u=https%3A%2F%2Fgithub.com%2Fa%2Fb&e=AUDemo1"


class TestUnshimLink:
    def test_the_threads_shim_gives_up_its_target(self) -> None:
        assert unshim_link(SHIM) == "https://github.com/a/b"

    def test_an_ordinary_link_is_unchanged(self) -> None:
        assert unshim_link("https://example.com/x?y=1") == "https://example.com/x?y=1"

    def test_a_non_web_scheme_is_dropped_even_behind_the_shim(self) -> None:
        assert unshim_link("javascript:alert(1)") is None
        assert unshim_link("https://l.threads.com/?u=javascript%3Aalert(1)") is None

    def test_a_shim_without_a_target_is_dropped(self) -> None:
        assert unshim_link("https://l.threads.com/?e=AUDemo1") is None


class TestOutboundLinks:
    """The author's links, and only the author's (user ruling, 2026-09-11)."""

    def test_inline_links_and_the_card_are_decoded_once_each(self) -> None:
        root = with_links(
            text_post_node("AAA", taken_at=100),
            "https://github.com/x/y", "https://github.com/a/b",
            card=SHIM,
        )
        page = canonical("AAA") + script({"0": root})
        assert outbound_links(page) == ["https://github.com/x/y", "https://github.com/a/b"]

    def test_a_continuation_adds_its_links_after_the_posts(self) -> None:
        root = with_links(text_post_node("AAA", taken_at=100), "https://one.example/")
        own = with_links(
            reply_node("BBB", 100, author="someone", to="someone"), "https://two.example/"
        )
        own["text_post_app_info"].update(is_reply=True, reply_to_author={"username": "someone"})
        page = canonical("AAA") + script({"0": root, "1": own})
        assert outbound_links(page) == ["https://one.example/", "https://two.example/"]

    def test_a_strangers_reply_contributes_nothing(self) -> None:
        """The negative control: a link in someone else's reply is their text."""
        root = text_post_node("AAA", taken_at=100)
        stranger = with_links(
            reply_node("CCC", 105, author="stranger", to="someone"), "https://spam.example/"
        )
        stranger["text_post_app_info"].update(
            is_reply=True, reply_to_author={"username": "someone"}
        )
        page = canonical("AAA") + script({"0": root, "1": stranger})
        assert outbound_links(page) == []
