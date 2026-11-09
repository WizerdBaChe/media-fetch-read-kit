"""A UTF-8 BOM on an input file must never change what the product does.

Found 2026-08-17 by following `skill/SKILL.md` literally in the shell this
product actually ships to. The Skill tells an agent to redirect
`mfp probe --json` to a file and pass it back with `--manifest`; PowerShell
5.1's `>` and `Out-File` write that redirect as UTF-8 **with a BOM**
(`utf8NoBOM` is PS 7+ only), and `mfp fetch --manifest probe.json` then died
with exit 2 -- the product's own documented gesture, failing on the platform
it targets.

Measured across every JSON file a human can hand this program, each against a
BOM-less control of the same payload:

    file                with BOM              without BOM
    --manifest          UsageError, exit 2    loads
    config.json         every setting lost    C:/nope/ffmpeg.exe
    queue.json          load_degraded=True    load_degraded=False
    deps.lock.json      pins silently gone    pins loaded

Only the first announced itself. The other three are §14.1 silent
downgrades: the config loader, the queue loader and the deps-lock loader all
swallow a decode error by design -- so a byte order mark discards the user's
settings, renames their queue to `.corrupt`, and turns off version pinning,
with nothing said. That swallowing is correct for a genuinely broken file and
is not what changed here; what changed is that a BOM is no longer counted as
broken.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mfp.config import load_config
from mfp.doctor import load_deps_lock
from mfp.models import Manifest, ManifestSource, MediaItem, Variant
from mfp.pipeline import load_manifests
from mfp.queue import TaskQueue

BOM = "\ufeff"

#: Round-tripped through the real model rather than hand-written, so this
#: fixture cannot quietly drift out of the schema it is meant to represent --
#: a rejected payload would look exactly like a rejected BOM.
MANIFEST = Manifest(
    source=ManifestSource(
        platform="instagram",
        url="https://www.instagram.com/p/AAAAAAAAAAA/",
        id="AAAAAAAAAAA",
        author="someone",
    ),
    items=[
        MediaItem(
            index=0,
            kind="image",
            variants=[Variant(url="https://cdn.example/a.jpg", ext="jpg", width=1080)],
        )
    ],
).model_dump(by_alias=True, mode="json")


def _both(tmp_path: Path, name: str, payload: object) -> tuple[Path, Path]:
    """The same JSON written twice: with a BOM, and as the control."""
    body = json.dumps(payload)
    with_bom = tmp_path / f"bom-{name}"
    without = tmp_path / f"plain-{name}"
    with_bom.write_text(BOM + body, encoding="utf-8")
    without.write_text(body, encoding="utf-8")
    assert with_bom.read_bytes().startswith(b"\xef\xbb\xbf")
    assert not without.read_bytes().startswith(b"\xef\xbb\xbf")
    return with_bom, without


def test_a_redirected_probe_envelope_loads_with_a_bom(tmp_path) -> None:
    """The exact file `mfp probe --json > probe.json` leaves on Windows."""
    envelope = {"schemaVersion": 1, "ok": True, "stopReason": None,
                "results": [{"url": MANIFEST["source"]["url"], "status": "ok",
                             "platform": "instagram", "manifest": MANIFEST}]}
    with_bom, without = _both(tmp_path, "probe.json", envelope)

    assert len(load_manifests(with_bom)) == len(load_manifests(without)) == 1


def test_a_bare_manifest_loads_with_a_bom(tmp_path) -> None:
    """`manifest.json` beside the media, re-saved by an editor."""
    with_bom, without = _both(tmp_path, "manifest.json", MANIFEST)

    assert len(load_manifests(with_bom)) == len(load_manifests(without)) == 1


def test_a_hand_edited_config_is_not_silently_discarded(tmp_path) -> None:
    """UAT m8 item 14 asks the user to edit this file. Notepad writes BOMs."""
    payload = {"binaries": {"ffmpeg": "C:/nope/ffmpeg.exe"}}
    with_bom, without = _both(tmp_path, "config.json", payload)

    assert load_config(with_bom).binaries.ffmpeg == "C:/nope/ffmpeg.exe"
    assert load_config(without).binaries.ffmpeg == "C:/nope/ffmpeg.exe"


def test_a_bom_on_the_queue_is_not_mistaken_for_corruption(tmp_path) -> None:
    """UAT g4 R5-12 has the user opening queue.json in Notepad.

    The cost of getting this wrong is not an error message: the rebuild path
    empties the queue and renames the file to `.corrupt`.
    """
    payload = {"schemaVersion": 1, "tasks": []}
    with_bom, without = _both(tmp_path, "queue.json", payload)

    assert TaskQueue(with_bom).load_degraded is False
    assert TaskQueue(without).load_degraded is False
    assert not with_bom.with_suffix(".json.corrupt").exists()


def test_version_pins_survive_a_bom(tmp_path) -> None:
    payload = {"schemaVersion": 1,
               "ytDlp": {"pinnedVersion": "2026.03.17", "minVersion": None}}
    with_bom, without = _both(tmp_path, "deps.lock.json", payload)

    loaded = load_deps_lock(with_bom)
    assert loaded is not None, "a BOM turned version pinning off, silently"
    assert loaded.yt_dlp.pinned_version == "2026.03.17"
    assert load_deps_lock(without).yt_dlp.pinned_version == "2026.03.17"


@pytest.mark.parametrize(
    "name,loader",
    [
        ("config.json", lambda p: load_config(p)),
        ("deps.lock.json", lambda p: load_deps_lock(p)),
    ],
)
def test_a_genuinely_broken_file_is_still_swallowed(tmp_path, name, loader) -> None:
    """The negative control.

    Tolerating a BOM must not turn into tolerating anything. These loaders
    are documented never to raise on a bad file, and that is still true -- a
    test that only checked the BOM case would pass just as well if the
    except-clause had been deleted.
    """
    broken = tmp_path / name
    broken.write_text(BOM + "{ this is not json", encoding="utf-8")

    loader(broken)  # must not raise
