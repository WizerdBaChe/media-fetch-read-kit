"""Smoke tests for the `mfp doctor` CLI wiring (PSM Batch 1 core §4.1)."""

from __future__ import annotations

import json

import pytest

from mfp import cli


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path, monkeypatch):
    # Keep tests from touching the real %APPDATA% config/state.
    monkeypatch.setenv("APPDATA", str(tmp_path))
    yield


def test_doctor_json_emits_valid_json_on_stdout(capsys) -> None:
    exit_code = cli.main(["doctor", "--json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["schemaVersion"] == 1
    assert "checks" in payload
    assert exit_code == payload["exitCode"]


def test_doctor_human_readable_output_goes_to_stderr_not_stdout(capsys) -> None:
    cli.main(["doctor"])
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "yt-dlp" in captured.err


def test_doctor_exit_code_matches_report(capsys) -> None:
    exit_code = cli.main(["doctor", "--json"])
    assert exit_code in (0, 6)


def test_missing_command_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exc_info:
        cli.main([])
    assert exc_info.value.code == 2


def test_unknown_command_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["not-a-real-command"])
    assert exc_info.value.code == 2


# --- serve (G4) ---------------------------------------------------------


def test_serve_defaults_host_and_port_to_none_so_config_decides() -> None:
    args = cli.build_parser().parse_args(["serve"])
    assert args.host is None
    assert args.port is None


def test_serve_accepts_explicit_host_and_port() -> None:
    args = cli.build_parser().parse_args(["serve", "--host", "localhost", "--port", "1234"])
    assert args.host == "localhost"
    assert args.port == 1234


def test_serve_delegates_to_the_runtime_and_returns_its_exit_code(monkeypatch) -> None:
    import mfp.serve

    monkeypatch.setattr(mfp.serve, "run", lambda **kw: 0)
    assert cli.main(["serve"]) == 0


def test_serve_reports_a_refused_bind_as_a_usage_error(monkeypatch, capsys) -> None:
    """A refused bind must be a legible message plus exit 2, not a traceback."""
    import mfp.serve

    def _refuse(**kwargs):
        raise mfp.serve.NonLoopbackBind("refusing to bind '0.0.0.0': ... (O-3).")

    monkeypatch.setattr(mfp.serve, "run", _refuse)
    exit_code = cli.main(["serve", "--host", "0.0.0.0"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert captured.out == ""
    assert "O-3" in captured.err


# --- serve: the G6 flags, reached through `mfp serve` ----------------------


def test_mfp_serve_offers_exactly_the_same_flags_as_the_packaged_sidecar() -> None:
    """The one property that matters: the two entry points cannot drift.

    Asserting the *set* rather than each flag is deliberate. A flag added to
    `add_serve_arguments()` for the sidecar and forgotten here would pass a
    per-flag test suite unchanged, which is precisely the failure G6 §6 asked
    to be closed.
    """
    from mfp.sidecar import build_parser as sidecar_parser

    def flags(parser) -> set[str]:
        serve = parser._subparsers._group_actions[0].choices["serve"]
        return {opt for action in serve._actions for opt in action.option_strings}

    assert flags(cli.build_parser()) == flags(sidecar_parser())


def test_serve_passes_every_flag_through_to_the_runtime(monkeypatch, tmp_path) -> None:
    """`lambda **kw: 0` would swallow a dropped flag; this reads them back."""
    import mfp.serve

    seen: dict[str, object] = {}
    monkeypatch.setattr(mfp.serve, "run", lambda **kw: seen.update(kw) or 0)

    dist = tmp_path / "dist"
    exit_code = cli.main(
        ["serve", "--port", "0", "--ready-json", "--exit-on-stdin-eof",
         "--gui-dist", str(dist)]
    )

    assert exit_code == 0
    assert seen == {
        "host": None,
        "port": 0,
        "ready_json": True,
        "exit_on_stdin_eof": True,
        "gui_dist": str(dist),
    }


def test_serve_reports_an_unusable_gui_dist_as_a_usage_error(monkeypatch, capsys) -> None:
    """§7.4: refusing to start beats starting a server that renders a blank window."""
    import mfp.serve

    def _reject(**kwargs):
        raise ValueError("gui_dist 'C:\\nope' contains no index.html -- refusing ...")

    monkeypatch.setattr(mfp.serve, "run", _reject)
    exit_code = cli.main(["serve", "--gui-dist", "C:\\nope"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert captured.out == ""
    assert "usage_error" in captured.err and "index.html" in captured.err


def test_building_the_cli_parser_does_not_import_a_web_framework() -> None:
    """`build_parser()` imports `mfp.serve`; `mfp.serve` must stay import-cheap.

    Run in a fresh interpreter on purpose -- by the time this file runs,
    another test has long since put FastAPI in `sys.modules`. Measured cost of
    getting this wrong: every verb, `mfp doctor` included, pays ~400 ms it has
    no use for.
    """
    import subprocess
    import sys

    probe = subprocess.run(
        [sys.executable, "-c",
         "import sys; from mfp.cli import build_parser; build_parser();"
         " print('fastapi' in sys.modules or 'starlette' in sys.modules)"],
        capture_output=True, text=True, timeout=120,
    )

    assert probe.returncode == 0, probe.stderr
    assert probe.stdout.strip() == "False", probe.stdout


