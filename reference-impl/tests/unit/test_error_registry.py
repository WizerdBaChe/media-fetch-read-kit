"""One test file guarding the agreement between the three error registries.

Audit finding A-2: `errors.TAXONOMY`, `server.app.ERROR_STATUS` and the GUI's
`shared/lib/errors.ts` had drifted apart -- each internally consistent, none
agreeing with the others. `cdp_timeout` was the visible symptom: a *known*
code that the GUI would have rendered as "unrecognized, please report".

The drift was possible because each registry was maintained by hand and
nothing compared them. These tests do the comparing, including across the
Python/TypeScript boundary -- the GUI file is read as text, which is
unglamorous but is the only place both sides are visible at once.
"""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

# Imported for their side effect: every MfpError subclass must be defined
# before `all_wire_error_codes()` can see it. `stack` joined the list after
# running this file ALONE passed while the full suite failed -- the codes it
# defines were only visible when some other test had imported it first, so
# the gate's verdict depended on what else was running.
#
# The list used to be written out by hand -- queue, stack, transcript -- and
# on 2026-08-27 that is what let `brief` slip past: it began defining an
# error code and nobody added the fourth line, so every assertion below was
# ruling on a wire surface with a module missing from it. A gate may only
# rule on what it can observe (P-38), and a hand-kept list of what to observe
# is a gate that quietly narrows every time the project grows. Walking the
# package makes the denominator a property of the tree instead.
import pkgutil

import mfp

for _module in pkgutil.walk_packages(mfp.__path__, prefix="mfp."):
    importlib.import_module(_module.name)

from mfp.errors import (
    CLI_ONLY_ERROR_CODES,
    CLIENT_ERROR_CODES,
    GUARD_ERROR_CODES,
    TAXONOMY,
    MfpError,
    all_wire_error_codes,
)
from mfp.server.app import ERROR_STATUS

GUI_ERRORS_TS = Path(__file__).resolve().parents[2] / "gui" / "src" / "shared" / "lib" / "errors.ts"


def gui_presented_codes() -> set[str]:
    text = GUI_ERRORS_TS.read_text(encoding="utf-8")
    body = text.split("ERROR_PRESENTATION")[1]
    return set(re.findall(r"^  ([a-z_]+): \{", body, re.M))


class TestWireSurface:
    def test_every_wire_code_has_an_http_status(self) -> None:
        """An unmapped code falls to 500, which tells the client nothing."""
        missing = sorted(all_wire_error_codes() - set(ERROR_STATUS))
        assert missing == [], f"no HTTP status mapped for: {missing}"

    def test_every_http_status_row_is_a_real_code(self) -> None:
        """A row for a code nothing can emit is dead weight that reads as
        coverage."""
        phantom = sorted(set(ERROR_STATUS) - all_wire_error_codes())
        assert phantom == [], f"ERROR_STATUS rows nothing can emit: {phantom}"

    def test_every_taxonomy_row_is_on_the_wire_surface(self) -> None:
        assert set(TAXONOMY) <= all_wire_error_codes()

    def test_guard_and_client_codes_are_not_exceptions(self) -> None:
        """They are emitted by middleware and by the browser, so a class for
        them would be a lie about where they come from."""
        raisable = {
            cls.__dict__["error_code"]
            for cls in _walk(MfpError)
            if "error_code" in cls.__dict__
        }
        assert not (GUARD_ERROR_CODES & raisable)
        assert not (CLIENT_ERROR_CODES & raisable)


def _walk(cls: type) -> list[type]:
    found: list[type] = []
    for sub in cls.__subclasses__():
        found.append(sub)
        found.extend(_walk(sub))
    return found


def _raisable_codes() -> set[str]:
    """Every code declared on a subclass, BEFORE the CLI-only subtraction."""
    return {cls.__dict__["error_code"] for cls in _walk(MfpError) if "error_code" in cls.__dict__}


class TestTheWalkSeesTheWholePackage:
    """The positive control for everything above it.

    Every assertion in this file is a set comparison, and a set comparison
    against a population that quietly lost a module passes for the wrong
    reason -- which is exactly how `analysis_write_failed` survived from
    2026-08-25 to 2026-08-27. These check the instrument before the readings.
    """

    def test_the_package_walk_reached_the_modules_that_define_codes(self) -> None:
        import sys

        for name in ("mfp.brief", "mfp.queue", "mfp.stack"):
            assert name in sys.modules, f"{name} was never imported; the walk is not working"

    def test_a_known_cli_only_code_is_actually_visible_to_the_walk(self) -> None:
        """Names one code on purpose. If `brief` stops being imported, or its
        attribute is renamed back to `code`, this fails instead of silently
        shrinking the denominator."""
        assert "analysis_write_failed" in _raisable_codes()


