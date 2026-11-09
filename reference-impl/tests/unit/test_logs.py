"""Tests for the run log.

The rules being protected are the ones a person would be angry about if
they broke: a sweep that eats an error bundle, a signed URL written to a
file people attach to bug reports, and a logger that turns a working
download into a crash.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from mfp import logs


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    logs.configure(tmp_path / "logs")
    yield tmp_path / "logs"
    logs.configure(None)


def read_lines(root: Path) -> list[dict]:
    path = logs.action_log_path()
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class TestRecord:
    def test_one_line_per_call_with_the_shape_readers_branch_on(self, root):
        logs.record("queue.add", urls=2)
        (line,) = read_lines(root)
        assert line["event"] == "queue.add"
        assert line["urls"] == 2
        assert line["schema"] == logs.SCHEMA_VERSION
        assert line["ts"] and line["pid"]

    def test_none_valued_fields_are_left_out_rather_than_written_as_null(self, root):
        logs.record("queue.add", urls=1, note=None)
        (line,) = read_lines(root)
        assert "note" not in line

    def test_a_directory_that_cannot_be_written_does_not_raise(self, tmp_path):
        # A file where the directory should be: every mkdir under it fails.
        blocker = tmp_path / "blocked"
        blocker.write_text("not a directory", encoding="utf-8")
        logs.configure(blocker / "logs")
        try:
            logs.record("queue.add", urls=1)  # must not raise
        finally:
            logs.configure(None)


class TestAction:
    def test_a_finished_action_carries_its_duration_and_verdict(self, root):
        with logs.action("stack.run", source="hard") as payload:
            payload["strips"] = 24
        (line,) = read_lines(root)
        assert line["ok"] is True and line["strips"] == 24
        assert isinstance(line["ms"], int)

    def test_a_failed_action_is_recorded_and_the_error_still_propagates(self, root):
        with pytest.raises(ValueError):
            with logs.action("stack.run"):
                raise ValueError("no subtitle pixels")
        (line,) = read_lines(root)
        assert line["ok"] is False
        assert line["error"] == "ValueError"
        assert "no subtitle pixels" in line["detail"]


class TestSafeUrl:
    def test_the_query_string_goes_because_that_is_where_the_signature_is(self):
        signed = "https://cdn.example.com/v/abc.mp4?oe=68C1&oh=deadbeef&sig=xyz"
        assert logs.safe_url(signed) == "https://cdn.example.com/v/abc.mp4?…"

    def test_a_plain_url_is_left_alone(self):
        assert logs.safe_url("https://youtu.be/abc") == "https://youtu.be/abc"

    def test_a_process_line_summarises_its_arguments_through_the_same_filter(self, root):
        logs.ran("yt-dlp", args=["-J", "https://x.test/p?sig=secret"], code=0, ms=12)
        (line,) = read_lines(root)
        assert "secret" not in line["args"]
        assert line["program"] == "yt-dlp" and line["ok"] is True


class TestErrorBundles:
    def test_a_bundle_carries_the_command_the_stderr_and_the_evidence(self, root, tmp_path):
        frame = tmp_path / "preview.jpg"
        frame.write_bytes(b"\xff\xd8jpeg")
        bundle = logs.write_error_bundle(
            "stack",
            code="no_subtitle_pixels",
            detail="nothing bright in rows 1300-1545",
            params={"roi": "1300:1545"},
            command=["mfp", "stack", "C:/a b/v.mp4", "--roi", "1300:1545"],
            stderr="ffmpeg said things\n" * 50,
            evidence=[frame],
        )
        assert bundle is not None
        report = json.loads((bundle.path / "report.json").read_text(encoding="utf-8"))
        assert report["code"] == "no_subtitle_pixels"
        assert report["params"] == {"roi": "1300:1545"}
        # A path with a space has to survive as one argument, or the command
        # in the bundle is not the command that failed.
        assert '"C:/a b/v.mp4"' in (bundle.path / "command.txt").read_text(encoding="utf-8")
        assert (bundle.path / "stderr.txt").read_text(encoding="utf-8").count("\n") == 50
        assert (bundle.path / "evidence" / "preview.jpg").read_bytes() == b"\xff\xd8jpeg"

    def test_evidence_is_copied_so_a_cleaned_workdir_cannot_empty_the_bundle(
        self, root, tmp_path
    ):
        frame = tmp_path / "probe.png"
        frame.write_bytes(b"png")
        bundle = logs.write_error_bundle("stack", code="x", detail="y", evidence=[frame])
        frame.unlink()
        assert (bundle.path / "evidence" / "probe.png").is_file()

    def test_a_code_with_path_characters_cannot_escape_the_error_directory(self, root):
        bundle = logs.write_error_bundle("stack", code="../../etc/passwd", detail="y")
        assert bundle is not None
        assert bundle.path.parent == logs.error_root()


class TestSweep:
    def _daily(self, root: Path, day: datetime, text: str = "{}\n") -> Path:
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"actions-{day.strftime('%Y-%m-%d')}.jsonl"
        path.write_text(text, encoding="utf-8")
        return path

    def test_old_days_go_and_recent_ones_stay(self, root):
        now = datetime(2026, 8, 23, 12, 0)
        old = self._daily(root, now - timedelta(days=9))
        recent = self._daily(root, now - timedelta(days=1))
        report = logs.sweep_action_logs(3, now=now)
        assert not old.exists() and recent.exists()
        assert report.files == 1

    def test_today_is_never_eligible_however_short_the_retention(self, root):
        now = datetime(2026, 8, 23, 12, 0)
        today = self._daily(root, now)
        logs.sweep_action_logs(1, now=now)
        assert today.exists()

    def test_zero_means_off(self, root):
        now = datetime(2026, 8, 23, 12, 0)
        old = self._daily(root, now - timedelta(days=400))
        assert logs.sweep_action_logs(0, now=now).files == 0
        assert old.exists()

    def test_the_sweep_never_touches_an_error_bundle(self, root):
        now = datetime(2026, 8, 23, 12, 0)
        self._daily(root, now - timedelta(days=99))
        bundle = logs.write_error_bundle("stack", code="c", detail="d")
        logs.sweep_action_logs(1, now=now)
        assert bundle.path.is_dir(), "retention must not reach into errors/"

    def test_a_file_that_is_not_ours_is_left_where_it_is(self, root):
        root.mkdir(parents=True, exist_ok=True)
        stranger = root / "actions-not-a-date.jsonl"
        stranger.write_text("{}", encoding="utf-8")
        logs.sweep_action_logs(1, now=datetime(2026, 8, 23))
        assert stranger.exists()


class TestManualClearing:
    def test_clearing_logs_takes_today_as_well_and_says_so_in_the_new_file(self, root):
        logs.record("queue.add", urls=1)
        report = logs.clear_action_logs()
        assert report.files == 1
        (line,) = read_lines(root)
        assert line["event"] == "logs.cleared"

    def test_clearing_errors_leaves_the_daily_log_alone(self, root):
        logs.record("queue.add", urls=1)
        logs.write_error_bundle("stack", code="c", detail="d")
        report = logs.clear_error_bundles()
        assert report.bundles == 1
        assert not any(logs.error_root().iterdir())
        assert logs.action_log_path().is_file()

    def test_usage_reports_both_halves_separately(self, root, tmp_path):
        logs.record("queue.add", urls=1)
        frame = tmp_path / "f.png"
        frame.write_bytes(b"0123456789")
        logs.write_error_bundle("stack", code="c", detail="d", evidence=[frame])
        got = logs.usage()
        assert got["files"] == 1 and got["bundles"] == 1
        assert got["fileBytes"] > 0 and got["bundleBytes"] >= 10


class TestTail:
    def test_reads_back_the_last_lines(self, root):
        for i in range(5):
            logs.record("queue.add", urls=i)
        got = logs.tail(3)
        assert [line["urls"] for line in got] == [2, 3, 4]

    def test_a_torn_last_line_does_not_stop_the_whole_read(self, root):
        logs.record("queue.add", urls=1)
        with logs.action_log_path().open("a", encoding="utf-8") as fh:
            fh.write('{"event": "half-writ')
        assert [line["event"] for line in logs.tail()] == ["queue.add"]

    def test_no_log_yet_is_an_empty_list(self, root):
        assert logs.tail() == []


class TestAnnotate:
    def test_the_outcome_lands_on_the_line_of_the_action_that_produced_it(self, root):
        with logs.action("cli.stack", roi="1300:1545"):
            logs.annotate(strips=24, size="1080x5096")
        (line,) = read_lines(root)
        assert line["strips"] == 24 and line["size"] == "1080x5096"
        assert line["roi"] == "1300:1545"

    def test_outside_an_action_it_does_nothing_rather_than_raising(self, root):
        logs.annotate(strips=24)  # must not raise, must not write
        assert logs.tail() == []

    def test_one_action_cannot_write_into_another_s_line(self, root):
        with logs.action("cli.fetch"):
            with logs.action("cli.stack"):
                logs.annotate(strips=1)
        first, second = read_lines(root)
        assert first["event"] == "cli.stack" and first["strips"] == 1
        assert "strips" not in second
