"""Tests for `mfp.redact` (Q3: a fixture that is safe to commit).

The claim a redacted fixture rests on is "the extractor cannot observe the
difference". These tests are that claim, checked from both sides: the
identifying content is gone, and everything the extractor reads is not.
"""

from __future__ import annotations

import json

from mfp.adapters.instagram.extract import extract_items
from mfp.redact import (
    PLACEHOLDER_OE,
    redact_and_verify,
    redact_html,
    verify_redaction,
)

CDN = "https://scontent-lax3-1.cdninstagram.com"
OE = "6A7D6456"
#: Parameter ORDER matters to the TRAP-4 test below: spike-02 recorded
#: `_nc_cat` first with `oh`/`oe` last, so the entity-mangled copy reads
#: `&amp;oh=`. A sample with `oh` first would never produce that string.
SIG = f"_nc_cat=110&_nc_ohc=abc123&oh=00_AYArealsecret&oe={OE}"


def real_looking_page(items: int = 3) -> str:
    """A page shaped like the real thing: the payload in a script, plus the
    entity-encoded copy of the same URLs in DOM attributes (TRAP-4)."""
    payload = {
        "data": {
            "user": {"username": "demo_travel_office", "full_name": "示範顯示名稱"},
            "media": {
                "carousel_media": [
                    {
                        "media_type": 1,
                        "accessibility_caption": f"Photo by demo_travel_office number {i}",
                        "image_versions2": {
                            "candidates": [
                                {"url": f"{CDN}/i{i}.heic?{SIG}", "width": 1440, "height": 1800}
                            ]
                        },
                    }
                    for i in range(items)
                ],
                "caption": {"text": "今天去了青森，超好玩！ #travel"},
            },
        }
    }
    mangled = f"{CDN}/i0.heic?{SIG}".replace("&", "&amp;")
    return (
        f"<html><body><img src=\"{mangled}\">"
        f"<script type=\"application/json\">{json.dumps(payload, ensure_ascii=False)}</script>"
        "</body></html>"
    )


class TestWhatMustDisappear:
    def test_the_handle_and_the_caption_are_gone(self) -> None:
        redacted, _, values = redact_html(real_looking_page())
        assert "demo_travel_office" not in redacted
        assert "示範顯示名稱" not in redacted
        assert "今天去了青森" not in redacted
        assert values > 0

    def test_the_signature_values_are_replaced(self) -> None:
        redacted, _, _ = redact_html(real_looking_page())
        assert "00_AYArealsecret" not in redacted
        assert "abc123" not in redacted

    def test_the_cdn_path_is_hashed(self) -> None:
        redacted, urls, _ = redact_html(real_looking_page())
        assert "/v/redacted/" in redacted
        assert urls > 0

    def test_a_name_too_short_to_pseudonymise_is_blanked_instead(self) -> None:
        """The hole the pseudonym change opened, and the one `count_leaked_
        secrets` cannot see: it only checks identifiers it COLLECTED, and a
        two-letter name is below `MIN_IDENTIFIER_LENGTH` and never collected.

        Measured on both real captures (2026-09-11): `full_name` values "JC"
        and "KK" walked into the committed fixtures. A short value cannot be
        pseudonymised -- replacing `JC` globally would hit unrelated text --
        so it is blanked where the key names it.
        """
        page = '<script>{"user": {"username": "someone_real", "full_name": "JC"}}</script>'
        redacted, _, _ = redact_html(page)
        assert '"JC"' not in redacted
        assert "someone_real" not in redacted

    def test_the_pseudonyms_stay_distinct(self) -> None:
        """The property `author_chain` rests on. One pseudonym for two people
        makes "this reply's author is the post's author" true of everyone,
        which is how a 4-post chain read as 29 (P-89)."""
        page = (
            '<script>{"a": {"username": "first_person"},'
            ' "b": {"username": "second_person"}}</script>'
        )
        redacted, _, _ = redact_html(page)
        assert "[user-1]" in redacted and "[user-2]" in redacted

    def test_a_handle_that_is_a_prefix_of_another_is_not_split(self) -> None:
        """`bob` inside `bobby` -- substituting in first-appearance order
        leaves `[user-1]by` on the page: half a leak, and a relation attached
        to the wrong person."""
        page = (
            '<script>{"a": {"username": "bobzz"}, "b": {"username": "bobzzby"}}</script>'
        )
        redacted, _, _ = redact_html(page)
        assert "bob" not in redacted


