"""The agent-facing surface, as properties of the package (O-9).

M9's Skill was verified against the parser and still shipped nothing an
installed machine could run, because every assertion was about the CHECKOUT.
So the tests here are about the two halves that were missing: that the guide
can be reached in one command by anything able to run the binary, and that
registering it with somebody's agent writes exactly what it says it will and
nothing else.

The write tests care most about the second half. `agent-register` edits files
this project does not own -- a user's `AGENTS.md`, a skills directory holding
other people's skills -- so "it wrote our block" is only half a pass; the
other half is that everything around it survived, that a second run is a
no-op rather than a second copy, and that `--remove` leaves the file the way
it was found.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mfp import agent, cli
from mfp.errors import MfpError, UsageError


@pytest.fixture
def skill_text() -> str:
    return agent.read_skill()


# --- reaching the guide ---------------------------------------------------


def test_the_checkout_resolves_the_skill_that_is_actually_in_the_tree() -> None:
    assert agent.skill_path().is_file()
    assert agent.skill_path().name == "SKILL.md"


def test_a_frozen_build_looks_beside_the_bundle(monkeypatch: pytest.MonkeyPatch) -> None:
    """The packaged path is the one no checkout test can exercise.

    `--add-data ...;agent` in the build script and this expression are the
    same decision written twice; if the build stops shipping the payload the
    packaged smoke test is what catches it, but the SHAPE is pinned here.
    """
    monkeypatch.setattr(agent.sys, "frozen", True, raising=False)
    monkeypatch.setattr(agent.sys, "_MEIPASS", r"C:\somewhere\_internal", raising=False)
    assert agent.skill_path() == Path(r"C:\somewhere\_internal\agent\SKILL.md")


def test_a_missing_payload_fails_loudly_rather_than_printing_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(agent, "skill_path", lambda: tmp_path / "gone" / "SKILL.md")
    with pytest.raises(MfpError) as excinfo:
        agent.read_skill()
    assert "SKILL.md" in str(excinfo.value)


def test_agent_guide_puts_the_whole_contract_on_stdout(capsys, skill_text: str) -> None:
    assert cli.main(["agent-guide"]) == 0
    captured = capsys.readouterr()
    assert skill_text.strip() in captured.out
    assert captured.err == "", "an agent parses stdout; the guide must not need stderr"


def test_agent_guide_json_says_where_it_came_from_and_whether_path_would_find_it(
    capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "which_mfp", lambda: r"C:\Program Files\mfp\mfp.exe")
    assert cli.main(["agent-guide", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["skillPath"] == str(agent.skill_path())
    assert payload["which"].endswith("mfp.exe")
    assert "Never loop-retry" in payload["skill"]


def test_agent_guide_path_prints_only_the_path(capsys) -> None:
    assert cli.main(["agent-guide", "--path"]) == 0
    assert capsys.readouterr().out.strip() == str(agent.skill_path())


# --- the pointer block ----------------------------------------------------


def test_the_pointer_block_only_teaches_commands_the_cli_accepts() -> None:
    """The same property `test_skill.py` asserts of the Skill, for the block.

    The block goes into files nobody will re-read, so a command that stopped
    existing would sit there being wrong for as long as the file survives.
    """
    parser = cli.build_parser()
    lines = [
        line.strip()
        for line in agent.POINTER_BLOCK.splitlines()
        if line.strip().startswith("mfp ")
    ]
    assert lines, "the block exists to teach an agent how to call the CLI"
    for line in lines:
        argv = line.split("#", 1)[0].split()[1:]
        parser.parse_args(["https://example.com/p/x/" if a == "<url>" else a for a in argv])


def test_the_pointer_block_carries_the_one_prohibition_that_costs_the_user() -> None:
    assert "exit 4" in agent.POINTER_BLOCK and "exit 7" in agent.POINTER_BLOCK
    assert "Never retry" in agent.POINTER_BLOCK


def test_the_block_is_bounded_by_markers_a_later_run_can_find() -> None:
    assert agent.POINTER_BLOCK.startswith(agent.BEGIN_MARKER)
    assert agent.POINTER_BLOCK.endswith(agent.END_MARKER)


# --- directory targets ----------------------------------------------------


def test_installing_to_a_skills_directory_writes_this_builds_skill(
    tmp_path: Path, skill_text: str
) -> None:
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    assert cli.main(["agent-register", "--target", "claude", "--path", str(destination)]) == 0
    written = destination / "SKILL.md"
    assert written.read_text(encoding="utf-8") == skill_text


def test_a_second_install_is_a_no_op_and_says_so(tmp_path: Path, capsys) -> None:
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    argv = ["agent-register", "--target", "claude", "--path", str(destination), "--json"]
    cli.main(argv)
    capsys.readouterr()
    cli.main(argv)
    assert json.loads(capsys.readouterr().out)["action"] == "unchanged"


def test_an_outdated_skill_file_is_replaced_not_left(tmp_path: Path, skill_text: str) -> None:
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    destination.mkdir(parents=True)
    (destination / "SKILL.md").write_text("an older build's Skill", encoding="utf-8")
    cli.main(["agent-register", "--target", "claude", "--path", str(destination)])
    assert (destination / "SKILL.md").read_text(encoding="utf-8") == skill_text


def test_the_extension_contracts_are_installed_beside_the_skill(
    tmp_path: Path,
) -> None:
    """M5 split the contract into one file per tool and registered none of
    them. `SKILL.md` names the tools and points at their files; a directory
    holding only `SKILL.md` points at four files that are not there."""
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    cli.main(["agent-register", "--target", "claude", "--path", str(destination)])
    for name in agent.EXTENSIONS:
        landed = destination / "extensions" / f"{name}.md"
        assert landed.read_text(encoding="utf-8") == agent.read_extension(name)


def test_a_stale_extension_is_refreshed_even_when_the_skill_matches(
    tmp_path: Path, capsys
) -> None:
    """The defect this pair exists for, found on 2026-09-02.

    `plan` compared `SKILL.md` alone, so a directory whose `brief.md` taught
    last month's flags reported "already matches this build" and wrote
    nothing. A stale contract is worse than an absent one: an agent reading it
    passes flags that do not exist and matches on codes that were renamed.
    """
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    argv = ["agent-register", "--target", "claude", "--path", str(destination)]
    cli.main(argv)
    stale = destination / "extensions" / "brief.md"
    stale.write_text("an older build's contract", encoding="utf-8")

    capsys.readouterr()
    cli.main([*argv, "--json"])

    assert json.loads(capsys.readouterr().out)["action"] == "update"
    assert stale.read_text(encoding="utf-8") == agent.read_extension("brief")


def test_a_retired_extension_file_is_reported_and_removed_on_apply(
    tmp_path: Path, capsys
) -> None:
    """A skills directory registered by an OLDER build can still carry
    `extensions/transcript.md` -- this build never writes it and never
    revisits an old directory on its own, so nothing else would ever notice
    and clean it up (coordinator addition, 2026-09-16).
    """
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    argv = ["agent-register", "--target", "claude", "--path", str(destination)]
    cli.main(argv)
    stale = destination / "extensions" / "transcript.md"
    stale.write_text("a verb this build no longer has", encoding="utf-8")

    capsys.readouterr()
    cli.main([*argv, "--json"])

    assert json.loads(capsys.readouterr().out)["action"] == "update"
    assert not stale.exists()


def test_a_directory_with_no_retired_extension_is_unchanged(tmp_path: Path, capsys) -> None:
    """The negative control for the test above: nothing to clean up must not
    be reported as an update."""
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    argv = ["agent-register", "--target", "claude", "--path", str(destination)]
    cli.main(argv)

    capsys.readouterr()
    cli.main([*argv, "--json"])

    assert json.loads(capsys.readouterr().out)["action"] == "unchanged"


def test_remove_takes_the_extension_files_too(tmp_path: Path) -> None:
    """A skills directory holding four tool contracts and no Skill reads, to
    anything walking the folder, like a half-installed product."""
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    cli.main(["agent-register", "--target", "claude", "--path", str(destination)])
    cli.main(["agent-register", "--target", "claude", "--path", str(destination), "--remove"])
    assert not (destination / "extensions").exists()
    assert not destination.exists()


def test_remove_takes_our_file_and_the_directory_it_made(tmp_path: Path) -> None:
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    cli.main(["agent-register", "--target", "claude", "--path", str(destination)])
    cli.main(["agent-register", "--target", "claude", "--path", str(destination), "--remove"])
    assert not (destination / "SKILL.md").exists()
    assert not destination.exists()
    assert destination.parent.exists(), "the skills root belongs to the user, not to us"


def test_remove_leaves_a_directory_that_holds_somebody_elses_files(tmp_path: Path) -> None:
    destination = tmp_path / "skills" / "media-fetch-pipeline"
    cli.main(["agent-register", "--target", "claude", "--path", str(destination)])
    (destination / "notes.md").write_text("mine", encoding="utf-8")
    cli.main(["agent-register", "--target", "claude", "--path", str(destination), "--remove"])
    assert destination.exists() and (destination / "notes.md").exists()


def test_removing_something_that_was_never_installed_is_absent_not_an_error(
    tmp_path: Path, capsys
) -> None:
    argv = [
        "agent-register",
        "--target",
        "claude",
        "--path",
        str(tmp_path / "nothing"),
        "--remove",
        "--json",
    ]
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["action"] == "absent"


# --- markdown targets -----------------------------------------------------


def test_appending_to_an_agents_md_keeps_what_was_already_there(tmp_path: Path) -> None:
    doc = tmp_path / "AGENTS.md"
    doc.write_text("# House rules\n\nRun the tests before you push.\n", encoding="utf-8")
    cli.main(["agent-register", "--target", "agents-md", "--path", str(doc)])
    after = doc.read_text(encoding="utf-8")
    assert "Run the tests before you push." in after
    assert agent.BEGIN_MARKER in after and agent.END_MARKER in after


def test_a_second_append_does_not_leave_two_blocks(tmp_path: Path) -> None:
    doc = tmp_path / "AGENTS.md"
    doc.write_text("# House rules\n", encoding="utf-8")
    argv = ["agent-register", "--target", "agents-md", "--path", str(doc)]
    cli.main(argv)
    cli.main(argv)
    assert doc.read_text(encoding="utf-8").count(agent.BEGIN_MARKER) == 1


def test_an_older_block_is_replaced_in_place(tmp_path: Path) -> None:
    """The block must be updatable, or an upgrade leaves stale instructions.

    Written with a stale body between real markers rather than by mutating a
    real install, so the assertion is about the splice and not about a
    previous version of this test's own output.
    """
    doc = tmp_path / "AGENTS.md"
    doc.write_text(
        f"# House rules\n\n{agent.BEGIN_MARKER}\nold and wrong\n{agent.END_MARKER}\n\ntrailer\n",
        encoding="utf-8",
    )
    cli.main(["agent-register", "--target", "agents-md", "--path", str(doc)])
    after = doc.read_text(encoding="utf-8")
    assert "old and wrong" not in after
    assert "# House rules" in after and "trailer" in after
    assert after.count(agent.BEGIN_MARKER) == 1


def test_remove_restores_the_users_own_content(tmp_path: Path) -> None:
    doc = tmp_path / "AGENTS.md"
    original = "# House rules\n\nRun the tests before you push.\n"
    doc.write_text(original, encoding="utf-8")
    argv = ["agent-register", "--target", "agents-md", "--path", str(doc)]
    cli.main(argv)
    cli.main(argv + ["--remove"])
    assert doc.read_text(encoding="utf-8").strip() == original.strip()


def test_a_file_we_created_outright_is_deleted_by_remove(tmp_path: Path) -> None:
    doc = tmp_path / "AGENTS.md"
    argv = ["agent-register", "--target", "agents-md", "--path", str(doc)]
    cli.main(argv)
    assert doc.exists()
    cli.main(argv + ["--remove"])
    assert not doc.exists(), "we made the whole file; removing our block empties it"


# --- the guards on writing at all -----------------------------------------


def test_dry_run_writes_nothing_and_the_same_call_without_it_does(tmp_path: Path) -> None:
    """A negative that is only believable next to the positive control.

    "the file is absent after --dry-run" passes just as well when the whole
    command is broken, so the same arguments run for real in the same test.
    """
    doc = tmp_path / "AGENTS.md"
    argv = ["agent-register", "--target", "agents-md", "--path", str(doc)]
    cli.main(argv + ["--dry-run"])
    assert not doc.exists()
    cli.main(argv)
    assert doc.exists()


def test_dry_run_reports_the_action_the_real_run_would_take(tmp_path: Path, capsys) -> None:
    doc = tmp_path / "AGENTS.md"
    argv = ["agent-register", "--target", "agents-md", "--path", str(doc), "--json"]
    cli.main(argv + ["--dry-run"])
    previewed = json.loads(capsys.readouterr().out)
    cli.main(argv)
    performed = json.loads(capsys.readouterr().out)
    assert previewed["action"] == performed["action"] == "create"
    assert previewed["dryRun"] is True and performed["dryRun"] is False


def test_an_unknown_target_is_a_usage_error_not_a_guess() -> None:
    with pytest.raises(UsageError):
        agent.resolve_target("cursor")


def test_the_defaults_land_under_the_users_home_and_nowhere_else(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(agent.Path, "home", classmethod(lambda cls: tmp_path))
    resolved = agent.targets()
    assert resolved["claude"].default == tmp_path / ".claude" / "skills" / "media-fetch-pipeline"
    assert resolved["codex"].default == tmp_path / ".codex" / "AGENTS.md"
    assert resolved["droid"].default == tmp_path / ".factory" / "AGENTS.md"


def test_nothing_in_this_module_writes_without_being_told_to(tmp_path: Path) -> None:
    """Planning is read-only, and that is what the installer's tick relies on.

    The installer decides whether to write by ASKING first; if planning had a
    side effect, an unticked box would still have registered the tool.
    """
    doc = tmp_path / "AGENTS.md"
    agent.plan_install("agents-md", doc)
    agent.plan_remove("agents-md", doc)
    assert not doc.exists()
    assert list(tmp_path.iterdir()) == []


# --- what the command claims to do ----------------------------------------


def test_the_command_is_not_named_after_the_one_target_that_gets_a_skill() -> None:
    """Only `--target claude` writes a Skill, because only Claude Code has a
    mechanism that reads one. The other three targets get the pointer block
    spliced into an instructions file that is always in context.

    The command used to be called `install-skill`, which was true for one
    target out of four -- and the untrue three quarters is exactly the part
    an agent would repeat back to the user ("I installed the skill into
    Codex") about a thing Codex does not have.
    """
    with pytest.raises(SystemExit):
        cli.main(["install-skill", "--target", "claude", "--dry-run"])


def test_the_help_says_what_each_kind_of_target_actually_receives() -> None:
    """A caller choosing a target has to be able to see the difference
    without reading agent.py."""
    help_text = _subcommand_help("agent-register")
    assert "skills directory" in help_text
    assert "no skill mechanism" in help_text
    assert "agent-guide" in help_text, "and where the full contract still lives"


def _subcommand_help(name: str) -> str:
    parser = cli.build_parser()
    for action in parser._subparsers._group_actions:  # noqa: SLF001 - argparse has no public path
        sub = action.choices.get(name)
        if sub is not None:
            return sub.format_help()
    raise AssertionError(f"{name} is not a subcommand")
