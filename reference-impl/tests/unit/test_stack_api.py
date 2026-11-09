"""The `/v1/stack` surface: jobs, the frame picker, and the run log.

Nothing here runs ffmpeg. What is being tested is the surface -- what gets
refused before a thread is involved, what a job carries while it moves, and
that the command shown is the command run -- so `run_stack` is replaced and
the engine's own tests keep their job.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from mfp.config import AppConfig
from mfp.queue import TaskQueue
from mfp.server import stack_jobs
from mfp.server.app import create_app
from mfp.server.events import EventBroadcaster
from mfp.server.stack_jobs import StackRequest, equivalent_command
from mfp.stack import StackCancelled, StackResult

BASE_URL = "http://127.0.0.1:47821"


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"not really a video")
    return path


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    # `probe_video` is the one part of validation that shells out.
    monkeypatch.setattr(stack_jobs, "probe_video", lambda _p: (1080, 1920, 68.4))
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=EventBroadcaster(),
    )
    with TestClient(app, base_url=BASE_URL) as client:
        yield client


def wait_for(client: TestClient, job_id: str, *states, timeout: float = 5.0) -> dict:
    """Poll one job until it reaches one of `states`.

    Polling rather than reading the event stream: the states are what the
    workspace acts on, and a test that asserts them through a second
    mechanism would pass while the thing the GUI reads stayed broken.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/v1/stack/{job_id}").json()
        if job["state"] in states:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job stayed in {job['state']}, wanted one of {states}")


def body(video, **overrides) -> dict:
    payload = {"video": str(video), "roi": "1300:1545"}
    payload.update(overrides)
    return payload


class TestValidation:
    """Everything refusable is refused at the door, not thirty seconds in."""

    def test_two_caption_sources_is_a_400(self, client, video):
        response = client.post(
            "/v1/stack", json=body(video, subs="C:/c.srt", roi="1300:1545")
        )
        assert response.status_code == 400
        assert response.json()["errorCode"] == "usage_error"

    def test_neither_source_is_a_400_that_says_detection_is_unreliable(
        self, client, video
    ):
        response = client.post("/v1/stack", json={"video": str(video)})
        assert response.status_code == 400
        assert "not reliable" in response.json()["message"]

    def test_a_video_that_is_not_there_is_a_400(self, client, tmp_path):
        response = client.post(
            "/v1/stack", json={"video": str(tmp_path / "nope.mp4"), "roi": "1:2"}
        )
        assert response.status_code == 400

    def test_an_unknown_setting_is_refused_with_the_whole_list(self, client, video):
        response = client.post(
            "/v1/stack", json=body(video, settings={"fontsize": "20"})
        )
        assert response.status_code == 400
        assert "transcript_chars" in response.json()["message"]

    def test_an_unreadable_timecode_is_refused(self, client, video):
        response = client.post("/v1/stack", json=body(video, start="half past"))
        assert response.status_code == 400


class TestCommandPreview:
    def test_the_line_shown_is_the_line_that_would_run(self, client, video):
        payload = body(video, start="3:21", end="4:00", settings={"font_size": "18"})
        response = client.post("/v1/stack:command", json=payload)
        assert response.status_code == 200
        shown = response.json()["command"]
        # The same builder the job uses, which is the point: one renderer,
        # so what the workspace displays cannot drift from what runs.
        assert shown == equivalent_command(StackRequest(**payload))
        assert shown[:2] == ["mfp", "stack"]
        assert "--set" in shown and "font_size=18" in shown

    def test_previewing_a_command_starts_nothing(self, client, video):
        client.post("/v1/stack:command", json=body(video))
        assert client.get("/v1/stack").json() == []

    def test_defaults_are_left_out_of_the_line(self, client, video):
        shown = client.post("/v1/stack:command", json=body(video, preview=False)).json()
        assert "--sub-lang" not in shown["command"]
        assert "--preview" not in shown["command"]


