"""The paste-time gate, at the two doors that can reach the queue.

`/input/parse` is what the GUI calls; `POST /v1/queue` is what an agent or a
second client can call without ever asking for a preview. A gate on one of
them is not a gate -- that shape (a control only the polite caller passes
through) is the defect this project has now found in itself four times.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from mfp.config import AppConfig
from mfp.doctor import DoctorCheck, DoctorReport
from mfp.queue import TaskQueue
from mfp.server.app import create_app
from mfp.server.events import EventBroadcaster

BASE_URL = "http://127.0.0.1:47821"
YT = "https://www.youtube.com/watch?v=demoVideo01"
IG = "https://www.instagram.com/p/DemoPostA01/"


@pytest.fixture
def client(tmp_path) -> TestClient:
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=EventBroadcaster(),
        save_config=None,
    )
    # Pre-seed the cache so no test spawns a real yt-dlp. An unset cache is
    # covered separately below.
    app.state.blocked_platforms = {"youtube": "ytdlp_below_minimum"}
    return TestClient(app, base_url=BASE_URL)


def test_preview_reports_the_block_and_drops_the_item(client: TestClient) -> None:
    body = client.post("/v1/input/parse", json={"text": f"{IG}\n{YT}"}).json()

    assert [item["platform"] for item in body["items"]] == ["instagram"]
    assert body["report"]["blocked"] == [
        {"platform": "youtube", "reason": "ytdlp_below_minimum", "url": YT}
    ]


def test_the_add_door_applies_the_same_gate(client: TestClient) -> None:
    """Posting straight to /v1/queue must not get a blocked item queued."""
    response = client.post("/v1/queue", json={"text": f"{IG}\n{YT}"})

    assert response.status_code == 201
    body = response.json()
    assert [task["platform"] for task in body["tasks"]] == ["instagram"]
    assert len(body["report"]["blocked"]) == 1

    queued = client.get("/v1/queue").json()
    assert [task["platform"] for task in queued] == ["instagram"]


def test_an_unblocked_machine_queues_youtube_normally(client: TestClient) -> None:
    """The block is a state, not a policy: clearing it restores the item
    with no other change."""
    client.app.state.blocked_platforms = {}

    body = client.post("/v1/queue", json={"text": YT}).json()

    assert [task["platform"] for task in body["tasks"]] == ["youtube"]
    assert body["report"]["blocked"] == []


def test_doctor_refreshes_the_cache_so_a_fix_takes_effect(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The recovery path. A user who updates yt-dlp opens the Settings
    panel to check; that call must lift the block, or they would have to
    restart the app to be believed."""
    fixed = DoctorReport(
        ok=True,
        checks=[
            DoctorCheck(
                name="yt-dlp",
                found=True,
                ok=True,
                version="2026.08.18",
                version_status="ok",
            )
        ],
        exit_code=0,
    )
    monkeypatch.setattr("mfp.server.routes_config.run_doctor", lambda _config: fixed)

    assert client.post("/v1/input/parse", json={"text": YT}).json()["items"] == []
    client.get("/v1/doctor")
    assert client.post("/v1/input/parse", json={"text": YT}).json()["items"] != []


def test_a_doctor_that_raises_does_not_block_anything(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail open, deliberately. Refusing a download because our own check
    crashed takes something working away from the user on no evidence; the
    transfer layer still reports the real error if one occurs."""
    monkeypatch.setattr(
        "mfp.server.platform_gate.run_doctor",
        lambda _config: (_ for _ in ()).throw(OSError("no yt-dlp here")),
    )
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=EventBroadcaster(),
        save_config=None,
    )

    with TestClient(app, base_url=BASE_URL) as client:
        body = client.post("/v1/input/parse", json={"text": YT}).json()

    assert body["report"]["blocked"] == []
    assert [item["platform"] for item in body["items"]] == ["youtube"]


def test_the_cache_is_computed_once_not_per_keystroke(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`/input/parse` runs on every keystroke; `run_doctor` spawns three
    subprocesses. One must not imply the other."""
    calls: list[object] = []
    report = DoctorReport(
        ok=True,
        checks=[
            DoctorCheck(
                name="yt-dlp", found=True, ok=True, version="2026.08.18", version_status="ok"
            )
        ],
        exit_code=0,
    )

    def _counting_doctor(config):
        calls.append(config)
        return report

    monkeypatch.setattr("mfp.server.platform_gate.run_doctor", _counting_doctor)
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=EventBroadcaster(),
        save_config=None,
    )

    with TestClient(app, base_url=BASE_URL) as client:
        for _ in range(5):
            client.post("/v1/input/parse", json={"text": IG})

    assert len(calls) == 1
