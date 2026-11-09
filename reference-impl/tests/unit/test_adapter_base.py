"""`standard_fetch`, and the one question it was answering differently.

D-151 put the answer to「which ffmpeg runs」in `mfp.toolchain` and said no
call site may re-derive it. This one still did: it read `binaries.ffmpeg`
and passed it to `shutil.which` itself, so a configured path that named no
program made `mux_available` False -- while `mediatool.resolved_command`,
the same question asked by `stack` and `captions`, fell through to the
managed copy and worked.

That value is not only a flag. It is also the executable handed to
`download_manifest`, so the divergence was one broken setting producing two
behaviours: `stack` kept working, and a YouTube fetch silently lost every
rendition that needs muxing.

The 2026-08-17 defect that put `shutil.which` here in the first place --
a `binaries.ffmpeg` naming a missing file reported `mux_available=True`,
transferred 9.8 MB and died in the muxer -- has its own test below, because
loosening a guard without a case that reproduces what it used to catch is
how the next round rediscovers it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mfp import toolchain
from mfp.adapters import base
from mfp.budget import FetchBudgetGovernor
from mfp.config import AppConfig, BinariesConfig
from mfp.models import Manifest, ManifestSource


@pytest.fixture(autouse=True)
def _no_ambient_overrides():
    """`toolchain` keeps process-wide overrides; a test must not inherit them."""
    toolchain.set_overrides(None)
    yield
    toolchain.set_overrides(None)


def _manifest() -> Manifest:
    return Manifest(
        source=ManifestSource(platform="youtube", url="https://y/watch?v=A", id="A")
    )


def _context(tmp_path: Path, binaries: BinariesConfig) -> base.FetchContext:
    config = AppConfig(binaries=binaries)
    return base.FetchContext(
        budget=FetchBudgetGovernor(config, state_path=tmp_path / "budget.json"),
        config=config,
        output_root=str(tmp_path / "out"),
    )


def _capture(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Stop at `download_manifest` and report what it was handed."""
    seen: dict = {}

    def fake_download(manifest, **kwargs):
        seen["ffmpeg"] = kwargs.get("ffmpeg")
        seen["manifest"] = manifest
        return "sentinel"

    monkeypatch.setattr(base, "download_manifest", fake_download)

    def fake_policy(manifest, policy, *, mux_available, allow_silent_video):
        seen["mux_available"] = mux_available

    monkeypatch.setattr(base, "apply_policy_to_manifest", fake_policy)
    return seen


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, binaries: BinariesConfig) -> dict:
    seen = _capture(monkeypatch)
    base.standard_fetch(
        _manifest(), "best", _context(tmp_path, binaries), fallback_platform="youtube"
    )
    return seen


class TestWhichFfmpegTheFetchPathUses:
    def test_a_configured_path_that_names_nothing_falls_through_like_everywhere_else(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The divergence, as a case.

        A working copy exists; the setting points at a file that does not.
        Before this was one resolver, `mux_available` came back False here
        and True in `stack` -- from the same config, in the same process.
        """
        managed = tmp_path / "tools"
        managed.mkdir()
        (managed / "ffmpeg.exe").write_bytes(b"MZ")
        monkeypatch.setattr(toolchain, "managed_dir", lambda: managed)

        seen = _run(
            tmp_path, monkeypatch, BinariesConfig(ffmpeg=str(tmp_path / "gone.exe"))
        )

        assert seen["mux_available"] is True
        assert seen["ffmpeg"] == str(managed / "ffmpeg.exe")

    def test_a_configured_path_that_answers_is_still_the_one_used(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`ctx.config` stays the authority: the configured copy wins.

        This is the half a global `set_overrides` would decide by accident --
        the answer would depend on whether some other component had loaded a
        config first. `standard_fetch` passes its own.
        """
        chosen = tmp_path / "mine" / "ffmpeg.exe"
        chosen.parent.mkdir()
        chosen.write_bytes(b"MZ")
        managed = tmp_path / "tools"
        managed.mkdir()
        (managed / "ffmpeg.exe").write_bytes(b"MZ")
        monkeypatch.setattr(toolchain, "managed_dir", lambda: managed)

        seen = _run(tmp_path, monkeypatch, BinariesConfig(ffmpeg=str(chosen)))

        assert seen["ffmpeg"] == str(chosen)

    def test_nothing_anywhere_still_reports_no_muxer(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The 2026-08-17 regression case, kept.

        The guard that was loosened had one job: `mux_available` must not be
        True because a string was non-empty. With a configured path that
        names nothing, no managed copy and nothing on PATH, the answer is
        still False -- so the policy degrades before 9.8 MB moves instead of
        after.
        """
        monkeypatch.setattr(toolchain, "managed_dir", lambda: tmp_path / "empty")
        monkeypatch.setattr(toolchain.shutil, "which", lambda name: None)

        seen = _run(
            tmp_path, monkeypatch, BinariesConfig(ffmpeg=str(tmp_path / "gone.exe"))
        )

        assert seen["mux_available"] is False
        assert seen["ffmpeg"] is None

    def test_no_configured_path_uses_the_same_resolver(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        managed = tmp_path / "tools"
        managed.mkdir()
        (managed / "ffmpeg.exe").write_bytes(b"MZ")
        monkeypatch.setattr(toolchain, "managed_dir", lambda: managed)

        seen = _run(tmp_path, monkeypatch, BinariesConfig())

        assert seen["ffmpeg"] == str(managed / "ffmpeg.exe")
