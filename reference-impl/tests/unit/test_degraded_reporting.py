"""A §14.1 downgrade must reach the caller through the surface they read.

`skill/SKILL.md` §9 makes "report `degradedReason` to the user" a MUST. Until
2026-08-17 the reason was set on the *manifest* and written to `manifest.json`
and `_info.txt` on disk -- but `mfp fetch <url> --json`, the single most common
call and the one the Skill puts first, returned a payload with no such field at
all. The MUST was unfulfillable from the output it was written against.

`tests/unit/test_skill.py` could not catch this: it checks that every command
parses and every exit code matches the taxonomy. It says nothing about the
shape of what comes back, which is the other half of what a Skill promises.
"""

from __future__ import annotations

import json

import pytest

from mfp.adapters.base import FetchContext
from mfp.config import AppConfig
from mfp.models import (
    FetchResult,
    FetchResultBudget,
    FetchResultItem,
    Manifest,
    ManifestSource,
    MediaItem,
    Variant,
)
from mfp.pipeline import ProbeOutcome, run_fetch

DEGRADED = (
    "ffmpeg_missing_progressive_only: ffmpeg is absent, so the 1080p "
    "rendition was withheld and the best already-muxed one offered instead"
)


class _FakeBudget:
    """Reads only -- `run_fetch` snapshots the budget, it does not spend it."""

    def snapshot(self, platform: str):
        from mfp.models import BudgetSnapshot

        return BudgetSnapshot(
            platform=platform,
            requests_used_hour=1,
            requests_remaining_hour=119,
            requests_used_run=1,
            requests_remaining_run=39,
        )


@pytest.fixture
def ctx(tmp_path) -> FetchContext:
    return FetchContext(
        budget=_FakeBudget(),  # type: ignore[arg-type]
        config=AppConfig(),
        output_root=str(tmp_path / "out"),
    )


def _manifest() -> Manifest:
    return Manifest(
        source=ManifestSource(platform="instagram", url="https://host/p/A/", id="A"),
        items=[
            MediaItem(
                index=0, kind="video",
                variants=[Variant(url="https://cdn/a.mp4", ext="mp4", height=720)],
            )
        ],
    )


class _DowngradingAdapter:
    """Fetches fine, having quietly settled for less -- the §14.1 case."""

    name = "fake"

    def fetch(self, manifest, policy, ctx):
        manifest.degraded = True
        manifest.degraded_reason = DEGRADED
        return FetchResult(
            ok=True,
            output_root="out",
            items=[FetchResultItem(index=0, status="ok", path="out/a.mp4", bytes=10)],
            budget=FetchResultBudget(platform="instagram", requests_used=1, requests_remaining=99),
        )


def _run(ctx):
    outcome = ProbeOutcome(
        url="https://host/p/A/", status="ok", platform="instagram", manifest=_manifest()
    )
    return run_fetch([outcome], "best", ctx=ctx, adapter_for=lambda _p: _DowngradingAdapter())


def test_a_successful_but_degraded_fetch_says_so_in_its_json(ctx) -> None:
    result = _run(ctx)
    payload = json.loads(result.model_dump_json(by_alias=True))

    post = payload["posts"][0]
    assert post["ok"] is True, "the downgrade is not a failure -- it still delivered"
    assert post["degraded"] is True
    assert "ffmpeg_missing_progressive_only" in post["degradedReason"]


def test_an_undegraded_fetch_does_not_cry_wolf(ctx) -> None:
    """The negative control. A field that is always set carries no signal."""

    class _CleanAdapter(_DowngradingAdapter):
        def fetch(self, manifest, policy, ctx):
            return FetchResult(
                ok=True, output_root="out",
                items=[FetchResultItem(index=0, status="ok", path="out/a.mp4", bytes=10)],
                budget=FetchResultBudget(
                    platform="instagram", requests_used=1, requests_remaining=99
                ),
            )

    outcome = ProbeOutcome(
        url="https://host/p/A/", status="ok", platform="instagram", manifest=_manifest()
    )
    result = run_fetch([outcome], "best", ctx=ctx,
                       adapter_for=lambda _p: _CleanAdapter())
    post = json.loads(result.model_dump_json(by_alias=True))["posts"][0]

    assert post["degraded"] is False
    assert post["degradedReason"] is None


def test_the_human_summary_prints_the_downgrade_too(ctx, capsys) -> None:
    """`wrote 1 file(s)` on its own reads as having got what was asked for."""
    from mfp.cli import _print_fetch_summary

    _print_fetch_summary(_run(ctx))
    err = capsys.readouterr().err

    assert "DEGRADED" in err
    assert "ffmpeg_missing_progressive_only" in err
