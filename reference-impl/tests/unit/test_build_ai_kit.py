"""The AI kit zip (`scripts/build_ai_kit.py`): what ships, and the gate on it.

Rungs: the check is rung 0 per defect shape, each with the build that must
pass beside the tampered build that must fail; the content scan is rung 1
over every text entry of a real build. The START-HERE step-0 command is run
as written, under Windows PowerShell 5.1, against a real extracted zip.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_ai_kit", ROOT / "scripts" / "build_ai_kit.py")
bk = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(bk)

sys.path.insert(0, str(Path(__file__).parent))
from test_post_brief_kit import personal_hits  # noqa: E402

SETUP_NAME = "media-fetch-pipeline-9.9.9-setup.exe"


@pytest.fixture
def setup_exe(tmp_path: Path) -> Path:
    path = tmp_path / SETUP_NAME
    path.write_bytes(b"MZ" + bytes(range(256)) * 64)
    return path


@pytest.fixture
def built(tmp_path: Path, setup_exe: Path) -> Path:
    return bk.build(setup_exe, tmp_path / "kit.zip")


def rewrite(src: Path, dst: Path, *, replace: dict[str, bytes] | None = None,
            add: dict[str, bytes] | None = None, drop: set[str] | None = None) -> Path:
    """Copy a zip entry by entry, changing only what the test names."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for info in zin.infolist():
            if drop and info.filename in drop:
                continue
            data = (replace or {}).get(info.filename, zin.read(info.filename))
            zout.writestr(info, data)
        for name, data in (add or {}).items():
            zout.writestr(name, data)
    return dst


class TestWhatShips:
    def test_the_zip_root_holds_the_kit_the_installer_and_the_sums(self, built: Path) -> None:
        manifest = bk.kit_manifest()
        with zipfile.ZipFile(built) as zf:
            names = set(zf.namelist())
        assert names == set(manifest["files"]) | {SETUP_NAME, bk.SUMS}
        assert bk.check(built) == []

    def test_two_builds_of_the_same_inputs_are_byte_identical(
        self, tmp_path: Path, setup_exe: Path, built: Path
    ) -> None:
        again = bk.build(setup_exe, tmp_path / "again.zip")
        assert again.read_bytes() == built.read_bytes()

    def test_the_kit_files_are_the_repository_files_byte_for_byte(self, built: Path) -> None:
        with zipfile.ZipFile(built) as zf:
            for name in bk.kit_manifest()["files"]:
                assert zf.read(name) == (bk.KIT_DIR / name).read_bytes(), name

    def test_a_missing_installer_is_refused_and_nothing_is_written(self, tmp_path: Path) -> None:
        out = tmp_path / "kit.zip"
        with pytest.raises(SystemExit, match="installer not found"):
            bk.build(tmp_path / "nope-setup.exe", out)
        assert not out.exists() and not out.with_suffix(".zip.part").exists()

    def test_no_text_entry_carries_anything_only_this_machine_can_read(self, built: Path) -> None:
        with zipfile.ZipFile(built) as zf:
            for name in zf.namelist():
                if name.endswith((".md", ".py", ".json")) or name == bk.SUMS:
                    assert personal_hits(zf.read(name).decode("utf-8")) == [], name


class TestTheCheck:
    """Each defect shape: the untouched build passes, the tampered one names it."""

    def test_a_changed_byte_is_a_digest_mismatch(self, tmp_path: Path, built: Path) -> None:
        bad = rewrite(built, tmp_path / "bad.zip", replace={"SKILL.md": b"tampered"})
        assert bk.check(built) == []
        assert bk.check(bad) == ["digest mismatch: SKILL.md"]

    def test_an_extra_file_is_named(self, tmp_path: Path, built: Path) -> None:
        bad = rewrite(built, tmp_path / "bad.zip", add={"extra.bat": b"echo hi"})
        assert bk.check(bad) == ["in the zip but not in SHA256SUMS: extra.bat"]

    def test_a_missing_file_is_named(self, tmp_path: Path, built: Path) -> None:
        bad = rewrite(built, tmp_path / "bad.zip", drop={"pb.py"})
        assert bk.check(bad) == ["in SHA256SUMS but not in the zip: pb.py"]

    def test_a_missing_sums_file_is_named(self, tmp_path: Path, built: Path) -> None:
        bad = rewrite(built, tmp_path / "bad.zip", drop={bk.SUMS})
        assert bk.check(bad) == ["SHA256SUMS is missing"]

    def test_an_entry_in_a_subfolder_is_refused(self, tmp_path: Path, built: Path) -> None:
        bad = rewrite(built, tmp_path / "bad.zip", add={"../evil.txt": b"x"})
        assert "entry outside the zip root: ../evil.txt" in bk.check(bad)

    def test_the_cli_check_exits_by_the_verdict(self, tmp_path: Path, built: Path) -> None:
        bad = rewrite(built, tmp_path / "bad.zip", replace={"kit.json": b"{}"})
        assert bk.main(["--check", str(built)]) == 0
        assert bk.main(["--check", str(bad)]) == 1


def step0_command() -> str:
    """The PowerShell line START-HERE.md step 0 hands the agent, verbatim."""
    text = (bk.KIT_DIR / "START-HERE.md").read_text(encoding="utf-8")
    block = re.search(r"## 0\. Verify the files.*?```powershell\n(.*?)\n```", text, re.S)
    assert block, "START-HERE.md step 0 lost its PowerShell block"
    return block.group(1)


@pytest.mark.skipif(sys.platform != "win32" or not shutil.which("powershell"),
                    reason="the step-0 command is for Windows PowerShell")
class TestStepZeroAsWritten:
    """Run on what a person actually has: an extracted zip whose names include
    CJK, under Windows PowerShell 5.1, which reads files in the system code page
    unless told otherwise."""

    def run(self, folder: Path) -> str:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", step0_command()],
            cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120)
        return proc.stdout + proc.stderr

    def test_an_intact_zip_prints_nothing(self, tmp_path: Path, built: Path) -> None:
        folder = tmp_path / "x"
        zipfile.ZipFile(built).extractall(folder)
        assert "00_先讀我.md" in [p.name for p in folder.iterdir()]
        assert self.run(folder).strip() == ""

    def test_a_tampered_file_is_named(self, tmp_path: Path, built: Path) -> None:
        folder = tmp_path / "x"
        zipfile.ZipFile(built).extractall(folder)
        (folder / "回報表.md").write_text("tampered", encoding="utf-8")
        assert "MISMATCH 回報表.md" in self.run(folder)
