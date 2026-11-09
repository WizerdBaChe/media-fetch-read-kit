"""Every child process this product spawns must be told what its stdin is.

Found 2026-08-17, on the merged batch 1 tree. `mfp-sidecar serve
--exit-on-stdin-eof` -- the exact way `electron/sidecar.ts` launches the
packaged server -- runs a watcher thread blocked on `sys.stdin.buffer.read(1)`
so it can notice the shell dying. Under that watcher, every
`yt-dlp --version` probe in `mfp doctor` timed out after 10 s and the report
came back `ok: false, exitCode: 6` with yt-dlp listed as "found but failed to
run". The same binary answers in 0.52 s from a shell, and answers in 0.6 s
from the same sidecar started WITHOUT `--exit-on-stdin-eof`.

Measured, four cells, one variable at a time:

    stdin-eof  drained   yt-dlp   seconds   exitCode
    False      False     OK       0.62      0
    False      True      OK       0.61      0
    True       False     FAIL     10.10     6
    True       True      FAIL     10.11     6   <- how electron launches it

Draining the pipes changes nothing, so this is not the classic unread-pipe
deadlock; the live reader on the inherited handle is what does it.

The test is written against the SOURCE rather than against behaviour on
purpose. The failure only appears under a stdin watcher in a child process,
which no unit test can stage cheaply -- and the property that actually
prevents it ("no spawn site inherits our stdin") is checkable statically, on
every spawn site that exists now and every one added later.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "mfp"

#: Anything that starts a process. `check_output` and `call` are not used
#: today; they are listed so that reaching for one does not quietly bypass
#: this check.
SPAWNERS = {"run", "Popen", "call", "check_call", "check_output"}


#: Modules that do NOT call `subprocess.*` directly but hand it to something
#: else as an injectable default (`runner=subprocess.run`). The AST scan below
#: cannot see the eventual call, so each one is named here against the test
#: that does check it. A new entry appearing without a test is a silent gap,
#: which is why the mapping is asserted rather than merely documented.
INDIRECT_SPAWNERS = {
    "download.py": "test_the_muxer_tells_ffmpeg_its_stdin_is_empty",
}


def _is_subprocess_attr(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr in SPAWNERS
        and isinstance(node.value, ast.Name)
        and node.value.id == "subprocess"
    )


def _scan() -> tuple[list[tuple[Path, ast.Call]], set[str]]:
    """(direct calls, files that only *reference* a spawner)."""
    calls: list[tuple[Path, ast.Call]] = []
    indirect: set[str] = set()

    for path in sorted(SRC.rglob("*.py")):
        # utf-8-sig, so a stray BOM makes `test_no_source_file_carries_a_bom`
        # fail on its own terms instead of collapsing this scan into a
        # collection error -- which is how a guard silently stops guarding.
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        called = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _is_subprocess_attr(node.func):
                calls.append((path, node))
                called.add(id(node.func))
        for node in ast.walk(tree):
            # A reference that is not the callee of a call: it is being passed
            # somewhere, and the real invocation is out of this scan's reach.
            if _is_subprocess_attr(node) and id(node) not in called:
                indirect.add(path.name)

    return calls, indirect


def _spawn_calls() -> list[tuple[Path, ast.Call]]:
    return _scan()[0]


def test_the_scan_finds_the_spawn_sites_it_is_meant_to_guard() -> None:
    """A positive control. A scanner that silently matches nothing passes.

    This is not decoration: the first version of this file scanned only for
    `ast.Call` nodes and would have reported every spawn site safe while never
    once looking at the ffmpeg mux, whose runner arrives as a default argument
    (`runner=subprocess.run`) and is called through a local name.
    """
    calls, indirect = _scan()
    files = {path.name for path, _ in calls}

    assert {"doctor.py", "ytdlp.py", "capture.py", "adapter.py"} <= files, files
    assert len(calls) >= 4, f"expected at least 4 direct spawn sites, got {len(calls)}"

    # Every indirect spawner must be named above, and its named test must exist.
    unaccounted = indirect - set(INDIRECT_SPAWNERS)
    assert unaccounted == set(), (
        f"{sorted(unaccounted)} pass subprocess.run/Popen somewhere this scan "
        "cannot follow. Add an entry to INDIRECT_SPAWNERS naming the test that "
        "checks the eventual call's stdin."
    )
    for module, test_name in INDIRECT_SPAWNERS.items():
        assert module in indirect, f"{module} no longer injects a spawner"
        assert test_name in globals(), f"{test_name} is named but does not exist"


def test_the_muxer_tells_ffmpeg_its_stdin_is_empty(tmp_path) -> None:
    """`download.mux_streams` takes its runner by injection, so the AST scan
    above cannot see the call. ffmpeg reads stdin for interactive commands."""
    import subprocess

    from mfp.download import mux_streams

    seen: dict[str, object] = {}

    def runner(argv, **kwargs):
        seen.update(kwargs)
        Path(argv[-1]).write_bytes(b"muxed")

        class Completed:
            returncode = 0
            stderr = ""

        return Completed()

    mux_streams(
        tmp_path / "v", tmp_path / "a", tmp_path / "out.mp4",
        ffmpeg="C:/ff.exe", runner=runner,
    )

    assert seen["stdin"] is subprocess.DEVNULL


@pytest.mark.parametrize(
    "path,call",
    [pytest.param(p, c, id=f"{p.name}:{c.lineno}") for p, c in _spawn_calls()],
)
def test_every_spawn_site_states_its_stdin(path: Path, call: ast.Call) -> None:
    keywords = {kw.arg for kw in call.keywords}
    assert "stdin" in keywords, (
        f"{path.relative_to(SRC.parent.parent)}:{call.lineno} spawns a child "
        "without saying what its stdin is, so it inherits ours. Under "
        "`serve --exit-on-stdin-eof` that is a hang -- pass "
        "stdin=subprocess.DEVNULL (or an explicit pipe if the child really "
        "needs input)."
    )


# --- source hygiene that the scan above depends on --------------------------


def test_no_source_file_carries_a_utf8_bom() -> None:
    """A BOM is invisible in an editor and fatal to `ast.parse`.

    Kept next to the spawn-site scan because it is what makes that scan
    trustworthy: a BOM'd file turns the scan into a collection error, and the
    tempting repair -- wrapping the parse in try/except -- would leave every
    spawn site in that file unchecked while the suite stayed green.

    Three of these were self-inflicted on 2026-08-17 by PowerShell 5.1, whose
    `Set-Content -Encoding utf8` writes a BOM (`utf8NoBOM` is PS 7+ only). One
    (`tests/unit/test_server_api.py`) predated that and had been sitting in
    `main`.
    """
    import subprocess

    repo = SRC.parents[1]
    tracked = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "*.py"],
        capture_output=True, text=True, check=True,
    ).stdout.split()

    offenders = []
    for rel in tracked:
        path = repo / rel
        if path.is_file():
            with path.open("rb") as fh:
                if fh.read(3) == b"\xef\xbb\xbf":
                    offenders.append(rel)

    assert offenders == [], (
        f"UTF-8 BOM in {offenders}. On Windows this usually comes from "
        "`Set-Content -Encoding utf8` in PowerShell 5.1; write files with the "
        "editor tooling, or use `[IO.File]::WriteAllText` with a BOM-less "
        "UTF8Encoding."
    )


def test_the_doctor_runner_passes_devnull_and_not_merely_something() -> None:
    """`stdin=` satisfying the AST check is not the same as stdin being safe."""
    import subprocess
    from unittest.mock import patch

    from mfp.doctor import _default_runner

    with patch("subprocess.run") as run:
        _default_runner(["anything", "--version"])

    assert run.call_args.kwargs["stdin"] is subprocess.DEVNULL
