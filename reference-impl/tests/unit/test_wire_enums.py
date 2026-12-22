"""The hand-mirrored enums, gated.

`gui/src/shared/api/types.ts` says so itself: "Hand-written rather than
generated: the Python side is the single source of truth ... the tradeoff is
that a backend field rename shows up as a runtime `undefined` here, not a
compile error." That tradeoff was accepted, and it is a fine one -- for a
surface nobody touches. `types.ts` is the third most-changed file in the
repo since 2026-08-01 (30 commits, behind only `cli.py` and `theme.css`).

One seam was already gated this way (since removed with the transcript
family) and it caught a real defect: a step-action enum emitted by the
server, asserted by a Python test, and absent from the renderer's union --
two green suites on either side of a contract neither of them read. This
file applies the same mechanism to the three remaining enums that cross the
wire, because the same shape had already happened again and nothing was
looking:

  `ToolStatus.source`  `_chrome_status` has answered `"system"` since the row
                       existed; `describeSource` had no case for it, so
                       Chrome rendered as 「已安裝」 -- the one sentence D-151
                       says a tool status may not be. `mfp tools` had the
                       case. Two renderers of one field, and the drift was
                       visible only to a reader who opened both.

  `TaskState`          nine states, mirrored by hand. A tenth added on the
                       Python side alone is a row the queue renders as
                       nothing.

  `Platform`           six values, and the renderer picks an icon and a
                       label from them.

Every check here reads the OTHER side's source text, so it fails on the
commit that adds a value to one side only, not on the day someone notices.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest

from mfp import queue, toolchain
from mfp.models import MediaOrigin

REPO = Path(__file__).resolve().parents[2]
TYPES_TS = REPO / "gui/src/shared/api/types.ts"
TOOLS_STORE_TS = REPO / "gui/src/features/setup-tools/model/store.ts"
CLI_PY = REPO / "src/mfp/cli.py"
INPUTS_PY = REPO / "src/mfp/inputs.py"


def _renderer(path: Path) -> str:
    if not path.is_file():
        pytest.skip("no renderer sources in this checkout")
    return path.read_text(encoding="utf-8")


def _union(declared: str, name: str) -> set[str]:
    """The members of `export type <name> = "a" | "b" | ...;`."""
    match = re.search(rf"export type {name} =\s*((?:\|?\s*\"[A-Za-z_]+\"\s*)+);", declared)
    assert match is not None, f"could not find the {name} union in types.ts"
    return set(re.findall(r'"([A-Za-z_]+)"', match.group(1)))


# --- ToolStatus.source -------------------------------------------------------


def _describe_source_cases(store: str) -> set[str]:
    body = store.split("export function describeSource", 1)
    assert len(body) == 2, "describeSource is gone from the tools store"
    return set(re.findall(r'case "([a-z]+)":', body[1].split("\n}", 1)[0]))


def test_every_source_value_has_a_case_in_the_gui() -> None:
    cases = _describe_source_cases(_renderer(TOOLS_STORE_TS))
    missing = sorted(set(toolchain.SOURCES) - cases)
    assert missing == [], (
        f"`describeSource` has no case for {missing}, so a tool reporting it "
        "falls to the default. That default is what rendered Chrome as "
        "「已安裝」 for the whole life of the row -- the sentence D-151 says a "
        "tool status may never be on its own."
    )


def test_every_source_value_has_a_wording_in_the_cli() -> None:
    """`mfp tools` renders the same field and had the case the GUI lacked.

    Both directions matter: the CLI knowing a value the GUI does not is the
    defect that was found, and it is only visible if BOTH renderers are read
    against the same list.
    """
    source = CLI_PY.read_text(encoding="utf-8")
    block = re.search(r"where = \{(.+?)\}\.get\(", source, re.S)
    assert block is not None, "could not find the `mfp tools` source wording map"
    known = set(re.findall(r'"([a-z]+)":', block.group(1)))
    missing = sorted(set(toolchain.SOURCES) - known)
    assert missing == [], f"`mfp tools` has no wording for {missing}"


def test_nothing_reports_a_source_that_is_not_in_the_list() -> None:
    """The other direction: a value produced but never declared.

    `SOURCES` is only worth having if it is complete, and the two checks
    above are satisfied by a SHORT list as happily as by a right one.
    """
    source = Path(toolchain.__file__).read_text(encoding="utf-8")
    produced = set(re.findall(r'source="([a-z]+)"', source))
    assert produced, "found no source literals at all -- the pattern has rotted"
    undeclared = sorted(produced - set(toolchain.SOURCES))
    assert undeclared == [], f"`toolchain` answers {undeclared}, which SOURCES omits"


def test_the_source_gate_can_see_a_missing_case() -> None:
    """Positive control.

    Every assertion above passes when the extractor returns everything, which
    is the failure mode of a regex that has stopped matching. This proves it
    reports an absence.
    """
    cases = _describe_source_cases(_renderer(TOOLS_STORE_TS))
    assert cases, "the case extractor found nothing -- the pattern has rotted"
    assert "invented-source" not in cases


# --- MediaOrigin.relation ----------------------------------------------------


def test_the_renderer_knows_every_way_a_video_is_not_the_posts_own() -> None:
    known = _union(_renderer(TYPES_TS), "MediaRelation")
    assert known == set(get_args(MediaOrigin.model_fields["relation"].annotation))


# --- TaskState ---------------------------------------------------------------


def test_the_renderer_knows_every_task_state() -> None:
    declared = _renderer(TYPES_TS)
    known = _union(declared, "TaskState")
    server = set(get_args(queue.TaskState))
    assert server == known, (
        "the two TaskState lists disagree: "
        f"only in Python {sorted(server - known)}, only in the renderer "
        f"{sorted(known - server)}. A state the GUI has never heard of is a "
        "row it draws as nothing."
    )


def test_the_renderer_agrees_about_which_states_are_terminal() -> None:
    declared = _renderer(TYPES_TS)
    match = re.search(r"TERMINAL_STATES[^=]*=\s*\[([^\]]*)\]", declared)
    assert match is not None, "could not find TERMINAL_STATES in types.ts"
    known = set(re.findall(r'"([A-Z_]+)"', match.group(1)))
    assert known == set(queue.TERMINAL_STATES), (
        "TERMINAL_STATES differs across the wire; the GUI decides what to "
        "offer on a row from this set, so a disagreement is a control that "
        "appears where it cannot work."
    )


def test_the_state_gate_can_see_a_disagreement() -> None:
    """Positive control for the union extractor."""
    known = _union(_renderer(TYPES_TS), "TaskState")
    assert len(known) == len(get_args(queue.TaskState)) > 1
    assert "NOT_A_STATE" not in known


# --- Platform ----------------------------------------------------------------


def _platforms_identify_can_return() -> set[str]:
    """Every literal `identify` puts in the first slot of its answer."""
    source = INPUTS_PY.read_text(encoding="utf-8")
    body = source.split("def identify(", 1)[1].split("\n\n\n", 1)[0]
    return set(re.findall(r'\(\s*"([a-z]+)"\s*,', body))


def test_the_renderer_knows_every_platform() -> None:
    found = _platforms_identify_can_return()
    assert found, "found no platform literals -- the pattern has rotted"
    known = _union(_renderer(TYPES_TS), "Platform")
    assert found == known, (
        f"only in Python {sorted(found - known)}, only in the renderer "
        f"{sorted(known - found)}"
    )


# --- BriefUntrusted's FIELDS -------------------------------------------------
#
# The three checks above are about enum VALUES, because that is where the
# drift had happened. `untrusted` is the first block on this wire where a
# missing FIELD is the same class of defect: INV-B6 says a reader cannot
# reach the author's words except through this block, so a field of it that
# the renderer has never heard of is words the promise covers and nobody
# shows. `continuation` (2026-09-11) is exactly that -- parts 2..n of a
# segmented post, next to a `caption` that renders fine on its own and looks
# complete doing it.


def _ts_interface_fields(declared: str, name: str) -> set[str]:
    """The property names of `export interface <name> { ... }`."""
    match = re.search(rf"export interface {name} \{{(.*?)\n\}}", declared, re.S)
    assert match is not None, f"could not find the {name} interface in types.ts"
    body = re.sub(r"/\*.*?\*/", "", match.group(1), flags=re.S)
    return set(re.findall(r"^\s{2}([A-Za-z][A-Za-z0-9]*)\??:", body, re.M))


def test_the_renderer_knows_every_untrusted_field() -> None:
    from mfp.models import BriefUntrusted

    server = {
        field.alias or name
        for name, field in BriefUntrusted.model_fields.items()
    }
    known = _ts_interface_fields(_renderer(TYPES_TS), "BriefUntrusted")
    assert server == known, (
        "the two BriefUntrusted shapes disagree: "
        f"only in Python {sorted(server - known)}, only in the renderer "
        f"{sorted(known - server)}. A field the GUI has never heard of is "
        "author-written text INV-B6 promises to surface and nothing does."
    )


def test_the_untrusted_field_gate_can_see_a_missing_field() -> None:
    """Positive control.

    The extractor above passes just as happily when its regex has rotted and
    it returns everything, or nothing on both sides. Two needles: one field
    that must be there, and one that must not be seen when it is absent.
    """
    known = _ts_interface_fields(_renderer(TYPES_TS), "BriefUntrusted")
    assert "caption" in known, "the field extractor found nothing real"
    assert "notAField" not in known
    fake = 'export interface BriefUntrusted {\n  caption: string | null;\n}'
    assert _ts_interface_fields(fake, "BriefUntrusted") == {"caption"}
