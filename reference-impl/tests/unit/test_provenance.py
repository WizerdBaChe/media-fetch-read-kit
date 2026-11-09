"""`INV-P1` as a property of the tree, not a habit of whoever edits next.

Ruling R1 (2026-09-01): the download tree holds only what the user asked for
by name. Everything an analysis verb consumed or produced goes elsewhere.

The rule needs a gate rather than a review note because of `INV-P10`:
provenance is not recoverable from a file. A `stack` working video and a
downloaded one are the same bytes with the same name in the same folder, so
a violation is invisible the moment it lands -- which is how it survived for
months before D-142 (`cli.py` even said so out loud: "the video stays on
disk afterwards").

Two layers, because either alone has a hole:

  * a STATIC check on who may call the download tree's path resolver, which
    catches a new verb wiring itself in;
  * a BEHAVIOURAL check that runs the two analysis verbs end to end and
    asserts the download tree is untouched, which catches the resolver being
    reached some other way.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from mfp import cli, runs
from mfp.models import (
    FetchResultBudget,
    Manifest,
    ManifestSource,
    MediaItem,
    Variant,
)

SRC = Path(__file__).resolve().parents[2] / "src" / "mfp"

#: `naming` defines it; `download` is the transfer engine and the ONLY module
#: allowed to put bytes in the download tree. A verb that needs a folder of
#: its own asks `runs`, which is the whole point of D-142.
MAY_RESOLVE_DOWNLOAD_PATHS = {"naming.py", "download.py"}

CDN = "https://scontent-lax3-1.cdninstagram.com"
POST_URL = "https://www.instagram.com/p/DemoPostA01/"


def _modules():
    return sorted(p for p in SRC.rglob("*.py") if "__pycache__" not in p.parts)


def _calls_resolve_output_path(path: Path) -> bool:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = (
            func.id if isinstance(func, ast.Name)
            else func.attr if isinstance(func, ast.Attribute)
            else None
        )
        if name == "resolve_output_path":
            return True
    return False


class TestOnlyTheTransferEngineWritesThere:
    def test_no_other_module_resolves_a_download_tree_path(self) -> None:
        offenders = sorted(
            path.name
            for path in _modules()
            if path.name not in MAY_RESOLVE_DOWNLOAD_PATHS
            and _calls_resolve_output_path(path)
        )
        assert offenders == [], (
            f"{offenders} resolve a download-tree path. The download tree holds "
            "only what the user asked to download by name (R1/`INV-P1`); an "
            "analysis verb opens a run with `runs.open_run` and passes it as "
            "`ctx.post_dir`."
        )

    def test_the_gate_can_see_a_violation(self) -> None:
        """The positive control, and it is not optional here.

        A checker that answers「clean」for everything scores 100% on a
        one-sided calibration. This proves the AST walk actually detects the
        call it is looking for, using a module that legitimately makes it.
        """
        assert _calls_resolve_output_path(SRC / "download.py")


def _manifest(post_id: str = "DemoPostA01", *, kind: str = "image") -> Manifest:
    return Manifest(
        source=ManifestSource(
            platform="instagram", url=POST_URL, id=post_id,
            author="someone", timestamp="2026-08-20T10:00:00+00:00",
        ),
        items=[
            MediaItem(
                index=0, kind=kind,
                variants=[
                    Variant(url=f"{CDN}/a0.heic", ext="jpg", width=720, height=900)
                ],
                alt_text="alt",
            )
        ],
    )


def _jpeg(path: Path):
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (720, 900), (10, 20, 30)).save(path, format="JPEG")
    return path


def _download_tree_files(out_root: Path) -> list[Path]:
    """Every file under a platform folder -- i.e. the download tree."""
    found: list[Path] = []
    for tree in runs.download_tree_roots(out_root):
        found.extend(p for p in tree.rglob("*") if p.is_file())
    return found


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    yield


class TestBriefLeavesTheDownloadTreeAlone:
    """D-143: a post `brief` fetched is analysis output, not a download."""

    def _stub(self, monkeypatch, out):
        import mfp.pipeline as pipeline
        from mfp.models import FetchResult, FetchResultItem

        manifest = _manifest()
        batch = pipeline.ProbeBatch()
        batch.outcomes.append(
            pipeline.ProbeOutcome(
                url=POST_URL, platform="instagram", manifest=manifest
            )
        )

        def fake_fetch(*args, ctx, **kwargs):
            # Exactly what the real engine does with `ctx.post_dir`: land the
            # bytes where production said to. If `brief` stopped setting it,
            # this is where the test would notice.
            assert ctx.post_dir is not None, "brief did not open an analysis run"
            path = _jpeg(Path(ctx.post_dir) / "DemoPostA01_00.jpg")
            return FetchResult(
                ok=True, output_root=str(out),
                items=[
                    FetchResultItem(
                        index=0, status="ok", path=str(path),
                        bytes=path.stat().st_size,
                    )
                ],
                budget=FetchResultBudget(
                    platform="instagram", requests_used=1, requests_remaining=119
                ),
            )

        monkeypatch.setattr(pipeline, "probe_urls", lambda *a, **k: batch)
        monkeypatch.setattr(pipeline, "run_fetch", fake_fetch)

    def test_the_images_land_in_an_analysis_run(
        self, tmp_path, monkeypatch, capsys
    ) -> None:
        out = tmp_path / "out"
        self._stub(monkeypatch, out)

        assert cli.main(["brief", POST_URL, "--out", str(out), "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)

        post_dir = Path(payload["post"]["postDir"])
        assert runs.home(out) in post_dir.parents
        assert runs.verb_of(runs.Run(post_dir).read_marker()) == "brief"

    def test_the_download_tree_is_not_touched(
        self, tmp_path, monkeypatch, capsys
    ) -> None:
        """The property R1 actually asks for, stated about the tree."""
        out = tmp_path / "out"
        self._stub(monkeypatch, out)

        cli.main(["brief", POST_URL, "--out", str(out), "--json"])
        capsys.readouterr()

        assert _download_tree_files(out) == []

    def test_the_analysis_file_is_written_inside_the_run(
        self, tmp_path, monkeypatch, capsys
    ) -> None:
        out = tmp_path / "out"
        self._stub(monkeypatch, out)

        cli.main(["brief", POST_URL, "--out", str(out), "--json"])
        payload = json.loads(capsys.readouterr().out)

        assert Path(payload["analysisPath"]).parent == Path(payload["post"]["postDir"])
        assert runs.home(out) in Path(payload["analysisPath"]).parents


class TestOutRefusesTheDownloadTree:
    """`INV-P3`, narrowed in M2 to what R1 actually objects to.

    An ordinary export (`--out D:/MyNotes`) is a user moving their own
    finished product and is allowed. Writing analysis output INTO the
    download tree is not, because afterwards nothing can tell it apart from
    a download.
    """

    def test_a_path_inside_the_download_tree_is_refused(self, tmp_path) -> None:
        from mfp.errors import OutsideStore

        out = tmp_path / "out"
        (out / "instagram" / "someone").mkdir(parents=True)
        with pytest.raises(OutsideStore):
            runs.refuse_download_tree(out, out / "instagram" / "someone")

    def test_the_tree_root_itself_is_refused(self, tmp_path) -> None:
        from mfp.errors import OutsideStore

        out = tmp_path / "out"
        (out / "instagram").mkdir(parents=True)
        with pytest.raises(OutsideStore):
            runs.refuse_download_tree(out, out / "instagram")

    def test_an_ordinary_export_is_allowed(self, tmp_path) -> None:
        """The negative control. A guard that refused everything would pass
        the two tests above and be useless."""
        out = tmp_path / "out"
        (out / "instagram").mkdir(parents=True)
        elsewhere = tmp_path / "MyNotes"
        assert runs.refuse_download_tree(out, elsewhere) == elsewhere.resolve()

    def test_the_store_is_allowed(self, tmp_path) -> None:
        out = tmp_path / "out"
        (out / "instagram").mkdir(parents=True)
        target = runs.home(out) / "talk_2026-09-01_1200"
        assert runs.refuse_download_tree(out, target) == target.resolve()

    def test_a_reserved_root_is_never_mistaken_for_a_platform(
        self, tmp_path
    ) -> None:
        """`_reference`, `_inbox` and the legacy stores live beside the
        platform folders and must not be swept up as download tree."""
        out = tmp_path / "out"
        for name in ("_reference", "_inbox", "逐字稿", "_captions", "分析"):
            (out / name).mkdir(parents=True)
        assert runs.download_tree_roots(out) == []


class TestStackLeavesTheDownloadTreeAlone:
    """The video `stack` fetches is a MEANS, not the product.

    The user asked for a quote image; the transfer happens because the tool
    needs frames. Landing it in the download tree put it beside videos the
    user chose by name with nothing on disk able to tell the two apart -- and
    the handler's own comment already said「the video stays on disk
    afterwards」.
    """

    def _stub(self, monkeypatch, out, video: Path, seen: dict):
        import mfp.pipeline as pipeline
        from mfp.models import FetchResult, FetchResultItem

        manifest = _manifest(post_id="vid1", kind="video")
        batch = pipeline.ProbeBatch()
        batch.outcomes.append(
            pipeline.ProbeOutcome(
                url=POST_URL, platform="instagram", manifest=manifest
            )
        )

        def fake_fetch(*args, ctx, **kwargs):
            seen["post_dir"] = ctx.post_dir
            assert ctx.post_dir is not None, "stack did not open an analysis run"
            landed = Path(ctx.post_dir) / "vid1_00_1080p.mp4"
            landed.parent.mkdir(parents=True, exist_ok=True)
            landed.write_bytes(video.read_bytes())
            return FetchResult(
                ok=True, output_root=str(out),
                items=[
                    FetchResultItem(
                        index=0, status="ok", path=str(landed),
                        bytes=landed.stat().st_size,
                    )
                ],
                budget=FetchResultBudget(
                    platform="instagram", requests_used=1, requests_remaining=119
                ),
            )

        monkeypatch.setattr(pipeline, "probe_urls", lambda *a, **k: batch)
        monkeypatch.setattr(pipeline, "run_fetch", fake_fetch)

    def test_the_working_video_lands_in_an_analysis_run(
        self, tmp_path, monkeypatch
    ) -> None:
        """Asserted at the point production decides, because everything after
        it depends on ffmpeg being installed and on a real video decoding --
        neither of which is what `INV-P1` is about."""
        out = tmp_path / "out"
        source = tmp_path / "clip.mp4"
        source.write_bytes(b"not really a video")
        seen: dict[str, object] = {}
        self._stub(monkeypatch, out, source, seen)

        # The command fails afterwards -- no ffmpeg, no decodable frames --
        # and that is fine: the assertion is about where the transfer was
        # POINTED, which is decided before any of that runs.
        try:
            cli.main(["stack", POST_URL, "--out-root", str(out)])
        except BaseException:  # noqa: BLE001
            pass

        assert seen.get("post_dir") is not None, (
            "run_fetch was never reached, so this test proves nothing"
        )
        assert runs.home(out) in Path(str(seen["post_dir"])).parents
        assert _download_tree_files(out) == []
