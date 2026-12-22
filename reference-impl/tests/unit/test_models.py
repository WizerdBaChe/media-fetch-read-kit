"""Sanity tests for the pydantic v2 wire models (PSM §4.3/§4.4)."""

from __future__ import annotations

import json

from mfp.models import (
    BudgetSnapshot,
    FetchResult,
    FetchResultBudget,
    FetchResultItem,
    Manifest,
    ManifestSource,
    MediaItem,
    Variant,
)


def test_variant_camel_case_round_trip() -> None:
    v = Variant(url="https://example.com/a.mp4", height=720, width=1280, bitrate=1500, ext="mp4", has_audio=True, needs_mux=True)
    payload = json.loads(v.model_dump_json(by_alias=True))
    assert payload == {
        "url": "https://example.com/a.mp4",
        "width": 1280,
        "height": 720,
        "bitrate": 1500,
        "ext": "mp4",
        "hasAudio": True,
        "needsMux": True,
        # PSM §5.7: present on every variant, null when the CDN URL carried
        # no decodable `oe=`. Unknown expiry must not be recorded as one.
        "expiresAt": None,
        # The codec the source named, null when it named none. Recorded so a
        # download that plays as a blank window can be explained afterwards;
        # nothing selects on it.
        "vcodec": None,
        # Null unless the source said this URL needs headers of its own
        # (Bilibili's mirrors want a Referer). Null, not `{}`, so a manifest
        # for a platform that needs none serializes as it always did.
        "requestHeaders": None,
        # P-100. The same bytes on other mirrors; empty when the source named
        # none, which is every platform but Bilibili.
        "backupUrls": [],
        # P-49. Null on every platform that publishes one audio track,
        # which is all of them but YouTube's dubbed uploads -- and null
        # means "the source said nothing", never "not a dub".
        "language": None,
        "isOriginal": None,
    }
    assert Variant.model_validate(payload) == v


def test_media_item_defaults_and_policy_relaxed_field() -> None:
    item = MediaItem(index=0, kind="image")
    assert item.variants == []
    assert item.chosen is None
    assert item.policy_relaxed is False
    payload = json.loads(item.model_dump_json(by_alias=True))
    assert payload["policyRelaxed"] is False


def test_manifest_round_trip_with_camel_case_wire_format() -> None:
    manifest = Manifest(
        source=ManifestSource(platform="instagram", url="https://instagram.com/p/abc", id="abc"),
        items=[MediaItem(index=0, kind="video", variants=[Variant(url="u", ext="mp4")])],
        degraded=True,
        degraded_reason="og_fallback_preview_only",
    )
    payload = json.loads(manifest.model_dump_json(by_alias=True))
    assert payload["schemaVersion"] == 1
    assert payload["degradedReason"] == "og_fallback_preview_only"
    assert Manifest.model_validate(payload) == manifest


def test_fetch_result_bytes_field_alias() -> None:
    item = FetchResultItem(index=0, status="ok", path="C:/out/00.jpg", size_bytes=12345)
    payload = json.loads(item.model_dump_json(by_alias=True))
    assert payload["bytes"] == 12345
    assert "sizeBytes" not in payload
    assert FetchResultItem.model_validate(payload).size_bytes == 12345


def test_fetch_result_full_shape() -> None:
    result = FetchResult(
        ok=True,
        output_root="D:/Media",
        items=[FetchResultItem(index=0, status="ok", path="D:/Media/00.jpg", size_bytes=100)],
        budget=FetchResultBudget(platform="instagram", requests_used=1, requests_remaining=39),
        stop_reason=None,
    )
    payload = json.loads(result.model_dump_json(by_alias=True))
    assert payload["schemaVersion"] == 1
    assert payload["stopReason"] is None
    assert payload["budget"]["requestsUsed"] == 1


def test_budget_snapshot_round_trip() -> None:
    snap = BudgetSnapshot(
        platform="instagram",
        requests_used_hour=10,
        requests_remaining_hour=110,
        requests_used_run=3,
        requests_remaining_run=37,
        next_allowed_at="2026-08-12T00:00:00+00:00",
        warning_active=False,
        cooldown_until=None,
    )
    payload = json.loads(snap.model_dump_json(by_alias=True))
    assert payload["requestsUsedHour"] == 10
    assert payload["nextAllowedAt"] == "2026-08-12T00:00:00+00:00"
    assert BudgetSnapshot.model_validate(payload) == snap


def test_extra_fields_are_rejected() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Variant.model_validate({"url": "u", "ext": "mp4", "unexpectedField": 1})
