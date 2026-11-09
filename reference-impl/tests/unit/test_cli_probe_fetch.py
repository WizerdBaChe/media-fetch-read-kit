"""`mfp probe` / `mfp fetch` CLI wiring (PSM §4.1, §4.2 -- milestone M8).

The M8 acceptance row is "multi-URL batch produces valid FetchResult; exit
codes match §4.2", and both halves are checked here against the real
argparse surface and the real `FetchResult` model. The adapter is faked;
everything between argv and the adapter is not.

Two things these tests guard that are easy to break and impossible to
notice: `--json` output must be the ONLY thing on stdout (the Skill parses
stdout), and the exit code must come from the taxonomy rather than from a
second mapping written here.
"""

from __future__ import annotations

import json

import pytest

from mfp import cli
from mfp.errors import (
    BudgetExhausted,
    DependencyMissingError,
    LinkExpired,
    LoginWallError,
    UpstreamStructureChange,
)
from mfp.models import FetchResult, Manifest
from tests.unit.test_pipeline import FakeAdapter, FakeBudget, make_manifest

IG_URL = "https://www.instagram.com/p/ABC123/"
IG_URL_2 = "https://www.instagram.com/reel/DEF456/"


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path, monkeypatch):
    """No real %APPDATA%, no real governor state, no real network."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr("mfp.pipeline.FetchBudgetGovernor", lambda config: FakeBudget())
    yield


@pytest.fixture
def adapter(monkeypatch):
    """Install one fake adapter for every platform the CLI might resolve."""
    installed = FakeAdapter()
    monkeypatch.setattr(
        "mfp.pipeline.build_adapter", lambda platform, *, state_dir: installed
    )
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: installed)
    )
    return installed


def out_of(capsys) -> tuple[str, str]:
    captured = capsys.readouterr()
    return captured.out, captured.err


# --- probe -------------------------------------------------------------------


def test_probe_json_is_the_only_thing_on_stdout(adapter, capsys) -> None:
    code = cli.main(["probe", IG_URL, "--json"])
    stdout, stderr = out_of(capsys)

    payload = json.loads(stdout)  # would raise if anything else were printed
    assert payload["schemaVersion"] == 1
    assert payload["results"][0]["manifest"]["schemaVersion"] == 1
    assert code == 0
    assert "probing" in stderr, "human progress belongs on stderr, and must exist"


def test_probe_human_output_never_touches_stdout(adapter, capsys) -> None:
    cli.main(["probe", IG_URL])
    stdout, stderr = out_of(capsys)
    assert stdout == ""
    assert "OK" in stderr


def test_probe_reports_every_url_in_a_batch(adapter, capsys) -> None:
    code = cli.main(["probe", IG_URL, IG_URL_2, "--json"])
    payload = json.loads(out_of(capsys)[0])
    assert len(payload["results"]) == 2
    assert code == 0


def test_probe_exit_code_comes_from_the_taxonomy(monkeypatch, capsys) -> None:
    failing = FakeAdapter(raises={IG_URL: UpstreamStructureChange("payload moved")})
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: failing)
    )
    assert cli.main(["probe", IG_URL, "--json"]) == 5


# --- fetch: the M8 acceptance row --------------------------------------------


def test_a_multi_url_batch_produces_a_valid_fetch_result(adapter, capsys) -> None:
    """The M8 acceptance row, checked by validating the emitted JSON against
    the model rather than by eyeballing keys."""
    code = cli.main(["fetch", IG_URL, IG_URL_2, "--json", "--out", "D:/out"])
    stdout, _ = out_of(capsys)

    result = FetchResult.model_validate_json(stdout)
    assert result.schema_version == 1
    assert len(result.posts) == 2
    assert {row.post_id for row in result.items} == {"ABC123", "DEF456"}
    assert result.ok is True
    assert code == 0


def test_the_silent_video_opt_in_reaches_the_adapter_and_is_off_by_default(
    adapter, capsys
) -> None:
    """`--allow-silent-video` is only worth having if it arrives. Everything
    between argv and the adapter is real here, so a flag that stops being
    threaded through `build_context` fails here rather than by quietly
    refusing a download the user asked to allow."""
    seen: list[bool] = []
    scripted = adapter.fetch

    def recording(manifest, policy, ctx):
        seen.append(ctx.allow_silent_video)
        return scripted(manifest, policy, ctx)

    adapter.fetch = recording

    cli.main(["fetch", IG_URL, "--json", "--out", "D:/out"])
    cli.main(["fetch", IG_URL, "--json", "--out", "D:/out", "--allow-silent-video"])
    out_of(capsys)

    assert seen == [False, True]


def test_fetch_human_output_never_touches_stdout(adapter, capsys) -> None:
    cli.main(["fetch", IG_URL, "--out", "D:/out"])
    stdout, stderr = out_of(capsys)
    assert stdout == ""
    assert "budget:" in stderr


@pytest.mark.parametrize(
    "error,expected",
    [
        (UpstreamStructureChange("moved"), 5),
        (DependencyMissingError("no ffmpeg"), 6),
        (LoginWallError("wall"), 4),
        (BudgetExhausted("spent"), 7),
        (LinkExpired("dead signature"), 1),
    ],
    ids=["structure", "dependency", "blocked", "budget", "expired"],
)
def test_fetch_exit_codes_match_section_4_2(monkeypatch, capsys, error, expected: int) -> None:
    failing = FakeAdapter(fetch_raises={"https://host/p/ABC123/": error})
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: failing)
    )
    assert cli.main(["fetch", IG_URL, "--json", "--out", "D:/out"]) == expected


def test_an_unsupported_url_exits_3(adapter, capsys) -> None:
    assert cli.main(["fetch", "https://www.instagram.com/someuser/", "--json"]) == 3


def test_a_partly_failed_batch_exits_1(monkeypatch, capsys) -> None:
    """Successes are retained -- §4.2's definition of exit 1 -- so the
    result must still carry the post that worked."""
    failing = FakeAdapter(
        fetch_raises={"https://host/p/ABC123/": LinkExpired("dead")},
    )
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: failing)
    )
    code = cli.main(["fetch", IG_URL, IG_URL_2, "--json", "--out", "D:/out"])
    result = FetchResult.model_validate_json(out_of(capsys)[0])

    assert code == 1
    assert [p.ok for p in result.posts] == [False, True]


# --- fetch: usage errors all exit 2 ------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["fetch"],
        ["fetch", IG_URL, "--manifest", "m.json"],
        ["fetch", IG_URL, "--policy", "max-height:banana"],
        ["fetch", IG_URL, "--platform", "gallerydl"],
    ],
    ids=["nothing-to-do", "urls-and-manifest", "bad-policy", "unbuilt-adapter"],
)
def test_usage_errors_exit_2(adapter, capsys, argv) -> None:
    assert cli.main(argv) == 2
    assert argv[0] in out_of(capsys)[1]


def test_select_across_more_than_one_post_is_refused(adapter, capsys) -> None:
    """Applying one index spec to posts of different lengths either errors
    confusingly on the short one or silently means something different for
    each. Refusing is the honest third option."""
    code = cli.main(["fetch", IG_URL, IG_URL_2, "--select", "0", "--json"])
    assert code == 2
    assert "--select applies to a single post" in out_of(capsys)[1]


def test_select_is_validated_against_the_items_that_exist(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for",
        lambda state_dir: (lambda platform: FakeAdapter(items=3)),
    )
    assert cli.main(["fetch", IG_URL, "--select", "0,9", "--json"]) == 2


def test_select_narrows_the_transfer(monkeypatch, capsys) -> None:
    installed = FakeAdapter(items=3)
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: installed)
    )
    seen: list[object] = []
    original = installed.fetch

    def spy(manifest, policy, ctx):
        seen.append(ctx.select)
        return original(manifest, policy, ctx)

    installed.fetch = spy  # type: ignore[method-assign]
    assert cli.main(["fetch", IG_URL, "--select", "0,2", "--json", "--out", "D:/out"]) == 0
    assert seen == [{0, 2}]


# --- fetch --manifest / --dry-run --------------------------------------------


def test_fetch_from_a_saved_manifest_never_probes(adapter, tmp_path, capsys) -> None:
    """The reason probe and fetch are separate verbs: re-fetching at another
    quality must not cost a page read."""
    path = tmp_path / "manifest.json"
    path.write_text(make_manifest("ABC").model_dump_json(by_alias=True), encoding="utf-8")

    code = cli.main(["fetch", "--manifest", str(path), "--json", "--out", "D:/out"])

    assert code == 0
    assert adapter.probed == []
    assert adapter.fetched == ["https://host/p/ABC/"]


def test_dry_run_reports_paths_and_moves_nothing(adapter, tmp_path, capsys) -> None:
    code = cli.main(
        ["fetch", IG_URL, "--dry-run", "--json", "--out", str(tmp_path / "out")]
    )
    result = FetchResult.model_validate_json(out_of(capsys)[0])

    assert code == 0
    assert result.dry_run is True
    assert adapter.fetched == []
    assert result.items[0].path is not None
    assert not (tmp_path / "out").exists()


def test_dry_run_human_output_says_it_is_a_plan(adapter, tmp_path, capsys) -> None:
    cli.main(["fetch", IG_URL, "--dry-run", "--out", str(tmp_path / "out")])
    assert "would write" in out_of(capsys)[1]


# --- progress ----------------------------------------------------------------


class _Recorder:
    def __init__(self, tty: bool) -> None:
        self.lines: list[str] = []
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty

    def write(self, text: str) -> None:
        self.lines.append(text)

    def flush(self) -> None:
        pass


def _event(index: int = 0, phase: str = "transferring"):
    from mfp.download import ProgressEvent

    return ProgressEvent(
        item_index=index,
        phase=phase,  # type: ignore[arg-type]
        stream="media",
        bytes_done=1_048_576,
        bytes_total=4_194_304,
        bytes_per_sec=524_288.0,
        eta_seconds=6.0,
    )


def test_progress_rewrites_one_line_on_a_terminal() -> None:
    stream = _Recorder(tty=True)
    printer = cli._ProgressPrinter(stream)
    printer(_event())
    printer(_event())
    assert all(text.startswith("\r") for text in stream.lines if text.strip())
    printer.done()
    assert stream.lines[-1] == "\n"


def test_progress_is_readable_when_stderr_is_a_file() -> None:
    """`mfp fetch 2> log.txt` full of carriage returns is one unreadable
    line, and the log is exactly where someone looks after a failure."""
    stream = _Recorder(tty=False)
    printer = cli._ProgressPrinter(stream)
    printer(_event())
    printer(_event())  # same phase, same item: not repeated
    printer(_event(phase="muxing"))
    printer.done()

    written = "".join(stream.lines)
    assert "\r" not in written
    assert written.count("[0]") == 2
    assert "muxing" in written


def test_a_manifest_written_by_fetch_can_be_read_back(adapter, tmp_path) -> None:
    """The round trip §4.1 promises: probe to a file, fetch from the file."""
    from mfp.pipeline import load_manifests

    path = tmp_path / "probe.json"
    path.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "results": [
                    {
                        "url": IG_URL,
                        "status": "ok",
                        "platform": "instagram",
                        "manifest": json.loads(make_manifest("ABC").model_dump_json(by_alias=True)),
                        "errorCode": None,
                        "errorDetail": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    manifests = load_manifests(path)
    assert isinstance(manifests[0], Manifest)
    assert cli.main(["fetch", "--manifest", str(path), "--json", "--out", "D:/out"]) == 0


# --- the human output nobody reads until something breaks --------------------


def test_a_failed_probe_says_what_and_why_on_stderr(monkeypatch, capsys) -> None:
    failing = FakeAdapter(raises={IG_URL: UpstreamStructureChange("payload moved")})
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: failing)
    )
    cli.main(["probe", IG_URL])
    _, stderr = out_of(capsys)
    assert "FAIL" in stderr
    assert "upstream_structure_change" in stderr
    assert "payload moved" in stderr


def test_a_stopped_probe_batch_names_the_stop_and_the_skipped_urls(
    monkeypatch, capsys
) -> None:
    failing = FakeAdapter(raises={IG_URL: BudgetExhausted("hour spent")})
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: failing)
    )
    assert cli.main(["probe", IG_URL, IG_URL_2]) == 7
    _, stderr = out_of(capsys)
    assert "SKIP" in stderr
    assert "batch stopped: budget_exhausted" in stderr


def test_a_degraded_manifest_says_so_in_the_probe_summary(monkeypatch, capsys) -> None:
    """§14.1: the user must not have to read JSON to learn that `best` meant
    something weaker here."""
    degraded = make_manifest("ABC")
    degraded.degraded = True
    degraded.degraded_reason = "ffmpeg_missing_progressive_only: ..."

    class _Degrading(FakeAdapter):
        def probe(self, url, ctx):
            return degraded

    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: _Degrading())
    )
    cli.main(["probe", IG_URL])
    assert "DEGRADED" in out_of(capsys)[1]


def test_a_failed_fetch_reports_the_post_and_the_stop_on_stderr(
    monkeypatch, capsys
) -> None:
    failing = FakeAdapter(fetch_raises={"https://host/p/ABC123/": LoginWallError("wall")})
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for", lambda state_dir: (lambda platform: failing)
    )
    assert cli.main(["fetch", IG_URL, "--out", "D:/out"]) == 4
    _, stderr = out_of(capsys)
    assert "FAIL" in stderr and "login_wall" in stderr
    assert "stopped: blocked" in stderr


def test_a_failed_item_is_named_in_the_summary(monkeypatch, capsys) -> None:
    from mfp.models import FetchResultBudget, FetchResultItem

    partial = FetchResult(
        ok=False,
        output_root="D:/out",
        items=[
            FetchResultItem(index=0, status="ok", path="D:/out/a.jpg", bytes=2_097_152),
            FetchResultItem(
                index=1,
                status="failed",
                error_code="media_transfer_failed",
                error_detail="truncated at 40%",
            ),
        ],
        budget=FetchResultBudget(platform="instagram", requests_used=2, requests_remaining=118),
    )
    monkeypatch.setattr(
        "mfp.pipeline.default_adapter_for",
        lambda state_dir: (lambda platform: FakeAdapter(fetch_result=partial)),
    )

    assert cli.main(["fetch", IG_URL, "--out", "D:/out"]) == 1
    _, stderr = out_of(capsys)
    assert "wrote D:/out/a.jpg (2.0 MiB)" in stderr
    assert "item 1 FAILED [media_transfer_failed] truncated at 40%" in stderr


def test_forcing_an_adapter_bypasses_detection(monkeypatch, capsys) -> None:
    """`--platform instagram` on a URL `platform_of` does not recognise is
    the whole reason the flag exists."""
    installed = FakeAdapter()
    seen: list[str] = []

    def build(platform, *, state_dir):
        seen.append(platform)
        return installed

    monkeypatch.setattr("mfp.pipeline.build_adapter", build)
    assert cli.main(["probe", "https://www.instagram.com/someuser/", "--platform", "instagram"]) == 0
    assert seen == ["instagram"]


# --- Ctrl-C ------------------------------------------------------------------


def test_ctrl_c_asks_the_transfer_to_stop_rather_than_killing_the_process(capsys) -> None:
    """A killed process leaves a `.part` whose sidecar says it is resumable
    and a FetchResult nobody received."""
    import signal

    from mfp.pipeline import build_context
    from mfp.config import AppConfig

    ctx = build_context(AppConfig(), governor=FakeBudget())
    original = cli._install_cancel(ctx)
    try:
        handler = signal.getsignal(signal.SIGINT)
        assert callable(handler) and handler is not original
        handler(signal.SIGINT, None)

        assert ctx.cancel is True
        assert "cancelling after the current chunk" in out_of(capsys)[1]
        assert signal.getsignal(signal.SIGINT) is original, "a second Ctrl-C must be fatal"
    finally:
        signal.signal(signal.SIGINT, original)


def test_a_worker_thread_gets_no_signal_handler() -> None:
    """`signal.signal` only works on the main thread; the queue worker
    cancels through the queue and must not trip over this."""
    import threading

    from mfp.pipeline import build_context
    from mfp.config import AppConfig

    result: list[object] = []
    ctx = build_context(AppConfig(), governor=FakeBudget())
    thread = threading.Thread(target=lambda: result.append(cli._install_cancel(ctx)))
    thread.start()
    thread.join()

    assert result == [None]