class TestCliOnlyCodes:
    def test_every_cli_only_code_is_something_a_class_can_actually_raise(self) -> None:
        """A row for a code nothing raises is the `ERROR_STATUS` phantom
        problem in a new place -- it reads as a considered exclusion and is
        just a stale string."""
        phantom = sorted(set(CLI_ONLY_ERROR_CODES) - _raisable_codes())
        assert phantom == [], f"CLI_ONLY_ERROR_CODES names codes nothing raises: {phantom}"

    def test_cli_only_codes_are_kept_off_the_wire_surface(self) -> None:
        assert not (set(CLI_ONLY_ERROR_CODES) & all_wire_error_codes())

    def test_a_cli_only_code_needs_no_http_status_or_gui_row(self) -> None:
        """The point of the set. Asserted rather than assumed, because the
        membership rule is 'no router can reach it' and nothing else in this
        file would notice a code that gained a route and kept the exemption."""
        for code in CLI_ONLY_ERROR_CODES:
            assert code not in ERROR_STATUS, (
                f"{code} has an HTTP status, so a client CAN receive it -- "
                "remove it from CLI_ONLY_ERROR_CODES"
            )
            assert code not in gui_presented_codes()


class TestGuiAgreement:
    def test_the_gui_file_is_where_we_think_it_is(self) -> None:
        """Guards the rest of this class from passing vacuously if the file
        moves -- the P-4 lesson: an empty set makes every `<=` trivially true.
        """
        assert GUI_ERRORS_TS.is_file(), f"missing {GUI_ERRORS_TS}"
        assert len(gui_presented_codes()) > 5

    def test_every_wire_code_has_a_gui_presentation(self) -> None:
        """PSM §11: no row may end with neither a recovery nor an explanation.
        A code with no presentation renders as 'unrecognized, please report',
        which is wrong when we do in fact know the code."""
        missing = sorted(all_wire_error_codes() - gui_presented_codes())
        assert missing == [], (
            f"codes with no GUI presentation: {missing}. "
            f"Add them to gui/src/shared/lib/errors.ts"
        )

    def test_the_gui_presents_nothing_that_cannot_happen(self) -> None:
        phantom = sorted(gui_presented_codes() - all_wire_error_codes())
        assert phantom == [], f"GUI presents codes nothing emits: {phantom}"


@pytest.mark.parametrize("code", sorted(TAXONOMY))
def test_taxonomy_codes_round_trip_through_the_status_table(code: str) -> None:
    assert isinstance(ERROR_STATUS[code], int)
    assert 400 <= ERROR_STATUS[code] < 600


# --- GUI/server action-map agreement (audit A-1) -----------------------------

GUI_ACTIONS_TS = (
    Path(__file__).resolve().parents[2]
    / "gui" / "src" / "features" / "control-transfer" / "model" / "actions.test.ts"
)


def gui_server_actions() -> dict[str, set[str]]:
    """Read the SERVER_ACTIONS table the GUI test asserts against.

    Same reasoning as the errors.ts reader above: the GUI cannot import Python,
    so the only place both sides are visible is here. Reading the *test's*
    table rather than the component's is deliberate -- that table is the GUI's
    written claim about what the server accepts, and a claim is what we want to
    check.
    """
    text = GUI_ACTIONS_TS.read_text(encoding="utf-8")
    block = text.split("const SERVER_ACTIONS")[1].split("};")[0]
    found: dict[str, set[str]] = {}
    for action, states in re.findall(r"(\w+): \[([^\]]*)\]", block):
        found[action] = set(re.findall(r'"([A-Z_]+)"', states))
    return found


class TestActionMapAgreement:
    def test_the_gui_table_is_where_we_think_it_is(self) -> None:
        assert GUI_ACTIONS_TS.is_file(), f"missing {GUI_ACTIONS_TS}"
        assert len(gui_server_actions()) >= 5

    def test_the_gui_and_server_agree_on_every_action(self) -> None:
        from mfp.queue import ACTIONS

        gui = gui_server_actions()
        server = {action: set(mapping) for action, mapping in ACTIONS.items()}
        assert gui == server, (
            "gui/src/features/control-transfer/model/actions.test.ts's "
            "SERVER_ACTIONS has drifted from mfp.queue.ACTIONS"
        )
