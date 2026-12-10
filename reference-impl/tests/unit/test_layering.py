"""`INV-P9` as an import graph, not a habit.

Ruling R9 (2026-09-01):「mfp本身不應該繼續過度膨脹了，功能可以加，但維持
輕量跟正確的分級才是重點，不該是一站式塞滿其他完整工具。」

A rule like that cannot live in a review note. What makes a tool a one-stop
shop is not one bad commit but a hundred reasonable ones, each adding a
reference that seemed local at the time -- so the boundary is written here as
a property of the tree, where crossing it fails the build.

**The measurement that produced the rule** (2026-09-01): 19 verbs, of which 8
are core and one of those is a development aid. The 逐字稿 family alone is 7
verbs and ~5,866 lines against `download.py`'s 1,307 -- 4.5x the size of what
mfp actually is. Nothing was wrong with any single step of that.

The direction is the whole rule: an extension may lean on core all it likes;
core may not know an extension exists. Core is what a URL-to-files tool needs
and nothing else, which is also the list a standalone tool would depend on if
it were extracted tomorrow (D-146, the brief tool).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "mfp"

#: What `mfp` IS: take a URL, produce files, know where they went, and stay
#: usable by whatever comes next. `runs` and `index` are here because a store
#: is core infrastructure -- like a filesystem, it holds what tools produce
#: without knowing what any of them are.
CORE = {
    "budget", "config", "download", "errors", "index", "inputs", "logs",
    "models", "naming", "pipeline", "policy", "redact", "runs", "winpath",
    # `toolchain` is core for the same reason `config` is: a URL-to-files
    # tool cannot take a URL without yt-dlp, and this is the module that
    # says which copy of it runs. Every extension reaches it through
    # `mediatool`, so the direction is the right way round.
    "toolchain",
    # `captions` moved here from EXTENSIONS on 2026-09-08 (user ruling), and
    # the move is the interesting half of this list. It was an extension
    # while its only callers were `transcript` and `stack`; `mfp fetch
    # --write-subs` made it part of what this tool does with a URL. Taking
    # the platform's own caption track asks no judgement model anything
    # (D-149) and costs no request the probe has not already paid for
    # (D-34), so it is acquisition -- and it is on mfp's side of the seam
    # when the transcript family leaves as `local-transcript-maker`, which
    # is the test this list's own docstring states.
    "captions",
    # `caselib` (D-169, 2026-12-07) is core for the reason `index` is: it is
    # the other half of `analyzed`'s answer to「有沒有分析過」, routing only,
    # and it asks no judgement model anything. It reads a case library as
    # opaque JSON plus the `*/case.json` layout and imports only `inputs`;
    # it is not a tool with a menu entry, so it cannot be an extension.
    "caselib",
}

#: Complete tools that happen to live in this repo. Each is reachable from a
#: menu, each has its own contract, and each could be extracted.
#:
#: `cues` stays here and did NOT follow `captions` into core: it parses a
#: caption file and rules on what a cue is, which is analysis, runs no
#: programs, and is what an analysis extension needs rather than what a
#: URL-to-files tool needs. The two used to be one module, so the direction
#: is now enforced instead of remembered -- `captions` importing `cues`
#: fails `test_a_core_module_never_names_an_extension` above.
EXTENSIONS = {
    "brief", "cues", "sheet", "stack",
}


def _imports(path: Path) -> set[str]:
    """Every `mfp.<name>` this module imports, at any depth or scope."""
    found: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module and node.module.startswith("mfp"):
                parts = node.module.split(".")
                if len(parts) > 1:
                    found.add(parts[1])
                else:
                    # `from mfp import brief, runs`
                    found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "mfp" and len(parts) > 1:
                    found.add(parts[1])
    return found


@pytest.mark.parametrize("module", sorted(CORE))
def test_a_core_module_never_names_an_extension(module: str) -> None:
    path = SRC / f"{module}.py"
    if not path.is_file():
        pytest.skip(f"{module} is a package or absent in this build")
    offenders = sorted(_imports(path) & EXTENSIONS)
    assert offenders == [], (
        f"`mfp.{module}` is core and imports {offenders}. Core may not know an "
        "extension exists (`INV-P9`, ruling R9): the dependency has to point "
        "the other way, or the thing being reached for belongs in core."
    )


def test_the_two_sets_do_not_overlap() -> None:
    assert CORE & EXTENSIONS == set()


def test_every_module_is_classified() -> None:
    """A new module must be put in one list or the other deliberately.

    Without this the rule decays exactly the way R9 describes: the next file
    is neither core nor an extension, so no direction applies to it, and it
    becomes the place where the layers quietly meet.
    """
    on_disk = {
        path.stem
        for path in SRC.glob("*.py")
        if path.stem not in {"__init__", "__main__"}
    }
    # The three that are neither: the CLI and the server compose everything by
    # definition, and `serve` is the process that hosts them.
    composers = {"cli", "serve", "doctor", "agent", "capabilities", "queue",
                 "mediatool", "sidecar", "capture"}
    unclassified = sorted(on_disk - CORE - EXTENSIONS - composers)
    assert unclassified == [], (
        f"{unclassified} is in neither CORE nor EXTENSIONS. Decide which, or "
        "add it to `composers` with the reason it is neither."
    )


def test_the_gate_can_see_a_violation() -> None:
    """The positive control.

    Every assertion above passes on a build where `_imports` returns nothing,
    which is the failure mode a static checker has. This proves the walk finds
    an `mfp.` import in a module that certainly makes one.
    """
    assert "runs" in _imports(SRC / "brief.py")


class TestEveryFunctionLocalImportResolves:
    """Function-local imports are unchecked until the function runs.

    `cli.py` defers most of its imports into the handlers, deliberately -- a
    missing Pillow must not stop `doctor` from reporting that Pillow is
    missing. The cost is that a name moving between modules breaks a verb and
    nothing notices, because the broken line only executes when somebody runs
    that verb.

    **That is not hypothetical.** The 2026-08-30 split of `stack.py`
    (3a1a550) moved `caption_sidecars`, `parse_timecode` and
    `resolve_caption_source` into `captions`/`cues`, and `_run_stack`'s import
    was not updated. `mfp stack` raised ImportError before doing anything for
    two days, across 2,500 green tests, because no test invoked the handler --
    the desktop reaches the same feature through `routes_stack.py`, whose
    imports were correct, so the GUI kept working the whole time.

    This resolves every `from mfp.… import …` in the package statically, so
    the next move fails here instead of on a user's machine.
    """

    @staticmethod
    def _mfp_imports(path: Path) -> list[tuple[str, tuple[str, ...]]]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith("mfp.") or node.module == "mfp":
                    found.append(
                        (node.module, tuple(alias.name for alias in node.names))
                    )
        return found

    def test_every_name_imported_from_an_mfp_module_exists(self) -> None:
        import importlib

        missing: list[str] = []
        for path in sorted(SRC.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            for module_name, names in self._mfp_imports(path):
                try:
                    module = importlib.import_module(module_name)
                except ImportError as exc:  # a module that is genuinely absent
                    missing.append(f"{path.name}: {module_name} ({exc})")
                    continue
                for name in names:
                    if name == "*":
                        continue
                    if hasattr(module, name):
                        continue
                    # `from mfp import tidy` names a SUBMODULE, and a package
                    # attribute for it does not exist until something imports
                    # it. Checking `hasattr` alone reported 28 false failures
                    # on the first run -- the instrument was wrong, not the
                    # tree, which is why this branch exists before any verdict.
                    try:
                        importlib.import_module(f"{module_name}.{name}")
                    except ImportError:
                        missing.append(f"{path.name}: {module_name}.{name}")
        assert missing == [], (
            "these imports name something that does not exist:\n  "
            + "\n  ".join(missing)
            + "\nA function-local import is unchecked until its verb runs, so "
            "this is how a moved symbol reaches a user (3a1a550 / `mfp stack`)."
        )

    def test_the_gate_can_see_a_missing_name(self) -> None:
        """The positive control.

        The assertion above passes trivially on a build where `_mfp_imports`
        returns nothing, which is the failure mode of every static checker.
        """
        import importlib

        module = importlib.import_module("mfp.stack")
        assert not hasattr(module, "caption_sidecars"), (
            "this control assumes `caption_sidecars` is NOT in `stack` -- if it "
            "moved back, pick another moved name"
        )
        assert hasattr(importlib.import_module("mfp.captions"), "caption_sidecars")