class TestRunning:
    def _finish(self, monkeypatch, out_name="clip-stack.jpg"):
        def fake_run(**kwargs):
            out = kwargs["out"]
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"\xff\xd8jpeg")
            return StackResult(
                output=out, preview=None, strips=24, cues_found=30,
                dropped_blank=1, band=(1300, 1545), source="hard",
                width=1080, height=5096,
            )

        monkeypatch.setattr(stack_jobs, "run_stack", fake_run)

    def test_a_job_runs_and_carries_what_it_produced(self, client, video, monkeypatch):
        self._finish(monkeypatch)
        created = client.post("/v1/stack", json=body(video)).json()
        assert created["state"] in ("QUEUED", "PREPARING", "RUNNING")
        job = wait_for(client, created["id"], "COMPLETED")
        assert job["strips"] == 24 and job["cuesFound"] == 30
        assert (job["width"], job["height"]) == (1080, 5096)
        assert job["source"] == "hard"
        assert job["output"].endswith(".jpg")
        assert job["finishedAt"]

    def test_the_job_records_the_command_it_ran(self, client, video, monkeypatch):
        self._finish(monkeypatch)
        created = client.post("/v1/stack", json=body(video, start="0:30")).json()
        assert "--from" in created["command"] and "0:30" in created["command"]

    def test_a_failure_becomes_a_state_with_a_code_and_a_bundle(
        self, client, video, monkeypatch
    ):
        from mfp.stack import NoSubtitlePixelsInBand

        def fake_run(**kwargs):
            raise NoSubtitlePixelsInBand("nothing bright in rows 1300-1545")

        monkeypatch.setattr(stack_jobs, "run_stack", fake_run)
        created = client.post("/v1/stack", json=body(video)).json()
        job = wait_for(client, created["id"], "FAILED")
        assert job["errorCode"] == "no_subtitle_pixels_in_band"
        assert "1300-1545" in job["errorDetail"]
        # The evidence has somewhere to be opened from.
        assert job["errorBundle"]

    def test_a_cancelled_run_is_not_a_failure(self, client, video, monkeypatch):
        def fake_run(**kwargs):
            raise StackCancelled()

        monkeypatch.setattr(stack_jobs, "run_stack", fake_run)
        created = client.post("/v1/stack", json=body(video)).json()
        job = wait_for(client, created["id"], "CANCELLED")
        assert job["errorCode"] is None and job["errorBundle"] is None

    def test_cancelling_a_job_that_already_finished_is_not_an_error(
        self, client, video, monkeypatch
    ):
        self._finish(monkeypatch)
        created = client.post("/v1/stack", json=body(video)).json()
        wait_for(client, created["id"], "COMPLETED")
        response = client.post(f"/v1/stack/{created['id']}:cancel")
        assert response.status_code == 200
        assert response.json()["state"] == "COMPLETED"

    def test_an_unknown_job_is_a_404(self, client):
        response = client.get("/v1/stack/nosuchjob")
        assert response.status_code == 404
        assert response.json()["errorCode"] == "stack_job_not_found"


class TestImages:
    def test_the_image_is_served_by_job_id_and_only_by_job_id(
        self, client, video, monkeypatch
    ):
        """No route takes a path to read back: the caller may name a job, not
        a file on this machine."""
        TestRunning()._finish(monkeypatch)
        created = client.post("/v1/stack", json=body(video)).json()
        wait_for(client, created["id"], "COMPLETED")
        response = client.get(f"/v1/stack/{created['id']}/image")
        assert response.status_code == 200
        assert response.content == b"\xff\xd8jpeg"

    def test_asking_for_a_preview_that_was_not_made_is_a_400(
        self, client, video, monkeypatch
    ):
        TestRunning()._finish(monkeypatch)
        created = client.post("/v1/stack", json=body(video)).json()
        wait_for(client, created["id"], "COMPLETED")
        response = client.get(f"/v1/stack/{created['id']}/image?kind=preview")
        assert response.status_code == 400

    def test_an_unknown_image_kind_is_refused_by_the_route_itself(self, client):
        assert client.get("/v1/stack/whatever/image?kind=passwd").status_code == 422


class TestLogRoutes:
    def test_reading_the_log_reports_both_halves_and_the_retention(self, client):
        from mfp import logs

        logs.record("queue.add", urls=1)
        logs.write_error_bundle("stack", code="c", detail="d")
        body_ = client.get("/v1/logs").json()
        assert body_["files"] >= 1 and body_["bundles"] == 1
        assert body_["retentionDays"] == 3
        assert body_["logDir"] and body_["errorDir"]
        assert any(line["event"] == "queue.add" for line in body_["lines"])

    def test_clearing_logs_leaves_the_error_bundles_alone(self, client):
        from mfp import logs

        logs.record("queue.add", urls=1)
        logs.write_error_bundle("stack", code="c", detail="d")
        cleared = client.post("/v1/logs:clear").json()
        assert cleared["files"] >= 1
        assert client.get("/v1/logs").json()["bundles"] == 1

    def test_clearing_errors_leaves_the_log_alone(self, client):
        from mfp import logs

        logs.record("queue.add", urls=1)
        logs.write_error_bundle("stack", code="c", detail="d")
        cleared = client.post("/v1/logs:clearErrors").json()
        assert cleared["bundles"] == 1
        after = client.get("/v1/logs").json()
        assert after["bundles"] == 0 and after["files"] >= 1
