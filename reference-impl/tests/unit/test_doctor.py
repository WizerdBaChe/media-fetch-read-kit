"""Tests for `mfp.doctor` (PSM Batch 1 core M1 acceptance, §12).

Chrome detection is tested purely against the filesystem/env vars this
module reads -- Chrome is never launched here, matching the module's own
hard rule. Subprocess-invoking checks (yt-dlp/ffmpeg) use an
injected fake runner so no real binaries are spawned.
"""

from __future__ import annotations

import os.path
import subprocess
import sys
from pathlib import Path

import pytest

from mfp import doctor
from mfp.config import AppConfig, BinariesConfig, ChromeConfig
from mfp.doctor import (
    DepsLockEntry,
    _parse_ffmpeg_version,
    _parse_first_line,
    _parse_version_tuple,
    _version_status,
    check_chrome,
    default_chrome_profile_dir,
    default_deps_lock_path,
    find_chrome_executable,
    get_chrome_version,
    is_default_chrome_profile_dir,
    is_inside_default_chrome_profile_dir,
    load_deps_lock,
    resolve_chrome_profile_dir,
    run_doctor,
)


def _fake_runner(stdout: str = "", stderr: str = "", returncode: int = 0):
    def runner(argv: list[str]) -> "subprocess.CompletedProcess[str]":
        return subprocess.CompletedProcess(argv, returncode, stdout=stdout, stderr=stderr)

    return runner


def _raising_runner(exc: Exception):
    def runner(argv: list[str]) -> "subprocess.CompletedProcess[str]":
        raise exc

    return runner


# --- version string parsing ---------------------------------------------------


def test_parse_first_line_basic() -> None:
    assert _parse_first_line("2024.01.01\n") == "2024.01.01"


def test_parse_first_line_empty_returns_none() -> None:
    assert _parse_first_line("") is None
    assert _parse_first_line("   \n  ") is None


def test_parse_ffmpeg_version_extracts_from_banner() -> None:
    banner = "ffmpeg version 6.1.1-full_build-www.gyan.dev Copyright (c) 2000-2023"
    assert _parse_ffmpeg_version(banner) == "6.1.1-full_build-www.gyan.dev"


def test_parse_ffmpeg_version_falls_back_to_first_line() -> None:
    assert _parse_ffmpeg_version("unexpected output") == "unexpected output"


# --- subprocess-backed binary checks -----------------------------------------


#: Checks that are NOT a `BinariesConfig` path probed with `--version`, and
#: so are outside every claim below about pinned binaries. Each is here for
#: its own reason, and the reason is what stops this becoming a list of
#: whatever happens to fail:
#:
#:   chrome              found on the filesystem/registry, never launched
#:   javascript-runtime  yt-dlp's dependency, discovered on PATH
NOT_A_PINNED_BINARY = frozenset({"chrome", "javascript-runtime"})


def test_run_doctor_reports_ok_for_all_binaries_when_found_and_versioned(tmp_path) -> None:
    yt_dlp_exe = tmp_path / "yt-dlp.exe"
    yt_dlp_exe.write_text("", encoding="utf-8")
    config = AppConfig(binaries=BinariesConfig(yt_dlp=str(yt_dlp_exe), gallery_dl=str(yt_dlp_exe), ffmpeg=str(yt_dlp_exe)))
    report = run_doctor(config, runner=_fake_runner(stdout="1.2.3\n"))
    binaries = [c for c in report.checks if c.name not in NOT_A_PINNED_BINARY]
    assert binaries, "the filter removed everything -- nothing was checked"
    assert all(c.ok for c in binaries)
    assert all(c.version == "1.2.3" for c in binaries)