class TestWhatMustSurvive:
    def test_the_signature_parameter_names_stay(self) -> None:
        """Their PRESENCE is the TRAP-4 predicate; only the values are secret."""
        redacted, _, _ = redact_html(real_looking_page())
        assert "oh=" in redacted and "oe=" in redacted

    def test_expires_at_still_decodes(self) -> None:
        redacted, _, _ = redact_html(real_looking_page())
        assert PLACEHOLDER_OE in redacted
        items = extract_items(redacted)
        assert items[0].variants[0].expires_at is not None

    def test_the_entity_encoded_copy_stays_entity_encoded(self) -> None:
        """It is the whole evidence for TRAP-4. Reserializing the JSON would
        drop it and the fixture would quietly stop proving anything."""
        redacted, _, _ = redact_html(real_looking_page())
        assert "&amp;oh=" in redacted

    def test_the_mangled_copy_is_still_rejected_by_the_extractor(self) -> None:
        redacted, _, _ = redact_html(real_looking_page())
        for item in extract_items(redacted):
            for variant in item.variants:
                assert "amp;" not in variant.url

    def test_the_structure_still_extracts_identically(self) -> None:
        original = real_looking_page(items=5)
        redacted, _, _ = redact_html(original)
        before, after = extract_items(original), extract_items(redacted)
        assert len(before) == len(after) == 5
        assert [i.kind for i in before] == [i.kind for i in after]
        assert [len(i.variants) for i in before] == [len(i.variants) for i in after]

    def test_dimensions_survive_because_policy_reads_them(self) -> None:
        redacted, _, _ = redact_html(real_looking_page())
        assert extract_items(redacted)[0].variants[0].width == 1440

    def test_alt_text_is_replaced_but_still_present(self) -> None:
        """The tests assert a note EXISTS, never what it says."""
        redacted, _, _ = redact_html(real_looking_page())
        assert extract_items(redacted)[0].alt_text == "[redacted]"


class TestVerification:
    def test_a_faithful_redaction_is_reported_as_preserved(self) -> None:
        _, report = redact_and_verify(real_looking_page(items=4))
        assert report.preserved
        assert report.items_before == report.items_after == 4
        assert report.variants_before == report.variants_after

    def test_a_redaction_that_lost_items_is_refused(self) -> None:
        """The basis for trusting a scrubbed fixture at all: without this
        check the fixture might be testing a shape the redaction invented."""
        original = real_looking_page(items=3)
        broken = "<html></html>"
        assert not verify_redaction(original, broken).preserved

    def test_a_page_with_nothing_to_extract_is_not_reported_as_preserved(self) -> None:
        """Zero equals zero, but a fixture that extracts nothing is worthless
        as a fixture -- calling that "preserved" would commit an empty one."""
        assert not verify_redaction("<html></html>", "<html></html>").preserved

    def test_the_platforms_error_page_is_a_shape_worth_committing(self) -> None:
        """P-94. An error page has no items and no post, so the two shape
        checks above are both `0 == 0` / `False == False` and it was refused
        as empty -- the reason the page behind P-94 could not be committed.
        Its route IS its shape."""
        page = (
            '<html><script>{"route": {"polarisRouteConfig": '
            '{"pageID": "httpErrorPage"}}}</script></html>'
        )
        assert verify_redaction(page, page).preserved

    def test_a_redaction_that_erased_the_error_route_is_refused(self) -> None:
        """The control for the one above: the observable has to be COMPARED,
        not merely present, or a scrub that blanked the route would pass."""
        page = (
            '<html><script>{"route": {"polarisRouteConfig": '
            '{"pageID": "httpErrorPage"}}}</script></html>'
        )
        assert not verify_redaction(page, "<html></html>").preserved

    def test_redaction_is_idempotent(self) -> None:
        once, _ = redact_and_verify(real_looking_page())
        twice, report = redact_and_verify(once)
        assert report.preserved
        assert extract_items(once)[0].variants[0].url == extract_items(twice)[0].variants[0].url


