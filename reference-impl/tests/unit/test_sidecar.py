"""Tests for `mfp.sidecar` -- the packaged binary's entry point (G6 §4.3).

Two things are being protected here.

The first is the **stdout contract**: the Electron shell parses stdout and
nothing else, so exactly one line may ever appear there. Every failure path
below therefore asserts that stdout stayed empty.

The second is **exit codes**. The shell distinguishes "you invoked me wrong"
(2) from "something in the environment stopped me" (1), and the §8.1 dialog
text depends on getting that right.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from mfp.config import AppConfig
from mfp.errors import QueueLocked
from mfp.sidecar import build_parser, main
from mfp.serve import NonLoopbackBind


class TestParser:
    def test_a_bare_serve_leaves_every_g6_flag_off(self) -> None:
        """§7.1: 'every one is opt-in'. If any of these defaulted to on, a
        plain `serve` would start printing JSON at a shell prompt or exit
        the moment stdin was not a pipe."""
        args = build_parser().parse_args(["serve"])
        assert args.host is None
        assert args.port is None
        assert args.ready_json is False
        assert args.exit_on_stdin_eof is False
        assert args.gui_dist is None

    def test_the_full_shell_invocation_parses_exactly_as_specified(self) -> None:
        args = build_parser().parse_args(
            [
                "serve",
                "--port",
                "0",
                "--ready-json",
                "--exit-on-stdin-eof",
                "--gui-dist",
                "C:/resources/gui",
            ]
        )
        assert (args.port, args.ready_json, args.exit_on_stdin_eof) == (0, True, True)
        assert args.gui_dist == "C:/resources/gui"

    def test_a_missing_subcommand_is_a_usage_error(self) -> None:
        with pytest.raises(SystemExit) as exc:
            build_parser().parse_args([])
        assert exc.value.code == 2


class TestMain:
    def test_a_successful_serve_returns_zero(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[dict[str, object]] = []
        monkeypatch.setattr("mfp.serve.run", lambda **kw: seen.append(kw) or 0)

        assert main(["serve", "--port", "0", "--ready-json"]) == 0
        assert seen[0]["port"] == 0
        assert seen[0]["ready_json"] is True

    @pytest.mark.parametrize(
        ("raised", "code", "tag"),
        [
            (NonLoopbackBind("refusing to bind '0.0.0.0'"), 2, "usage_error"),
            (QueueLocked("another process (PID 4242) holds it"), 1, "queue_locked"),
            (ValueError("gui_dist contains no index.html"), 2, "usage_error"),
            (OSError("address already in use"), 1, "bind_failed"),
        ],
    )
    def test_every_startup_failure_is_named_on_stderr_and_none_on_stdout(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        raised: Exception,
        code: int,
        tag: str,
    ) -> None:
        def _boom(**_kwargs: object) -> int:
            raise raised

        monkeypatch.setattr("mfp.serve.run", _boom)

        assert main(["serve"]) == code

        captured = capsys.readouterr()
        assert captured.out == "", "stdout carries the ready line and nothing else"
        assert captured.err.startswith(f"serve: {tag}: ")

    def test_the_queue_locked_message_keeps_the_pid_the_dialog_needs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """§8.1 renders 「另一個 media-fetch-pipeline 正在執行（PID n）」, so
        the PID has to survive the trip through stderr."""
        monkeypatch.setattr("mfp.serve.default_queue_path", lambda: tmp_path / "queue.json")
        monkeypatch.setattr("mfp.serve.load_config", AppConfig)
        (tmp_path / "queue.lock").write_text(
            json.dumps({"pid": os.getpid()}), encoding="utf-8"
        )

        assert main(["serve", "--port", "0"]) == 1

        captured = capsys.readouterr()
        assert "queue_locked" in captured.err
        assert str(os.getpid()) in captured.err
        assert captured.out == ""