def test_run_doctor_reports_dependency_missing_when_not_found(tmp_path) -> None:
    config = AppConfig(
        binaries=BinariesConfig(yt_dlp="C:/does/not/exist/yt-dlp.exe", gallery_dl=None, ffmpeg=None)
    )
    report = run_doctor(config, runner=_fake_runner())
    yt_dlp_check = next(c for c in report.checks if c.name == "yt-dlp")
    # configured_path is used as-is (no shutil.which fallback once an
    # override is given) and the runner will raise FileNotFoundError-style
    # OSError when invoked against a nonexistent path.
    assert yt_dlp_check.found is True  # configured path is trusted as "found"
    assert report.exit_code == 6


def test_check_subprocess_binary_handles_runner_exception(tmp_path) -> None:
    exe = tmp_path / "yt-dlp.exe"
    exe.write_text("", encoding="utf-8")
    config = AppConfig(binaries=BinariesConfig(yt_dlp=str(exe)))
    report = run_doctor(config, runner=_raising_runner(OSError("boom")))
    yt_dlp_check = next(c for c in report.checks if c.name == "yt-dlp")
    assert yt_dlp_check.ok is False
    assert yt_dlp_check.error_code == "dependency_missing"
    assert "boom" in yt_dlp_check.detail


def test_check_subprocess_binary_nonzero_exit_is_not_ok(tmp_path) -> None:
    exe = tmp_path / "yt-dlp.exe"
    exe.write_text("", encoding="utf-8")
    config = AppConfig(binaries=BinariesConfig(yt_dlp=str(exe)))
    report = run_doctor(config, runner=_fake_runner(stdout="", returncode=1))
    yt_dlp_check = next(c for c in report.checks if c.name == "yt-dlp")
    assert yt_dlp_check.ok is False


def test_run_doctor_overall_ok_true_only_when_every_check_passes(tmp_path) -> None:
    exe = tmp_path / "bin.exe"
    exe.write_text("", encoding="utf-8")
    config = AppConfig(binaries=BinariesConfig(yt_dlp=str(exe), gallery_dl=str(exe), ffmpeg=str(exe)))
    report = run_doctor(config, runner=_fake_runner(stdout="1.0\n"))
    # REQUIRED checks, which is what `run_doctor` computes and what R6-5
    # ruled: an optional dependency being absent must not turn the report
    # red. Written as `for c in report.checks` until 2026-08-27, which
    # agreed with this only while every optional check happened to pass.
    assert report.ok == all(c.ok for c in report.checks if c.required)


# --- Chrome detection (filesystem/registry only, never launched) ------------


def test_find_chrome_executable_via_configured_path(tmp_path) -> None:
    fake_chrome = tmp_path / "chrome.exe"
    fake_chrome.write_text("", encoding="utf-8")
    config = ChromeConfig(executable_path=str(fake_chrome))
    assert find_chrome_executable(config) == fake_chrome


def test_find_chrome_executable_configured_path_missing_falls_through(tmp_path) -> None:
    config = ChromeConfig(executable_path=str(tmp_path / "nonexistent-chrome.exe"))
    # Should not raise; falls through to registry/common-path search (may
    # find a real system Chrome or return None -- either way, no crash and
    # no attempt to execute anything).
    find_chrome_executable(config)  # smoke test: must not raise


def test_get_chrome_version_from_versioned_subdirectory(tmp_path) -> None:
    app_dir = tmp_path / "Application"
    app_dir.mkdir()
    (app_dir / "120.0.6099.129").mkdir()
    (app_dir / "121.0.6167.85").mkdir()  # newer -- must be picked
    (app_dir / "not-a-version").mkdir()  # must be ignored
    fake_chrome = app_dir / "chrome.exe"
    fake_chrome.write_text("", encoding="utf-8")

    version = get_chrome_version(fake_chrome)
    assert version == "121.0.6167.85"


def test_get_chrome_version_returns_none_when_no_version_dir_or_registry(tmp_path) -> None:
    app_dir = tmp_path / "Application"
    app_dir.mkdir()
    fake_chrome = app_dir / "chrome.exe"
    fake_chrome.write_text("", encoding="utf-8")
    # No versioned subdirectory present; registry fallback may or may not
    # exist on this machine, so only assert the call does not raise/crash
    # and does not execute chrome.exe.
    get_chrome_version(fake_chrome)


