"""Editing somebody's PATH, as pure string work plus two registry calls.

This is the highest-consequence code in the O-9 change and the least
interesting: it runs from an installer, on a value the user did not write
and cannot easily reconstruct, and the classic failure is not a crash but a
PATH that quietly grew a duplicate on every reinstall or lost an entry that
was not ours. So the split is deliberate -- everything that decides WHAT the
new value should be is a pure function tested here directly, and the two
functions that touch `HKCU\\Environment` do nothing else.

The registry itself is faked. Pointing the real `winreg` at a scratch key
would test a different key than the one that ships, and running it against
the real PATH would mean a failing test leaves the machine damaged.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mfp import winpath
from mfp.errors import MfpError

REG_EXPAND_SZ = 2
REG_SZ = 1


class FakeRegistry:
    """The two calls `apply_path` is allowed to make, and a record of them."""

    def __init__(self, value: str, kind: int = REG_EXPAND_SZ) -> None:
        self.value = value
        self.kind = kind
        self.writes: list[tuple[str, int]] = []

    def read(self) -> tuple[str, int]:
        return self.value, self.kind

    def write(self, value: str, kind: int) -> None:
        self.writes.append((value, kind))
        self.value, self.kind = value, kind


@pytest.fixture
def registry(monkeypatch: pytest.MonkeyPatch) -> FakeRegistry:
    fake = FakeRegistry(r"C:\Windows;C:\Windows\System32")
    monkeypatch.setattr(winpath, "read_user_path", fake.read)
    monkeypatch.setattr(winpath, "write_user_path", fake.write)
    monkeypatch.setattr(winpath, "broadcast_change", lambda: True)
    return fake


# --- the pure half -------------------------------------------------------


def test_empty_segments_are_dropped_not_preserved() -> None:
    assert winpath.entries(r"C:\a;;C:\b;") == [r"C:\a", r"C:\b"]


def test_adding_appends_rather_than_shadowing_what_is_already_there() -> None:
    """Prepending would let this build's `mfp` win over one the user chose."""
    assert winpath.add_entry(r"C:\a", r"C:\new") == r"C:\a;C:\new"


def test_adding_twice_adds_once() -> None:
    once = winpath.add_entry(r"C:\a", r"C:\new")
    assert winpath.add_entry(once, r"C:\new") == once


def test_a_reinstall_under_a_different_spelling_still_adds_once() -> None:
    """Windows compares paths case-insensitively and ignores a trailing
    separator; treating those as different is how PATH grows a copy per run."""
    value = r"C:\Program Files\mfp"
    assert winpath.add_entry(value, r"c:\program files\mfp") == value
    assert winpath.add_entry(value, "C:\\Program Files\\mfp\\") == value


def test_removing_takes_every_copy_and_keeps_the_order_of_the_rest() -> None:
    value = r"C:\a;C:\mine;C:\b;C:\MINE\;C:\c"
    assert winpath.remove_entry(value, r"C:\mine") == r"C:\a;C:\b;C:\c"


def test_removing_something_absent_changes_nothing() -> None:
    value = r"C:\a;C:\b"
    assert winpath.remove_entry(value, r"C:\elsewhere") == value


def test_contains_agrees_with_add() -> None:
    """The check and the edit must not disagree, or `apply_path` loops
    between "already present" and appending a duplicate."""
    value = r"C:\a;C:\b"
    assert winpath.contains(value, r"C:\B") is True
    assert winpath.add_entry(value, r"C:\B") == value


# --- the applied half ----------------------------------------------------


def test_adding_writes_once_and_reports_added(registry: FakeRegistry) -> None:
    plan = winpath.apply_path(Path(r"C:\Program Files\mfp"))
    assert plan.action == "added"
    assert len(registry.writes) == 1
    assert winpath.contains(registry.value, r"C:\Program Files\mfp")


def test_a_second_install_does_not_touch_the_registry_at_all(
    registry: FakeRegistry,
) -> None:
    """The strongest guard available: an unnecessary write is the only way a
    correct PATH can be damaged, so the correct number of writes is zero."""
    winpath.apply_path(Path(r"C:\Program Files\mfp"))
    registry.writes.clear()
    plan = winpath.apply_path(Path(r"C:\Program Files\mfp"))
    assert plan.action == "already-present"
    assert registry.writes == []


