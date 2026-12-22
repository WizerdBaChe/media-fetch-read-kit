"""A file that is not the post's own says so wherever it is shown (P-102).

The user asked for a quoted or linked video to be fetched all the same and to
say where it is from (2026-12-22). The manifest knowing it is not enough: a
download names its folder and file after the post, so each surface a person or
an agent reads has to carry it. One test per surface, each through the code
that produces it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mfp import cli
from mfp.adapters.base import FetchContext
from mfp.brief import partition_items
from mfp.config import AppConfig
from mfp.download import _write_sidecar_files
from mfp.models import (
    FetchResult,
    FetchResultBudget,
    FetchResultItem,
    Manifest,
    ManifestSource,
    MediaItem,
    MediaOrigin,
    Variant,
)
from mfp.pipeline import ProbeOutcome, run_fetch
from mfp.policy import parse_policy
from mfp.queue import Task
from tests.unit.test_degraded_reporting import _FakeBudget

URL = "https://x.com/author/status/1234567890000000001"
THERE = "https://x.com/maker/status/1234567890000000002"
ORIGIN = MediaOrigin(relation="quoted", url=THERE, author="The Maker")


def manifest(origin: MediaOrigin | None = ORIGIN) -> Manifest:
    """A post with a picture of its own and a video that may not be."""
    return Manifest(
        source=ManifestSource(platform="x", url=URL, id="1234567890000000001", author="Author"),
        items=[
            MediaItem(index=0, kind="image", variants=[Variant(url="https://p/0.jpg", ext="jpg")]),
            MediaItem(
                index=1,
                kind="video",
                variants=[Variant(url="https://v/1.mp4", ext="mp4", has_audio=True)],
                origin=origin,
            ),
        ],
    )


class _Adapter:
    def fetch(self, one: Manifest, policy, ctx) -> FetchResult:
        return FetchResult(
            ok=True,
            output_root="out",
            items=[
                FetchResultItem(index=i.index, status="ok", path=f"out/{i.index}")
                for i in one.items
                if ctx.select is None or i.index in ctx.select
            ],
            budget=FetchResultBudget(platform="x", requests_used=1, requests_remaining=1),
        )


def fetched(one: Manifest, tmp_path: Path, *, dry_run: bool = False) -> FetchResult:
    return run_fetch(
        [ProbeOutcome(url=URL, platform="x", manifest=one)],
        parse_policy("best"),
        ctx=FetchContext(
            budget=_FakeBudget(),  # type: ignore[arg-type]
            config=AppConfig(),
            output_root=str(tmp_path),
        ),
        adapter_for=lambda _platform: _Adapter(),
        dry_run=dry_run,
    )


@pytest.mark.parametrize("dry_run", [False, True])
def test_a_fetched_and_a_planned_file_both_say_it(tmp_path, dry_run) -> None:
    rows = fetched(manifest(), tmp_path, dry_run=dry_run).model_dump(by_alias=True)["items"]

    assert [row["origin"] for row in rows] == [
        None, {"relation": "quoted", "url": THERE, "author": "The Maker"},
    ]


def test_the_fetch_summary_names_the_page_under_the_right_file(tmp_path, capsys) -> None:
    cli._print_fetch_summary(fetched(manifest(), tmp_path))
    lines = capsys.readouterr().err.splitlines()

    said = [n for n, line in enumerate(lines) if THERE in line]
    assert len(said) == 1 and "out/1" in lines[said[0] - 1]


def test_a_failed_one_is_not_reported_as_the_posts_own(tmp_path, capsys) -> None:
    result = fetched(manifest(), tmp_path)
    result.items[1].status = "failed"
    cli._print_fetch_summary(result)
    lines = capsys.readouterr().err.splitlines()
    assert THERE in lines[next(n for n, line in enumerate(lines) if "FAILED" in line) + 1]


def test_the_probe_line_names_it(capsys) -> None:
    outcome = ProbeOutcome(url=URL, platform="x", manifest=manifest())
    text = cli._describe_probe(outcome)
    assert f"item 1 is not this post's own, it is from the post it quotes: {THERE}" in text


def test_an_ordinary_post_says_nothing_about_origins(tmp_path, capsys) -> None:
    own = manifest(origin=None)
    result = fetched(own, tmp_path)
    cli._print_fetch_summary(result)
    outcome = ProbeOutcome(url=URL, platform="x", manifest=own)

    assert all(row.origin is None for row in result.items)
    assert "not this post's own" not in capsys.readouterr().err + cli._describe_probe(outcome)


def test_the_info_file_beside_the_video_says_it(tmp_path) -> None:
    _write_sidecar_files(manifest(), None, tmp_path)  # type: ignore[arg-type]
    info = (tmp_path / "_info.txt").read_text(encoding="utf-8")
    assert f"Item 1: not this post's own, from the post it quotes: {THERE}" in info
    assert "Item 0" not in info


def test_a_brief_says_it_for_a_video_it_has_and_one_it_left(tmp_path) -> None:
    files = {}
    for index, name in ((0, "a.jpg"), (1, "b.mp4")):
        files[index] = tmp_path / name
        files[index].write_bytes(b"x")

    images, videos, skipped = partition_items(manifest(), files, with_video=True)
    assert images[0].origin is None and videos[0].origin == ORIGIN and not skipped

    _, _, left = partition_items(manifest(), files, with_video=False)
    assert [(row.reason, row.origin) for row in left] == [("video_not_fetched", ORIGIN)]

    _, _, failed = partition_items(manifest(), {0: files[0]}, with_video=True)
    assert [(row.reason, row.origin) for row in failed] == [("transfer_failed", ORIGIN)]


def test_a_queue_stored_before_origins_existed_still_loads() -> None:
    stored = {
        "id": "t", "platform": "x", "postId": "1", "canonicalUrl": URL, "sourceUrl": URL,
        "createdAt": "2026-01-01T00:00:00Z", "updatedAt": "2026-01-01T00:00:00Z",
    }
    task = Task.model_validate(stored)
    assert task.origins == []
    task.origins = [ORIGIN]
    assert json.loads(task.model_dump_json(by_alias=True))["origins"][0]["url"] == THERE


# --- `mfp stack <post>` ------------------------------------------------------


def stacked(monkeypatch, tmp_path, one: Manifest, *, select: int | None = None):
    """`mfp stack` on a post, up to the file it would read frames from.

    `probe_video` accepts everything, as ffprobe does: it reads a JPEG as one
    video frame (measured 2026-12-22), so it cannot be what tells them apart.
    """
    from argparse import Namespace

    import mfp.pipeline
    import mfp.stack

    batch = mfp.pipeline.ProbeBatch()
    batch.outcomes.append(ProbeOutcome(url=URL, platform="x", manifest=one))
    monkeypatch.setattr(mfp.pipeline, "probe_urls", lambda *a, **k: batch)
    monkeypatch.setattr(mfp.stack, "probe_video", lambda path: None)
    monkeypatch.setattr(cli, "_resolve_adapters", lambda _f: (lambda _p: _Adapter(), None))
    args = Namespace(
        video=URL, out_root=str(tmp_path), allow_silent_video=False, policy="best", select=select
    )
    return cli._stack_fetch_video(args, AppConfig())


def test_a_picture_beside_the_video_is_not_a_second_video(monkeypatch, tmp_path, capsys) -> None:
    """An X video post lists its pictures since P-102, and this verb took every
    file it was handed for a video."""
    path, code = stacked(monkeypatch, tmp_path, manifest())
    assert (path, code) == (Path("out/1"), 0)
    assert THERE in capsys.readouterr().err


def test_two_videos_are_asked_about_before_either_is_fetched(monkeypatch, tmp_path) -> None:
    two = manifest()
    two.items.append(two.items[1].model_copy(update={"index": 2}))
    monkeypatch.setattr(_Adapter, "fetch", lambda *a: pytest.fail("fetched before asking"))
    with pytest.raises(cli.UsageError, match=r"2 videos \(items 1, 2\)"):
        stacked(monkeypatch, tmp_path, two)


def test_the_choice_between_two_videos_is_kept(monkeypatch, tmp_path) -> None:
    two = manifest()
    two.items.append(two.items[1].model_copy(update={"index": 2}))
    assert stacked(monkeypatch, tmp_path, two, select=2)[0] == Path("out/2")


def test_choosing_a_picture_is_refused(monkeypatch, tmp_path) -> None:
    with pytest.raises(cli.UsageError, match="no video to stack at --select 0"):
        stacked(monkeypatch, tmp_path, manifest(), select=0)