class TestUrlEdgeCases:
    def test_a_url_with_no_query_is_still_hashed(self) -> None:
        redacted, urls, _ = redact_html(f'<img src="{CDN}/plain.jpg">')
        assert urls == 1 and "/v/redacted/" in redacted and "?" not in redacted

    def test_a_trailing_separator_does_not_produce_an_empty_parameter(self) -> None:
        redacted, _, _ = redact_html(f'<img src="{CDN}/a.jpg?_nc_cat=1&oh=x&oe={OE}&">')
        query = redacted.split("?", 1)[1].rstrip('">')
        assert query.split("&") == ["_nc_cat=x", "oh=00_REDACTED", f"oe={PLACEHOLDER_OE}"]

    def test_a_non_media_host_is_left_alone(self) -> None:
        """Only the CDN carries signed media; rewriting anything else would
        change page structure for no privacy gain."""
        page = '<a href="https://example.com/help?token=keepme">x</a>'
        redacted, urls, _ = redact_html(page)
        assert urls == 0 and "keepme" in redacted


# --- the leak direction, added after it went unchecked (2026-08-16) ----------


ESCAPED_PAGE = (
    '<script>{"user":{"username":"demo_travel_office"},'
    r'"image_versions2":{"candidates":[{"url":"https:\/\/scontent.cdninstagram.com\/v\/t51\/x.heic'
    r'?stp=dst-jpg\u0026_nc_cat=110\u0026oh=00_AYArealsecret\u0026oe=6A7D6456","width":1440}]}}'
    "</script>"
)


class TestLeakCheck:
    def test_an_escaped_url_is_redacted_like_a_plain_one(self) -> None:
        """The JSON copy escapes every `/` (TRAP-1) and writes `&` as
        `\u0026`. A pattern that only understood plain URLs skipped the
        place where nearly all of them live."""
        redacted, _, _ = redact_html(ESCAPED_PAGE)
        assert "00_AYArealsecret" not in redacted
        assert "redacted" in redacted

    def test_the_escaping_survives_so_the_file_stays_valid_json(self) -> None:
        redacted, _, _ = redact_html(ESCAPED_PAGE)
        assert r"\/v\/redacted\/" in redacted
        assert extract_items(redacted)[0].variants[0].url.startswith("https://")

    def test_a_no_op_redaction_is_refused(self) -> None:
        """The case the original check scored as a perfect pass: shape
        identical because nothing changed at all."""
        report = verify_redaction(ESCAPED_PAGE, ESCAPED_PAGE)
        assert report.secrets_leaked > 0
        assert not report.preserved

    def test_a_real_redaction_leaks_nothing(self) -> None:
        _, report = redact_and_verify(ESCAPED_PAGE)
        assert report.secrets_leaked == 0
        assert report.preserved

    def test_the_handle_is_erased_everywhere_not_just_at_its_key(self) -> None:
        """It also appears in the canonical URL, the og: tags and profile
        links. Blanking only the keyed occurrence leaves it recoverable --
        measured: 17 of 17 usernames survived a pass that replaced 102
        values."""
        page = (
            '<meta property="og:url" content="https://www.instagram.com/demo_travel_office/">'
            '<link rel="canonical" href="https://www.instagram.com/p/X/">'
            + ESCAPED_PAGE
        )
        redacted, _, _ = redact_html(page)
        assert "demo_travel_office" not in redacted

    def test_a_short_identifier_is_left_alone(self) -> None:
        """A global replace of a two-character handle would hit unrelated
        text all over the document."""
        page = '<p>a cab and a crab</p><script>{"username":"ab"}</script>'
        redacted, _, _ = redact_html(page)
        assert "a cab and a crab" in redacted

    def test_a_long_identifier_is_erased_even_from_plain_body_text(self) -> None:
        page = '<p>photo by demo_travel_office</p><script>{"username":"demo_travel_office"}</script>'
        redacted, _, _ = redact_html(page)
        assert "demo_travel_office" not in redacted

    def test_the_dash_manifest_is_not_swallowed_by_a_url_match(self) -> None:
        """`\u003C` is an escaped `<`. A tail that crossed every escape ran
        straight through `</BaseURL>` and ate the rest of the manifest --
        the Reel lost 4 of its 7 variants."""
        manifest = (
            r"\u003CRepresentation width=\"1080\" height=\"1920\" mimeType=\"video/mp4\"\u003E"
            r"\u003CBaseURL\u003Ehttps:\/\/scontent.cdninstagram.com\/v\/a.mp4"
            r"?oh=00_SECRET\u0026oe=6A7D6456\u003C\/BaseURL\u003E"
            r"\u003C\/Representation\u003E"
        )
        redacted, _, _ = redact_html(manifest)
        assert "00_SECRET" not in redacted
        assert redacted.count(r"\u003C\/BaseURL\u003E") == 1