def test_default_chrome_profile_dir_uses_localappdata(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    expected = tmp_path / "Google" / "Chrome" / "User Data"
    assert default_chrome_profile_dir() == expected


def test_resolve_chrome_profile_dir_uses_configured_value(tmp_path) -> None:
    config = ChromeConfig(profile_dir=str(tmp_path / "my-profile"))
    assert resolve_chrome_profile_dir(config) == tmp_path / "my-profile"


def test_resolve_chrome_profile_dir_null_defaults_under_appdata(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    config = ChromeConfig(profile_dir=None)
    result = resolve_chrome_profile_dir(config)
    assert result == tmp_path / "media-fetch-pipeline" / "chrome-profile"


def test_is_default_chrome_profile_dir_true_for_exact_match(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    default_dir = tmp_path / "Google" / "Chrome" / "User Data"
    assert is_default_chrome_profile_dir(default_dir) is True


def test_is_default_chrome_profile_dir_false_for_dedicated_profile(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    dedicated = tmp_path / "media-fetch-pipeline" / "chrome-profile"
    assert is_default_chrome_profile_dir(dedicated) is False


def test_check_chrome_rejects_default_profile_dir_with_exit_6(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    default_dir = tmp_path / "Google" / "Chrome" / "User Data"
    config = ChromeConfig(profile_dir=str(default_dir))
    check = check_chrome(config)
    assert check.ok is False
    assert check.error_code == "chrome_default_profile"


def test_check_chrome_rejects_a_dir_inside_the_real_profile(monkeypatch, tmp_path) -> None:
    """`...\\User Data\\Default` is not the default user-data dir, so Chrome
    would launch and work -- while building a nested profile inside the user's
    live browser data. doctor has to say so, because `capture` refuses it: a
    check that reports OK for something the tool then rejects sends the user
    looking in the wrong place."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    inside = tmp_path / "Google" / "Chrome" / "User Data" / "Default"
    check = check_chrome(ChromeConfig(profile_dir=str(inside)))
    assert check.ok is False
    assert check.error_code == "chrome_default_profile"
    assert "inside" in check.detail


@pytest.mark.parametrize(
    "predicate",
    [is_default_chrome_profile_dir, is_inside_default_chrome_profile_dir],
)
def test_an_unresolvable_path_is_not_claimed_to_be_the_default(monkeypatch, predicate) -> None:
    """Both predicates gate a refusal, so an OS error while resolving must
    answer "no" rather than propagate -- `doctor` exists to report problems,
    not to become one."""
    def boom(_path):
        raise OSError("the volume is gone")

    monkeypatch.setattr(os.path, "realpath", boom)
    assert predicate(Path(r"C:\anything")) is False


def test_check_chrome_accepts_dedicated_profile_dir(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "nonexistent-pf"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "nonexistent-pf86"))

    app_dir = tmp_path / "chrome-install"
    app_dir.mkdir()
    fake_chrome = app_dir / "chrome.exe"
    fake_chrome.write_text("", encoding="utf-8")
    (app_dir / "121.0.0.1").mkdir()

    config = ChromeConfig(
        executable_path=str(fake_chrome),
        profile_dir=str(tmp_path / "media-fetch-pipeline" / "chrome-profile"),
    )
    check = check_chrome(config)
    assert check.ok is True
    assert check.path == str(fake_chrome)
    assert check.version == "121.0.0.1"


# --- deps.lock.json plumbing (PSM §3; enforcement lands with M7) -----------


def test_default_deps_lock_path_resolves_to_repo_root_file() -> None:
    path = default_deps_lock_path()
    assert path.name == "deps.lock.json"
    assert path.is_file()


# --- the frozen branch (G6 §9.1) -------------------------------------------
#
# The dev walk above is two levels up from `src/mfp/doctor.py`, which is
# correct in a checkout and meaningless inside a PyInstaller build: it lands
# somewhere in the unpack directory and finds nothing. Doctor then reported
# `versionStatus: null` for every binary while looking exactly like a project
# that had pinned nothing -- a wrong answer in the shape of a right one.
#
# G6 ships `deps.lock.json` as an electron-builder `extraResources` entry, so
# at runtime it is a SIBLING of the exe's parent directory:
#
#   resources/deps.lock.json
#   resources/sidecar/mfp-sidecar.exe


class TestFrozenDepsLockPath:
    def test_the_dev_walk_is_used_when_the_process_is_not_frozen(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delattr(sys, "frozen", raising=False)
        assert default_deps_lock_path().parent.name != "resources"

    def test_a_frozen_build_finds_the_lock_beside_the_executable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        resources = tmp_path / "resources"
        (resources / "sidecar").mkdir(parents=True)
        lock = resources / "deps.lock.json"
        lock.write_text('{"schemaVersion": 1}', encoding="utf-8")
        exe = resources / "sidecar" / "mfp-sidecar.exe"
        exe.write_bytes(b"MZ")

        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", str(exe))
        monkeypatch.delattr(sys, "_MEIPASS", raising=False)

        assert default_deps_lock_path() == lock

    def test_a_frozen_build_also_looks_in_the_onefile_unpack_dir(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`--add-data` puts files in `sys._MEIPASS`, so a future switch from
        extraResources to --add-data must not silently stop working."""
        meipass = tmp_path / "_MEI12345"
        meipass.mkdir()
        lock = meipass / "deps.lock.json"
        lock.write_text('{"schemaVersion": 1}', encoding="utf-8")

        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
        monkeypatch.setattr(sys, "executable", str(tmp_path / "elsewhere" / "mfp-sidecar.exe"))

        assert default_deps_lock_path() == lock

    def test_a_frozen_build_with_no_lock_anywhere_degrades_rather_than_crashing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Batch 1's contract: a missing lock file is a Doctor-accuracy
        degradation, never an exception."""
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.delattr(sys, "_MEIPASS", raising=False)
        monkeypatch.setattr(sys, "executable", str(tmp_path / "nowhere" / "mfp-sidecar.exe"))

        path = default_deps_lock_path()
        assert path.name == "deps.lock.json"
        assert load_deps_lock(tmp_path / "absent.json") is None

    def test_the_real_packaged_layout_is_what_is_being_asserted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Guards the two tests above from passing vacuously: it reproduces
        the exact electron-builder layout named in `electron/package.json`
        (`extraResources: ../deps.lock.json -> deps.lock.json`) and reads a
        real value back out through `load_deps_lock`."""
        resources = tmp_path / "resources"
        (resources / "sidecar").mkdir(parents=True)
        (resources / "deps.lock.json").write_text(
            '{"schemaVersion": 1, "ytDlp": {"minVersion": "2026.01.01"}}', encoding="utf-8"
        )

        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.delattr(sys, "_MEIPASS", raising=False)
        monkeypatch.setattr(sys, "executable", str(resources / "sidecar" / "mfp-sidecar.exe"))

        lock = load_deps_lock()
        assert lock is not None
        assert lock.yt_dlp.min_version == "2026.01.01"


def test_load_deps_lock_reads_the_real_repo_file() -> None:
    lock = load_deps_lock()
    assert lock is not None
    assert lock.schema_version == 1
    # The yt-dlp floor is no longer null. Set 2026-08-19 to the version
    # measured to restore YouTube: 2026.07.04 returned 403 on every format
    # even with a JS runtime reachable, 2026.08.18 transferred the full DASH
    # ladder with no runtime at all. This assertion exists so the floor
    # cannot be silently dropped back to null -- the mechanism sat unused
    # from M7 until something finally fed it.
    assert lock.yt_dlp.min_version == "2026.08.18"
    assert lock.yt_dlp.pinned_version is None
    assert lock.gallery_dl.pinned_version is None
    assert lock.ffmpeg.pinned_version is None


def test_load_deps_lock_missing_file_returns_none(tmp_path) -> None:
    assert load_deps_lock(tmp_path / "does-not-exist.json") is None


def test_load_deps_lock_corrupt_file_returns_none(tmp_path) -> None:
    path = tmp_path / "deps.lock.json"
    path.write_text("{ not valid json", encoding="utf-8")
    assert load_deps_lock(path) is None


def test_load_deps_lock_reads_custom_pinned_values(tmp_path) -> None:
    path = tmp_path / "deps.lock.json"
    path.write_text(
        '{"schemaVersion": 1, "ytDlp": {"pinnedVersion": "2024.01.01", "minVersion": "2024.01.01"}, '
        '"galleryDl": {}, "ffmpeg": {}}',
        encoding="utf-8",
    )
    lock = load_deps_lock(path)
    assert lock is not None
    assert lock.yt_dlp.pinned_version == "2024.01.01"
    assert lock.yt_dlp.min_version == "2024.01.01"


def test_parse_version_tuple_extracts_leading_numeric_segments() -> None:
    assert _parse_version_tuple("2024.01.01") == (2024, 1, 1)
    assert _parse_version_tuple("6.1.1-full_build-www.gyan.dev") == (6, 1, 1)
    assert _parse_version_tuple("v1.2.3") == (1, 2, 3)


def test_parse_version_tuple_returns_none_for_unparseable_string() -> None:
    assert _parse_version_tuple("unknown") is None
    assert _parse_version_tuple("") is None


VERSION_STATUS_CASES = [
    pytest.param(None, None, None, id="no-lock-entry-is-none"),
    pytest.param("1.2.3", DepsLockEntry(), "unpinned", id="both-null-is-unpinned"),
    pytest.param(
        "1.2.3", DepsLockEntry(pinned_version="1.0.0"), "unpinned", id="pinned-only-no-floor-is-unpinned"
    ),
    pytest.param(
        "1.5.0", DepsLockEntry(min_version="1.2.3"), "ok", id="detected-above-minimum-is-ok"
    ),
    pytest.param(
        "1.2.3", DepsLockEntry(min_version="1.2.3"), "ok", id="detected-equal-to-minimum-is-ok"
    ),
    pytest.param(
        "1.0.0", DepsLockEntry(min_version="1.2.3"), "below_minimum", id="detected-below-minimum"
    ),
    pytest.param(None, DepsLockEntry(min_version="1.2.3"), "unknown", id="no-detected-version-is-unknown"),
    pytest.param(
        "not-a-version", DepsLockEntry(min_version="1.2.3"), "unknown", id="unparseable-detected-is-unknown"
    ),
    pytest.param(
        "1.2.3", DepsLockEntry(min_version="not-a-version"), "unknown", id="unparseable-minimum-is-unknown"
    ),
]


@pytest.mark.parametrize("detected_version, entry, expected", VERSION_STATUS_CASES)
def test_version_status_table(detected_version, entry, expected) -> None:
    assert _version_status(detected_version, entry) == expected


def test_run_doctor_reports_unpinned_when_lock_file_has_no_min_versions(tmp_path) -> None:
    lock_path = tmp_path / "deps.lock.json"
    lock_path.write_text(
        '{"schemaVersion": 1, "ytDlp": {}, "galleryDl": {}, "ffmpeg": {}}', encoding="utf-8"
    )
    exe = tmp_path / "bin.exe"
    exe.write_text("", encoding="utf-8")
    config = AppConfig(binaries=BinariesConfig(yt_dlp=str(exe), gallery_dl=str(exe), ffmpeg=str(exe)))
    report = run_doctor(config, runner=_fake_runner(stdout="1.0.0\n"), deps_lock_path=lock_path)

    for check in report.checks:
        # None of these has a deps.lock row, and none should: the lock pins
        # the three binaries this build invokes. A JS engine is yt-dlp's
        # dependency rather than ours, and the recognition engine is a
        # separate install this product does not ship at all.
        if check.name in NOT_A_PINNED_BINARY:
            assert check.version_status is None
        else:
            assert check.version_status == "unpinned"


def test_run_doctor_reports_below_minimum_when_pinned_floor_not_met(tmp_path) -> None:
    lock_path = tmp_path / "deps.lock.json"
    lock_path.write_text(
        '{"schemaVersion": 1, "ytDlp": {"minVersion": "9999.1.1"}, "galleryDl": {}, "ffmpeg": {}}',
        encoding="utf-8",
    )
    exe = tmp_path / "yt-dlp.exe"
    exe.write_text("", encoding="utf-8")
    config = AppConfig(binaries=BinariesConfig(yt_dlp=str(exe)))
    report = run_doctor(config, runner=_fake_runner(stdout="2024.01.01\n"), deps_lock_path=lock_path)

    yt_dlp_check = next(c for c in report.checks if c.name == "yt-dlp")
    assert yt_dlp_check.version_status == "below_minimum"
    # Report-only in this milestone: a below-minimum version does not by
    # itself flip `ok` to False (enforcement lands with M7).
    assert yt_dlp_check.ok is True


def test_run_doctor_missing_deps_lock_file_reports_none_status_not_crash(tmp_path) -> None:
    exe = tmp_path / "bin.exe"
    exe.write_text("", encoding="utf-8")
    config = AppConfig(binaries=BinariesConfig(yt_dlp=str(exe), gallery_dl=str(exe), ffmpeg=str(exe)))
    report = run_doctor(
        config, runner=_fake_runner(stdout="1.0.0\n"), deps_lock_path=tmp_path / "nonexistent.json"
    )
    for check in report.checks:
        assert check.version_status is None


# --- required vs optional dependencies (R6-5) ---------------------------------


def _all_missing_config() -> AppConfig:
    """Nothing configured and nothing on PATH: every check fails."""
    return AppConfig(
        binaries=BinariesConfig(yt_dlp=None, gallery_dl=None, ffmpeg=None),
        chrome=ChromeConfig(executable_path="C:/does/not/exist/chrome.exe"),
    )


def test_one_check_is_optional_and_for_its_own_reason() -> None:
    """javascript-runtime: only YouTube needs one, so a machine that fetches
    Instagram all day should not be shown a red `doctor` over it (O-11).
    """
    report = run_doctor(_all_missing_config(), runner=_raising_runner(OSError("nope")))
    by_name = {check.name: check.required for check in report.checks}
    assert by_name == {
        "yt-dlp": True,
        "ffmpeg": True,
        "javascript-runtime": False,
        "chrome": True,
    }


def test_a_missing_optional_dependency_does_not_fail_the_report(tmp_path) -> None:
    """R6-5: `doctor` said "one or more checks failed" solely because an
    optional tool was absent. A report that goes red for something the product
    does not need teaches the reader to ignore it.

    Carried by javascript-runtime now that gallery-dl is not checked at all.
    The rule is about the OPTIONAL/REQUIRED split, not about which binary
    happened to demonstrate it.
    """
    exe = tmp_path / "tool.exe"
    exe.write_text("", encoding="utf-8")
    chrome = tmp_path / "chrome.exe"
    chrome.write_text("", encoding="utf-8")
    config = AppConfig(
        binaries=BinariesConfig(yt_dlp=str(exe), ffmpeg=str(exe)),
        chrome=ChromeConfig(executable_path=str(chrome)),
    )

    answers = _fake_runner(stdout="1.2.3\n")

    def runner(argv, **kwargs):
        # The configured binaries answer; the JavaScript engines are absent,
        # so exactly one optional check fails and every required one passes.
        if Path(argv[0]).stem.lower() in {"node", "deno", "bun"}:
            raise OSError("nope")
        return answers(argv, **kwargs)

    report = run_doctor(config, runner=runner)
    js = next(c for c in report.checks if c.name == "javascript-runtime")

    assert js.ok is False  # still reported, not hidden
    assert js.required is False
    assert report.ok is True
    assert report.exit_code == 0


def test_gallery_dl_is_not_checked_at_all(tmp_path) -> None:
    """It was designed in as the image-first engine, then abandoned -- `cli.py`
    refuses `--platform gallerydl` and nothing in the product invokes it. The
    row saying 「未安裝（選用）」 told every user they were missing something
    that would do nothing for them if they installed it (report 2026-08-30).

    The three conditions for bringing it back are in `REQUIRED_BINARIES`.
    """
    exe = tmp_path / "tool.exe"
    exe.write_text("", encoding="utf-8")
    config = AppConfig(
        binaries=BinariesConfig(yt_dlp=str(exe), gallery_dl=str(exe), ffmpeg=str(exe))
    )

    report = run_doctor(config, runner=_fake_runner(stdout="1.2.3\n"))

    # Configured AND present, and still not reported: the absence is a
    # decision, not a side effect of nobody having it installed.
    assert [c.name for c in report.checks if "gallery" in c.name] == []


def test_a_missing_required_dependency_still_fails_the_report(tmp_path) -> None:
    """The other half of the same rule: relaxing the optional case must not
    relax the required one."""
    report = run_doctor(_all_missing_config(), runner=_raising_runner(OSError("nope")))
    assert report.ok is False
    assert report.exit_code == 6


# --- O-11: the JavaScript engine yt-dlp needs for YouTube -------------------


def test_a_javascript_engine_is_reported_when_one_is_installed(tmp_path, monkeypatch) -> None:
    engine = tmp_path / "deno.exe"
    engine.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        doctor.shutil, "which", lambda name: str(engine) if name == "deno" else None
    )

    check = doctor.check_js_runtime(_fake_runner(stdout="deno 2.9.5\n"))

    assert check.name == "javascript-runtime"
    assert check.ok and check.found
    assert check.version == "deno 2.9.5"


def test_the_detail_does_not_overstate_what_a_runtime_buys(tmp_path, monkeypatch) -> None:
    """Rewritten 2026-08-19; the previous version asserted a wrong finding.

    It required the detail to say a runtime was "necessary but not
    sufficient" for YouTube. Crossing the two variables showed a runtime is
    not necessary either: yt-dlp 2026.08.18 with NO runtime transferred the
    full DASH ladder, while 2026.07.04 with node reachable returned 403 on
    everything. What a runtime actually adds is the progressive single-file
    formats, so that is what the detail must claim -- no more.
    """
    engine = tmp_path / "deno.exe"
    engine.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        doctor.shutil, "which", lambda name: str(engine) if name == "deno" else None
    )

    detail = doctor.check_js_runtime(_fake_runner(stdout="deno 2.9.5\n")).detail or ""

    assert "progressive" in detail
    assert "do not need it" in detail
    # The old claim must not come back: it would send a user installing an
    # engine to fix a version problem.
    assert "not sufficient" not in detail


def test_a_non_deno_engine_says_yt_dlp_will_not_use_it_by_itself(tmp_path, monkeypatch) -> None:
    """The false pass this check used to give.

    node on PATH satisfied the check, but yt-dlp auto-enables only deno --
    so `doctor` reported a green row for a runtime yt-dlp would never call.
    """
    engine = tmp_path / "node.exe"
    engine.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        doctor.shutil, "which", lambda name: str(engine) if name == "node" else None
    )

    detail = doctor.check_js_runtime(_fake_runner(stdout="v24.14.1\n")).detail or ""

    assert "--js-runtimes" in detail
    assert "only deno" in detail


def test_a_missing_engine_is_named_without_failing_the_report(monkeypatch) -> None:
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)

    check = doctor.check_js_runtime(_fake_runner(stdout=""))

    assert not check.ok and not check.found
    assert check.error_code == "dependency_missing"
    # The user asked whether their Java 8 runtime counted. It does not, and
    # the answer belongs where they will look next.
    assert "Java" in (check.detail or "")
    for engine in doctor.JS_RUNTIMES:
        assert engine in (check.detail or "")
