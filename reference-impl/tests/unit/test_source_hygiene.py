"""Bytes no source file in this repo may contain.

Written as a property of the ASSET rather than as a reminder to whoever is
editing: "this file must never start with a BOM" is checkable, "remember not
to use Set-Content" is only as good as the next person's memory of it.

Both offenders here share a shape. Neither is typed by a human -- each is
written by tooling, on Windows, through an escape that was meant to stay
text. Both are invisible in an editor. And both break a reader that is not
the one you happened to test with:

  BOM  `ast.parse` fails outright; `json.load` fails; `open(..., "utf-8")`
       hands back a first key nobody can match. Four input files were broken
       this way on 2026-08-17, three of them SILENTLY (D-54).
  NUL  the file becomes BINARY to git, grep and diff. The change stops being
       reviewable in the one place a human would look at it. This happened
       to `gui/src/entities/session/model/store.ts` while fixing UAT item
       5-5: a separator written as a backslash-u escape through a script
       arrived as the byte itself.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

#: Every text source git tracks. Extensions rather than "not binary" because
#: the list has to be reviewable: a glob nobody can enumerate is a glob that
#: quietly stops covering things.
SOURCE_GLOBS = ("*.py", "*.ts", "*.tsx", "*.cts", "*.css", "*.json", "*.md")

#: Directories whose contents are CAPTURED, not written. A raw capture is
#: evidence, and the whole value of evidence is that nobody edited it: the
#: BOM on `spike-08`'s `stdout.json` is a fact about the PowerShell that
#: recorded it, and stripping it to make a gate green would be falsifying a
#: record to satisfy a check about source code.
#:
#: Added 2026-09-09, when that evidence moved into the repository and this
#: sweep failed on it. The loosening ships with its own regression case
#: below -- an exclusion that quietly grew to cover `src/` would retire this
#: gate without anyone deleting a line of it.
#:
#: One prefix, and it must stay enumerable. If a second one is ever wanted,
#: the question to ask first is whether that directory really holds captures
#: or whether someone is about to except their own output.
CAPTURED_PREFIXES = ("docs/evidence/",)

BOM = b"\xef\xbb\xbf"
NUL = bytes([0])


def is_checked(rel: str) -> bool:
    """Whether this tracked path is SOURCE this gate rules on."""
    return not rel.startswith(CAPTURED_PREFIXES)


def offending_bytes(blob: bytes) -> str | None:
    """What is wrong with these bytes, or None."""
    if blob.startswith(BOM):
        return "UTF-8 BOM"
    if NUL in blob:
        return "NUL byte"
    return None


def tracked_sources() -> list[str]:
    completed = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", *SOURCE_GLOBS],
        capture_output=True,
        text=True,
        check=True,
    )
    return [rel for rel in completed.stdout.split() if is_checked(rel)]


def test_the_detector_catches_what_it_is_looking_for() -> None:
    """Positive control.

    A sweep that reports "nothing found" is worth exactly as much as the
    evidence that it can find something. Both of these were real files in
    this repo within the last day.
    """
    assert offending_bytes(BOM + b"import os\n") == "UTF-8 BOM"
    assert offending_bytes(b"const key = `a" + NUL + b"b`;\r\n") == "NUL byte"


def test_the_detector_does_not_cry_wolf() -> None:
    """Negative control.

    Non-ASCII text is not an offence -- most of the user-facing strings in
    this project are Chinese, and a check that failed on them would be
    switched off within the hour.
    """
    assert offending_bytes("『開啟檔案位置』\r\n".encode()) is None
    assert offending_bytes(b"") is None
    assert offending_bytes(b"# -*- coding: utf-8 -*-\n") is None


def test_the_sweep_is_actually_looking_at_files() -> None:
    """The failure mode this guards is a glob that matches nothing: the
    sweep below would then pass by inspecting zero files."""
    tracked = tracked_sources()
    assert len(tracked) > 100, f"only {len(tracked)} tracked sources -- check SOURCE_GLOBS"
    suffixes = {Path(rel).suffix for rel in tracked}
    assert {".py", ".ts", ".tsx", ".css"} <= suffixes, suffixes


def test_the_capture_exclusion_covers_captures_and_nothing_else() -> None:
    """The regression case for the 2026-09-09 loosening.

    `CAPTURED_PREFIXES` is the only way a tracked file can now escape this
    sweep, so it gets both controls the exclusion could fail: it must let a
    capture through, and it must NOT let anything that lives where source
    lives through. Without this, widening the prefix to `docs/` -- or to
    `src/`, which is one careless commit away -- would retire the gate with
    nobody deleting a line of it.
    """
    assert not is_checked("docs/evidence/spike-08-loop-baseline-2026-09-08/x.json")
    for still_checked in (
        "src/mfp/runs.py",
        "gui/src/shared/api/types.ts",
        "tools/state-model/model.json",
        "docs/uat-INDEX.md",
        "docs/evidence-notes.md",   # not the directory: a near-miss on the prefix
    ):
        assert is_checked(still_checked), still_checked

    # And the escape hatch stays small enough to read.
    assert len(CAPTURED_PREFIXES) == 1, CAPTURED_PREFIXES

    # The sweep still sees the file the exclusion was written for, and that
    # file still carries the byte -- so this is a live exemption, not a
    # description of something that stopped being true.
    captured = REPO / "docs/evidence/spike-08-loop-baseline-2026-09-08/baseline-8c79f4c/stdout.json"
    if captured.is_file():
        assert offending_bytes(captured.read_bytes()) == "UTF-8 BOM"


def test_no_tracked_source_carries_a_bom_or_a_nul() -> None:
    offenders = {}
    for rel in tracked_sources():
        path = REPO / rel
        if not path.is_file():
            continue
        reason = offending_bytes(path.read_bytes())
        if reason is not None:
            offenders[rel] = reason

    assert offenders == {}, (
        f"{offenders}\n"
        "A BOM on Windows usually comes from PowerShell 5.1's "
        "`Set-Content -Encoding utf8` (`utf8NoBOM` is PS 7+); write with "
        "`[IO.File]::WriteAllText(path, text, (New-Object Text.UTF8Encoding $false))`. "
        "A NUL comes from a backslash escape that was meant to stay text and "
        "was interpreted one layer too early."
    )