def test_removing_puts_the_value_back_exactly_as_it_was(registry: FakeRegistry) -> None:
    before = registry.value
    winpath.apply_path(Path(r"C:\Program Files\mfp"))
    winpath.apply_path(Path(r"C:\Program Files\mfp"), remove=True)
    assert registry.value == before


def test_removing_what_was_never_added_writes_nothing(registry: FakeRegistry) -> None:
    plan = winpath.apply_path(Path(r"C:\never"), remove=True)
    assert plan.action == "absent"
    assert registry.writes == []


def test_dry_run_writes_nothing_and_the_same_call_without_it_does(
    registry: FakeRegistry,
) -> None:
    """Paired with its positive control: "no write happened" is also what a
    completely broken call looks like."""
    target = Path(r"C:\Program Files\mfp")
    previewed = winpath.apply_path(target, dry_run=True)
    assert previewed.action == "added"
    assert registry.writes == []

    performed = winpath.apply_path(target)
    assert performed.action == previewed.action
    assert len(registry.writes) == 1


def test_the_registry_value_type_survives_the_edit() -> None:
    """A `REG_EXPAND_SZ` PATH rewritten as `REG_SZ` stops expanding
    `%USERPROFILE%` for every other entry in it -- ours would work and the
    user's would break."""
    for kind in (REG_EXPAND_SZ, REG_SZ):
        fake = FakeRegistry(r"%USERPROFILE%\bin", kind)
        with pytest.MonkeyPatch().context() as patch:
            patch.setattr(winpath, "read_user_path", fake.read)
            patch.setattr(winpath, "write_user_path", fake.write)
            patch.setattr(winpath, "broadcast_change", lambda: True)
            winpath.apply_path(Path(r"C:\Program Files\mfp"))
        assert fake.writes[0][1] == kind
        assert r"%USERPROFILE%\bin" in fake.value, "the unexpanded entry must survive"


def test_a_write_is_followed_by_a_broadcast_and_a_no_op_is_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the broadcast the user ticks the box, opens a terminal that
    was already running, and the command is not there."""
    fake = FakeRegistry(r"C:\Windows")
    calls: list[int] = []
    monkeypatch.setattr(winpath, "read_user_path", fake.read)
    monkeypatch.setattr(winpath, "write_user_path", fake.write)
    monkeypatch.setattr(winpath, "broadcast_change", lambda: calls.append(1) or True)

    winpath.apply_path(Path(r"C:\Program Files\mfp"))
    assert len(calls) == 1
    winpath.apply_path(Path(r"C:\Program Files\mfp"))
    assert len(calls) == 1, "a no-op has nothing to announce"


def test_the_registry_is_refused_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(winpath.sys, "platform", "linux")
    with pytest.raises(MfpError):
        winpath.read_user_path()
    with pytest.raises(MfpError):
        winpath.write_user_path("anything", REG_SZ)
    assert winpath.broadcast_change() is False


def test_the_default_directory_is_the_one_holding_the_executable() -> None:
    """What the installer relies on: it passes no path at all."""
    assert winpath.default_directory() == Path(winpath.sys.executable).parent


# --- the CLI seam --------------------------------------------------------


def test_the_cli_defaults_to_that_directory_and_honours_an_override(
    monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    import json

    from mfp import cli

    seen: list[tuple[Path, bool, bool]] = []

    def fake_apply(directory: Path, *, remove: bool = False, dry_run: bool = False):
        seen.append((directory, remove, dry_run))
        return winpath.PathPlan(str(directory), "added", 1, True)

    monkeypatch.setattr(winpath, "apply_path", fake_apply)

    assert cli.main(["install-path", "--json"]) == 0
    assert seen[-1][0] == winpath.default_directory()

    assert cli.main(["install-path", "--dir", r"C:\elsewhere", "--remove", "--json"]) == 0
    assert seen[-1] == (Path(r"C:\elsewhere"), True, False)
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["directory"] == (
        r"C:\elsewhere"
    )
