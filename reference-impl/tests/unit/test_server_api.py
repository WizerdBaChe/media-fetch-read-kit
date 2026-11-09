"""Integration tests for the `/v1` HTTP surface (PSM Batch 2 GUI §4.1, §13).

Every endpoint in §4.1 and every error row in §11 that the server layer can
actually produce is exercised here. The app is built with a temp-dir queue,
so no test touches the user's real state.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from mfp.config import AppConfig
from mfp.server import app as app_module
from mfp.queue import TaskQueue
from mfp.server.app import API_PREFIX, ERROR_STATUS, create_app
from mfp.server.events import EventBroadcaster

IG = "https://www.instagram.com/p/DemoPostA01/"
IG2 = "https://www.instagram.com/reel/DemoPostB02/"

#: The guard (O-3) rejects TestClient's default "testserver" host, as it
#: should -- real deployments are reached at 127.0.0.1.
BASE_URL = "http://127.0.0.1:47821"


@pytest.fixture
def queue(tmp_path) -> TaskQueue:
    return TaskQueue(tmp_path / "queue.json")


@pytest.fixture
def broadcaster() -> EventBroadcaster:
    return EventBroadcaster()


@pytest.fixture
def client(queue, broadcaster, tmp_path) -> TestClient:
    saved: list[AppConfig] = []
    app = create_app(
        queue=queue,
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=broadcaster,
        save_config=saved.append,
    )
    app.state.saved_configs = saved
    return TestClient(app, base_url=BASE_URL)


def add(client: TestClient, text: str) -> dict:
    response = client.post("/v1/queue", json={"text": text})
    assert response.status_code == 201
    return response.json()


# --- health & shape ----------------------------------------------------------


def test_health_reports_the_api_version(client) -> None:
    payload = client.get("/v1/health").json()
    assert payload["ok"] is True
    assert payload["apiVersion"] == 1


def test_health_declares_what_this_build_cannot_do(client) -> None:
    """The GUI needs this to explain a stalled task instead of looking wedged.

    This app is built without a worker, so both flags are false -- and that
    is the answer, not a placeholder. The flag asks "can the start button do
    anything", so it is computed from whether anything is there to advance a
    task, never from whether the modules exist. See the companion test below
    for the same app with a worker.
    """
    caps = client.get("/v1/health").json()["capabilities"]
    assert caps == {"probe": False, "download": False}


class StubWorker:
    """Just the lifecycle surface `create_app` drives."""

    def __init__(self) -> None:
        self.started = False
        self.stopped = False
        self.submitted: list[tuple[str, str]] = []
        self.stops: list[str] = []

    def bind_dispatch(self, dispatch) -> None:
        self.dispatch = dispatch

    def bind_config(self, read_config) -> None:
        # Part of the lifecycle surface, same as `bind_dispatch`: the real
        # worker cannot see a settings change without it.
        self.read_config = read_config

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def submit(self, task, intent) -> None:
        self.submitted.append((task.id, intent))

    def request_stop(self, task_id: str) -> None:
        self.stops.append(task_id)


def test_health_reports_a_build_that_can_actually_download(queue, tmp_path) -> None:
    """M8: a worker exists, so the buttons do something and health says so."""
    worker = StubWorker()
    app = create_app(
        queue=queue,
        config=AppConfig(output_root=str(tmp_path / "out")),
        save_config=None,
        worker=worker,
    )
    with TestClient(app, base_url=BASE_URL) as client:
        caps = client.get("/v1/health").json()["capabilities"]

    assert caps == {"probe": True, "download": True}
    assert worker.started and worker.stopped, "and its lifecycle follows the app's"


def test_every_route_is_under_the_version_prefix(client) -> None:
    # /v1 is the frozen forward-compatibility seam: a route escaping it would
    # be unversionable later. Enumerated from the OpenAPI schema rather than
    # `app.routes`, because FastAPI wraps included routers in an opaque
    # object -- iterating `app.routes` would silently see almost nothing and
    # make this assertion vacuously true.
    paths = set(client.app.openapi()["paths"])
    assert paths, "no routes registered at all"
    assert all(p.startswith("/v1") for p in paths), sorted(paths)
    # The endpoints §4.1 promises must actually be there.
    assert {
        "/v1/input/parse",
        "/v1/queue",
        "/v1/queue/{task_id}",
        "/v1/queue:remove",
        "/v1/queue:clearCompleted",
        "/v1/queue:clearAll",
        "/v1/queue:sweep",
        "/v1/events",
        "/v1/config",
        "/v1/doctor",
    } <= paths


# --- input parsing -----------------------------------------------------------


def test_parse_endpoint_is_pure_and_does_not_enqueue(client) -> None:
    body = client.post("/v1/input/parse", json={"text": f"{IG}?igsh=xx{IG2}"}).json()
    assert len(body["items"]) == 2
    assert body["report"]["glued"] == 1
    assert body["report"]["trackingStripped"] == ["igsh"]
    assert client.get("/v1/queue").json() == []


def test_parse_reports_items_already_queued(client) -> None:
    add(client, IG)
    body = client.post("/v1/input/parse", json={"text": IG}).json()
    assert body["items"] == []
    assert body["report"]["alreadyInQueue"] == 1


def test_parse_of_prose_without_urls_returns_empty(client) -> None:
    body = client.post("/v1/input/parse", json={"text": "沒有網址的一段話"}).json()
    assert body["items"] == []


# --- add / list / get --------------------------------------------------------


def test_add_creates_tasks_and_returns_the_report(client) -> None:
    body = add(client, f"{IG}\n{IG2}")
    assert len(body["tasks"]) == 2
    assert body["report"]["duplicatesInBatch"] == 0
    assert all(t["state"] == "PARSED" for t in body["tasks"])


def test_add_is_idempotent_on_identity(client) -> None:
    add(client, IG)
    add(client, f"{IG}?igsh=different")
    assert len(client.get("/v1/queue").json()) == 1


def test_add_persists_immediately(client, queue, tmp_path) -> None:
    add(client, IG)
    reloaded = TaskQueue(tmp_path / "queue.json")
    assert len(reloaded.list()) == 1


def test_list_filters_by_state(client) -> None:
    task = add(client, IG)["tasks"][0]
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "PROBING"})
    assert len(client.get("/v1/queue", params={"state": "PROBING"}).json()) == 1
    assert client.get("/v1/queue", params={"state": "COMPLETED"}).json() == []


def test_list_rejects_an_unknown_state_value(client) -> None:
    assert client.get("/v1/queue", params={"state": "NOT_A_STATE"}).status_code == 422


def test_get_one_task(client) -> None:
    task = add(client, IG)["tasks"][0]
    assert client.get(f"/v1/queue/{task['id']}").json()["postId"] == "DemoPostA01"


def test_get_unknown_task_is_404(client) -> None:
    response = client.get("/v1/queue/ghost")
    assert response.status_code == 404
    assert response.json()["errorCode"] == "task_not_found"


# --- patch / policy pinning --------------------------------------------------


def test_patch_sets_and_pins_a_policy(client) -> None:
    task = add(client, IG)["tasks"][0]
    body = client.patch(f"/v1/queue/{task['id']}", json={"policy": "max-height:720"}).json()
    assert body["policy"] == "max-height:720"
    assert body["policyPinned"] is True


def test_patch_can_clear_a_pinned_policy(client) -> None:
    task = add(client, IG)["tasks"][0]
    client.patch(f"/v1/queue/{task['id']}", json={"policy": "smallest"})
    body = client.patch(f"/v1/queue/{task['id']}", json={"clearPolicy": True}).json()
    assert body["policy"] is None and body["policyPinned"] is False


# --- 一併存字幕 over the wire --------------------------------------------------


def test_add_without_write_subs_leaves_the_rows_inheriting(client) -> None:
    # The body every caller sent before the field existed. An agent that has
    # never heard of captions must keep the behaviour it had.
    task = add(client, IG)["tasks"][0]
    assert task["writeSubs"] is None and task["writeSubsPinned"] is False


@pytest.mark.parametrize("wanted", [True, False])
def test_add_pins_write_subs_for_the_paste_it_was_given(client, wanted: bool) -> None:
    response = client.post("/v1/queue", json={"text": IG, "writeSubs": wanted})
    task = response.json()["tasks"][0]
    assert task["writeSubs"] is wanted and task["writeSubsPinned"] is True


@pytest.mark.parametrize("wanted", [True, False])
def test_patch_sets_and_pins_write_subs(client, wanted: bool) -> None:
    task = add(client, IG)["tasks"][0]
    body = client.patch(f"/v1/queue/{task['id']}", json={"writeSubs": wanted}).json()
    assert body["writeSubs"] is wanted and body["writeSubsPinned"] is True


def test_patch_can_clear_a_pinned_write_subs(client) -> None:
    # `null` on the wire already means 「not mentioned in this PATCH」, which
    # is why the tri-state needs its own clear flag exactly as `policy` does.
    task = add(client, IG)["tasks"][0]
    client.patch(f"/v1/queue/{task['id']}", json={"writeSubs": True})
    body = client.patch(f"/v1/queue/{task['id']}", json={"clearWriteSubs": True}).json()
    assert body["writeSubs"] is None and body["writeSubsPinned"] is False


def test_a_patch_about_something_else_leaves_the_caption_pin_alone(client) -> None:
    # The failure this guards: `write_subs=None` in the request model meaning
    # 「go back to inheriting」 would make every unrelated PATCH silently
    # discard the row's override.
    task = add(client, IG)["tasks"][0]
    client.patch(f"/v1/queue/{task['id']}", json={"writeSubs": True})
    body = client.patch(f"/v1/queue/{task['id']}", json={"selected": False}).json()
    assert body["writeSubs"] is True and body["writeSubsPinned"] is True


def test_the_config_carries_the_caption_default(client) -> None:
    body = client.get("/v1/config").json()
    assert body["writeSubs"] is False

    body["writeSubs"] = True
    assert client.put("/v1/config", json=body).json()["writeSubs"] is True
    assert client.get("/v1/config").json()["writeSubs"] is True


def test_patch_updates_selection(client) -> None:
    task = add(client, IG)["tasks"][0]
    body = client.patch(
        f"/v1/queue/{task['id']}", json={"selected": False, "selectedIndices": [0, 2]}
    ).json()
    assert body["selected"] is False
    assert body["selectedIndices"] == [0, 2]


def test_patch_with_an_empty_body_changes_nothing(client) -> None:
    task = add(client, IG)["tasks"][0]
    body = client.patch(f"/v1/queue/{task['id']}", json={}).json()
    assert body["policy"] is None and body["selected"] is True


def test_patch_unknown_task_is_404(client) -> None:
    assert client.patch("/v1/queue/ghost", json={"policy": "best"}).status_code == 404


# --- transitions -------------------------------------------------------------


def test_transition_moves_a_task(client) -> None:
    task = add(client, IG)["tasks"][0]
    body = client.post(f"/v1/queue/{task['id']}:transition", json={"to": "PROBING"}).json()
    assert body["state"] == "PROBING"


def test_illegal_transition_is_409(client) -> None:
    task = add(client, IG)["tasks"][0]
    response = client.post(f"/v1/queue/{task['id']}:transition", json={"to": "COMPLETED"})
    assert response.status_code == 409
    assert response.json()["errorCode"] == "illegal_transition"


def test_transition_records_an_error_code(client) -> None:
    task = add(client, IG)["tasks"][0]
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "PROBING"})
    body = client.post(
        f"/v1/queue/{task['id']}:transition",
        json={"to": "FAILED", "errorCode": "upstream_structure_change"},
    ).json()
    assert body["errorCode"] == "upstream_structure_change"


# --- removal (O-6) -----------------------------------------------------------


def complete(client, task_id: str) -> None:
    for state in ("PROBING", "READY", "DOWNLOADING", "COMPLETED"):
        client.post(f"/v1/queue/{task_id}:transition", json={"to": state})


def test_delete_one_defaults_to_keeping_files(client) -> None:
    task = add(client, IG)["tasks"][0]
    body = client.delete(f"/v1/queue/{task['id']}").json()
    assert body["removed"] == 1
    assert body["outputFilesDeleted"] == 0


def test_delete_unknown_task_is_404_not_a_silent_no_op(client) -> None:
    assert client.delete("/v1/queue/ghost").status_code == 404


def test_remove_many_by_id_list(client) -> None:
    tasks = add(client, f"{IG}\n{IG2}")["tasks"]
    body = client.post(
        "/v1/queue:remove", json={"ids": [t["id"] for t in tasks]}
    ).json()
    assert body["removed"] == 2
    assert client.get("/v1/queue").json() == []


def test_remove_reports_in_flight_cancellations(client) -> None:
    task = add(client, IG)["tasks"][0]
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "PROBING"})
    body = client.post("/v1/queue:remove", json={"ids": [task["id"]]}).json()
    # The GUI's confirm dialog needs this number to say how many live items die.
    assert body["cancelledInFlight"] == 1


def test_clear_completed_leaves_unfinished_tasks(client) -> None:
    done, pending = add(client, f"{IG}\n{IG2}")["tasks"]
    complete(client, done["id"])
    body = client.post("/v1/queue:clearCompleted").json()
    assert body["removed"] == 1
    assert [t["id"] for t in client.get("/v1/queue").json()] == [pending["id"]]


def test_clear_all_empties_the_queue(client) -> None:
    add(client, f"{IG}\n{IG2}")
    assert client.post("/v1/queue:clearAll").json()["removed"] == 2
    assert client.get("/v1/queue").json() == []


def test_sweep_removes_nothing_when_everything_is_fresh(client) -> None:
    task = add(client, IG)["tasks"][0]
    complete(client, task["id"])
    assert client.post("/v1/queue:sweep", json={"maxAgeDays": 3}).json()["removed"] == 0


def test_sweep_with_zero_age_removes_completed_immediately_is_disabled(client) -> None:
    # maxAgeDays=0 means "disabled", not "remove everything" -- a footgun
    # worth pinning, since 0 reads as "immediately" at a glance.
    task = add(client, IG)["tasks"][0]
    complete(client, task["id"])
    assert client.post("/v1/queue:sweep", json={"maxAgeDays": 0}).json()["removed"] == 0
    assert len(client.get("/v1/queue").json()) == 1


def test_sweep_without_a_body_uses_the_three_day_default(client) -> None:
    assert client.post("/v1/queue:sweep").json()["removed"] == 0


def test_removal_persists(client, tmp_path) -> None:
    task = add(client, IG)["tasks"][0]
    client.delete(f"/v1/queue/{task['id']}")
    assert TaskQueue(tmp_path / "queue.json").list() == []


# --- config & doctor ---------------------------------------------------------


def test_get_config(client, tmp_path) -> None:
    assert client.get("/v1/config").json()["outputRoot"] == str(tmp_path / "out")


def test_put_config_replaces_and_saves(client, tmp_path) -> None:
    current = client.get("/v1/config").json()
    current["outputRoot"] = "D:/output/MediaGrabbed"
    assert client.put("/v1/config", json=current).status_code == 200
    assert client.get("/v1/config").json()["outputRoot"] == "D:/output/MediaGrabbed"
    assert client.app.state.saved_configs[-1].output_root == "D:/output/MediaGrabbed"


def test_put_config_rejects_a_malformed_body(client) -> None:
    assert client.put("/v1/config", json={"nope": True}).status_code == 422


def test_put_config_without_a_saver_still_updates_memory(queue, tmp_path) -> None:
    app = create_app(queue=queue, config=AppConfig(output_root=str(tmp_path)), save_config=None)
    with TestClient(app, base_url=BASE_URL) as c:
        body = c.get("/v1/config").json()
        body["policy"] = "smallest"
        assert c.put("/v1/config", json=body).json()["policy"] == "smallest"


def test_create_app_from_paths_builds_its_own_queue(tmp_path) -> None:
    from mfp.server.app import create_app_from_paths

    app = create_app_from_paths(
        queue_path=tmp_path / "queue.json", config=AppConfig(output_root=str(tmp_path))
    )
    with TestClient(app, base_url=BASE_URL) as c:
        assert c.get("/v1/queue").json() == []
        assert c.post("/v1/queue", json={"text": IG}).status_code == 201


def test_doctor_reports_checks(client) -> None:
    body = client.get("/v1/doctor").json()
    assert {c["name"] for c in body["checks"]} == {
        "yt-dlp",
        # No gallery-dl: nothing in the product invokes it, so a row for it
        # only told the reader they were missing something inert (2026-08-30).
        "ffmpeg",
        "javascript-runtime",
        "chrome",
    }


# --- events ------------------------------------------------------------------


class _FakeRequest:
    """Just enough Request for the /v1/events handler, which reads only
    `request.app.state.broadcaster`."""

    def __init__(self, app) -> None:
        self.app = app


def _find_route(app, path: str):
    """Locate a route by path, descending into included routers.

    FastAPI wraps `include_router` results in an opaque object: the real
    APIRoute lives one level down in `original_router.routes`, and it stores
    its path WITHOUT the prefix the wrapper applies. Both spellings are
    accepted so callers can pass the full public path.
    """
    wanted = {path, path.removeprefix(API_PREFIX)}
    stack = list(app.routes)
    while stack:
        route = stack.pop()
        if getattr(route, "path", None) in wanted:
            return route
        inner = getattr(route, "original_router", None)
        if inner is not None:
            stack.extend(inner.routes)
    raise AssertionError(f"route {path!r} not registered")


def test_events_endpoint_returns_an_sse_stream_and_subscribes(client, broadcaster) -> None:
    # Deliberately NOT driven through TestClient.stream(): /v1/events is an
    # unbounded generator by design, so consuming it from a test client
    # deadlocks. The stream's own behaviour is covered in test_events.py;
    # what belongs here is the wiring -- media type, cache headers, and that
    # hitting the route actually registers a subscriber.
    route = _find_route(client.app, "/v1/events")
    response = asyncio.run(route.endpoint(_FakeRequest(client.app)))

    assert response.media_type == "text/event-stream"
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert broadcaster.subscriber_count == 1


def test_a_published_event_reaches_a_subscriber_of_that_endpoint(client, broadcaster) -> None:
    route = _find_route(client.app, "/v1/events")
    asyncio.run(route.endpoint(_FakeRequest(client.app)))

    broadcaster.publish("notice", {"level": "info", "code": "hello", "message": "hi"})
    event, data = broadcaster._subscribers[0].get_nowait()
    assert (event, data["code"]) == ("notice", "hello")
    assert json.loads(json.dumps(data))["message"] == "hi"


def test_adding_a_task_broadcasts_it(client, broadcaster) -> None:
    subscriber = broadcaster.subscribe()
    add(client, IG)
    event, data = subscriber.get_nowait()
    assert event == "task"
    assert data["postId"] == "DemoPostA01"


def test_removal_broadcasts_the_state_change_before_the_notice(client, broadcaster) -> None:
    """R5-15: a second tab learns of a removal only through this stream.

    A `notice` is prose -- it says something happened without saying what to
    do about it, so the other tab went on showing a row the server no longer
    had (measured with two real tabs, 2026-08-16: server 22, both tabs 23).
    """
    task = add(client, IG)["tasks"][0]
    subscriber = broadcaster.subscribe()
    client.delete(f"/v1/queue/{task['id']}")

    event, data = subscriber.get_nowait()
    assert event == "removed"
    assert data == {"ids": [task["id"]]}

    event, data = subscriber.get_nowait()
    assert event == "notice"
    assert data["code"] == "records_removed"


def test_a_removal_that_removed_nothing_broadcasts_no_state_change(client, broadcaster) -> None:
    """An empty `removed` frame would make every listener rebuild for nothing."""
    add(client, IG)
    subscriber = broadcaster.subscribe()
    client.post("/v1/queue:remove", json={"ids": ["not-a-real-id"]})
    event, _ = subscriber.get_nowait()
    assert event == "notice"


def test_removal_reports_which_records_went(client) -> None:
    add(client, f"{IG}\n{IG2}")
    ids = [task["id"] for task in client.get("/v1/queue").json()]
    body = client.post("/v1/queue:remove", json={"ids": ids}).json()
    assert sorted(body["removedIds"]) == sorted(ids)


def test_clear_completed_reports_which_records_went(client) -> None:
    """The GUI used to re-fetch the whole queue to find out."""
    task = add(client, IG)["tasks"][0]
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "PROBING"})
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "READY"})
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "DOWNLOADING"})
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "COMPLETED"})

    body = client.post("/v1/queue:clearCompleted").json()
    assert body["removedIds"] == [task["id"]]


# --- error mapping -----------------------------------------------------------


def test_error_status_table_covers_the_taxonomy() -> None:
    # Every code the GUI is told to render (§11) must have a status mapping,
    # otherwise it silently becomes a 500.
    for code in (
        "unsupported_url",
        "upstream_structure_change",
        "link_expired",
        "budget_exhausted",
        "dependency_missing",
        "media_transfer_failed",
        "path_too_long",
        "chrome_default_profile",
    ):
        assert code in ERROR_STATUS


def test_unmapped_error_code_falls_back_to_500(client, queue, monkeypatch) -> None:
    from mfp.errors import MfpError

    class WeirdError(MfpError):
        error_code = "brand_new_code"

    def boom(*_args, **_kwargs):
        raise WeirdError("something unmapped")

    monkeypatch.setattr(TaskQueue, "known_ids", boom)
    response = client.post("/v1/input/parse", json={"text": IG})
    assert response.status_code == 500
    assert response.json()["errorCode"] == "brand_new_code"



# --- semantic action endpoints (PSM §4.1, audit A-1) -------------------------


def _drive(client, task_id: str, state: str) -> str:
    """Walk a task to `state` through the primitive endpoint."""
    path = {
        "PARSED": [],
        "PROBING": ["PROBING"],
        "READY": ["PROBING", "READY"],
        "DOWNLOADING": ["PROBING", "READY", "DOWNLOADING"],
        "PAUSED": ["PROBING", "READY", "DOWNLOADING", "PAUSED"],
        "COMPLETED": ["PROBING", "READY", "DOWNLOADING", "COMPLETED"],
        "FAILED": ["PROBING", "FAILED"],
        "EXPIRED": ["PROBING", "READY", "EXPIRED"],
        "CANCELLED": ["CANCELLED"],
    }[state]
    for step in path:
        response = client.post(f"/v1/queue/{task_id}:transition", json={"to": step})
        assert response.status_code == 200, response.text
    return task_id


def _seed(client, state: str, url: str = IG) -> str:
    return _drive(client, add(client, url)["tasks"][0]["id"], state)


def test_the_spec_4_1_action_endpoints_all_exist(client) -> None:
    """They are what EXT-4's Skill is documented to call."""
    paths = set(client.app.openapi()["paths"])
    for name in ("probe", "start", "pause", "cancel", "retry"):
        assert f"/v1/queue/{{task_id}}:{name}" in paths
    assert "/v1/queue:startAll" in paths
    assert "/v1/queue:pauseAll" in paths


@pytest.mark.parametrize(
    "state, action, expected",
    [
        ("PARSED", "probe", "PROBING"),
        ("PARSED", "start", "PROBING"),
        ("READY", "start", "DOWNLOADING"),
        ("DOWNLOADING", "pause", "PAUSED"),
        ("PAUSED", "start", "DOWNLOADING"),
        ("DOWNLOADING", "cancel", "CANCELLED"),
        ("FAILED", "retry", "PROBING"),
        ("COMPLETED", "retry", "PROBING"),
    ],
)
def test_action_endpoint_moves_the_task(client, state, action, expected) -> None:
    task_id = _seed(client, state)
    response = client.post(f"/v1/queue/{task_id}:{action}")
    assert response.status_code == 200, response.text
    assert response.json()["state"] == expected


def test_an_inapplicable_action_is_409_not_a_silent_noop(client) -> None:
    task_id = _seed(client, "COMPLETED")
    response = client.post(f"/v1/queue/{task_id}:pause")
    assert response.status_code == 409
    assert response.json()["errorCode"] == "illegal_transition"
    assert client.get(f"/v1/queue/{task_id}").json()["state"] == "COMPLETED"


def test_action_on_an_unknown_task_is_404(client) -> None:
    assert client.post("/v1/queue/nope:start").status_code == 404


def test_start_all_defaults_to_the_selected_rows(client) -> None:
    """The checkbox is the user's statement of what they meant (§6, §7.2)."""
    ready = _seed(client, "READY", IG)
    other = _seed(client, "READY", IG2)
    client.patch(f"/v1/queue/{other}", json={"selected": False})

    result = client.post("/v1/queue:startAll").json()

    assert result["changed"] == 1
    assert client.get(f"/v1/queue/{ready}").json()["state"] == "DOWNLOADING"
    assert client.get(f"/v1/queue/{other}").json()["state"] == "READY"


def test_start_all_skips_rather_than_failing_on_a_mixed_queue(client) -> None:
    _seed(client, "READY", IG)
    _seed(client, "COMPLETED", IG2)

    result = client.post("/v1/queue:startAll").json()

    assert result["changed"] == 1
    assert result["skipped"] == 1
    assert result["action"] == "start"


def test_pause_all_only_touches_downloading(client) -> None:
    downloading = _seed(client, "DOWNLOADING", IG)
    ready = _seed(client, "READY", IG2)

    result = client.post("/v1/queue:pauseAll").json()

    assert result["changed"] == 1
    assert client.get(f"/v1/queue/{downloading}").json()["state"] == "PAUSED"
    assert client.get(f"/v1/queue/{ready}").json()["state"] == "READY"


def test_bulk_action_accepts_an_explicit_id_list(client) -> None:
    first = _seed(client, "READY", IG)
    _seed(client, "READY", IG2)

    result = client.post("/v1/queue:startAll", json={"ids": [first]}).json()
    assert result["changed"] == 1


def test_an_action_is_persisted_before_the_response_returns(client, tmp_path) -> None:
    task_id = _seed(client, "READY")
    client.post(f"/v1/queue/{task_id}:start")
    reloaded = TaskQueue(tmp_path / "queue.json")
    # INV-4 demotes a persisted DOWNLOADING on load, which is itself the proof
    # that DOWNLOADING reached the file before the response returned.
    assert reloaded.get(task_id).state == "PAUSED"


# --- bulk selection (R5-14 / R5-15) ------------------------------------------


def test_select_all_is_one_request_not_one_per_row(client, broadcaster) -> None:
    """The defect this endpoint exists to remove.

    "Select all" used to PATCH each row. A browser allows six connections
    per origin over HTTP/1.1 and the event stream holds one for the life of
    the tab, so an N-row gesture starved every other request on the origin --
    including the second tab's stream (measured 2026-08-16).
    """
    add(client, f"{IG}\n{IG2}")
    client.post("/v1/queue:select", json={"selected": False})  # rows arrive ticked

    response = client.post("/v1/queue:select", json={"selected": True})
    assert response.status_code == 200

    body = response.json()
    assert body["action"] == "select"
    assert body["changed"] == 2
    assert all(task["selected"] for task in body["tasks"])
    assert all(task["selected"] for task in client.get("/v1/queue").json())


def test_select_can_target_named_rows_only(client) -> None:
    add(client, f"{IG}\n{IG2}")
    client.post("/v1/queue:select", json={"selected": False})
    first = client.get("/v1/queue").json()[0]["id"]

    client.post("/v1/queue:select", json={"ids": [first], "selected": True})
    by_id = {task["id"]: task["selected"] for task in client.get("/v1/queue").json()}
    assert by_id[first] is True
    assert sum(by_id.values()) == 1


def test_deselect_reports_itself_as_deselect(client) -> None:
    add(client, IG)
    body = client.post("/v1/queue:select", json={"selected": False}).json()
    assert body["action"] == "deselect"
    assert body["changed"] == 1


def test_selecting_what_is_already_selected_changes_nothing(client) -> None:
    """Idempotence is what keeps a double-click from broadcasting twice."""
    add(client, IG)
    assert client.post("/v1/queue:select", json={"selected": True}).json()["changed"] == 0


def test_select_skips_a_stale_id_instead_of_failing_the_gesture(client) -> None:
    """The caller's id list can race a removal; losing the other rows over
    one stale id would be the worse outcome."""
    add(client, IG)
    client.post("/v1/queue:select", json={"selected": False})
    real = client.get("/v1/queue").json()[0]["id"]
    body = client.post(
        "/v1/queue:select", json={"ids": [real, "gone-already"], "selected": True}
    ).json()
    assert body["changed"] == 1


def test_select_broadcasts_each_changed_row(client, broadcaster) -> None:
    add(client, f"{IG}\n{IG2}")
    subscriber = broadcaster.subscribe()
    client.post("/v1/queue:select", json={"selected": False})
    events = [subscriber.get_nowait() for _ in range(subscriber.qsize())]
    assert [name for name, _ in events].count("task") == 2


def test_select_persists_across_a_reload(client, queue) -> None:
    """R2-3: the checkbox lives on the server, not in the page."""
    add(client, IG)
    client.post("/v1/queue:select", json={"selected": False})
    reloaded = TaskQueue(queue._path)
    assert [task.selected for task in reloaded.list()] == [False]


def test_health_reports_how_many_streams_it_is_feeding(client, broadcaster) -> None:
    """Diagnosing R5-15 meant counting sockets with netstat. It should not
    have needed to."""
    assert client.get("/v1/health").json()["streamSubscribers"] == 0
    broadcaster.subscribe()
    assert client.get("/v1/health").json()["streamSubscribers"] == 1


# --- queueStats publication (audit B-1) --------------------------------------


def test_queue_stats_are_published_on_every_mutation(client, broadcaster) -> None:
    """B-1: specified in the PSM and consumed by the status bar since G4, but
    never published -- so the budget counter could not appear no matter what
    the governor did."""
    subscriber = broadcaster.subscribe()
    add(client, IG)
    events = [subscriber.get_nowait() for _ in range(subscriber.qsize())]
    assert "queueStats" in [name for name, _ in events]


def test_queue_stats_count_every_state_exactly_once(client, broadcaster) -> None:
    from mfp.server.routes_queue import (
        _ACTIVE_STATES,
        _DONE_STATES,
        _FAILED_STATES,
        _QUEUED_STATES,
    )
    from mfp.queue import LEGAL_TRANSITIONS

    buckets = _ACTIVE_STATES | _QUEUED_STATES | _DONE_STATES | _FAILED_STATES
    assert buckets == set(LEGAL_TRANSITIONS), "a state is missing from every counter"
    assert sum(map(len, (_ACTIVE_STATES, _QUEUED_STATES, _DONE_STATES, _FAILED_STATES))) == len(
        buckets
    ), "a state is counted twice"


def test_budget_remaining_is_null_rather_than_zero_without_a_governor(client, broadcaster) -> None:
    """Null renders as "—". Zero would read as "you are out of quota"."""
    subscriber = broadcaster.subscribe()
    add(client, IG)
    stats = next(
        payload
        for name, payload in (subscriber.get_nowait() for _ in range(subscriber.qsize()))
        if name == "queueStats"
    )
    assert stats["budgetRemainingThisHour"] is None
    assert stats["queued"] == 1


def test_budget_remaining_is_reported_when_a_governor_is_present(client, broadcaster) -> None:
    class FakeGovernor:
        def snapshot(self, platform):
            class Snap:
                requests_remaining_hour = 37

            return Snap()

    client.app.state.budget = FakeGovernor()
    subscriber = broadcaster.subscribe()
    add(client, IG)
    stats = next(
        payload
        for name, payload in (subscriber.get_nowait() for _ in range(subscriber.qsize()))
        if name == "queueStats"
    )
    assert stats["budgetRemainingThisHour"] == 37


def test_a_failing_governor_does_not_fail_the_mutation(client) -> None:
    class BrokenGovernor:
        def snapshot(self, platform):
            raise RuntimeError("state file locked")

    client.app.state.budget = BrokenGovernor()
    assert client.post("/v1/queue", json={"text": IG}).status_code == 201


# --- worker dispatch (M8) -----------------------------------------------------


@pytest.fixture
def worker_client(queue, broadcaster, tmp_path):
    """The same app, with a worker that records what it was asked to do."""
    worker = StubWorker()
    app = create_app(
        queue=queue,
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=broadcaster,
        save_config=None,
        worker=worker,
    )
    with TestClient(app, base_url=BASE_URL) as client:
        yield client, worker


@pytest.mark.parametrize(
    "action,intent",
    [("probe", "probe"), ("start", "start"), ("retry", "start")],
)
def test_an_action_that_means_work_reaches_the_worker(worker_client, action, intent) -> None:
    client, worker = worker_client
    task = add(client, "https://www.instagram.com/p/ABC123/")["tasks"][0]
    if action == "retry":
        client.post(f"/v1/queue/{task['id']}:cancel")
        worker.submitted.clear()

    assert client.post(f"/v1/queue/{task['id']}:{action}").status_code == 200
    assert worker.submitted == [(task["id"], intent)]


@pytest.mark.parametrize("action", ["pause", "cancel"])
def test_stopping_an_action_asks_the_transfer_to_unwind(worker_client, action) -> None:
    client, worker = worker_client
    task = add(client, "https://www.instagram.com/p/ABC123/")["tasks"][0]
    client.post(f"/v1/queue/{task['id']}:start")
    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "READY"})
    client.post(f"/v1/queue/{task['id']}:start")

    assert client.post(f"/v1/queue/{task['id']}:{action}").status_code == 200
    assert worker.stops == [task["id"]]


def test_start_all_submits_every_row_it_changed(worker_client) -> None:
    client, worker = worker_client
    added = add(
        client,
        "https://www.instagram.com/p/ABC123/\nhttps://www.instagram.com/p/DEF456/",
    )["tasks"]

    client.post("/v1/queue:startAll")

    assert sorted(worker.submitted) == sorted((t["id"], "start") for t in added)


def test_removing_a_row_stops_its_transfer(worker_client) -> None:
    """INV-8: a transfer must never outlive its own record. The queue
    deleted the `.part`; without this the worker keeps writing to it."""
    client, worker = worker_client
    task = add(client, "https://www.instagram.com/p/ABC123/")["tasks"][0]
    client.post(f"/v1/queue/{task['id']}:start")

    assert client.delete(f"/v1/queue/{task['id']}").status_code == 200
    assert worker.stops == [task["id"]]


def test_the_primitive_transition_endpoint_stays_a_primitive(worker_client) -> None:
    """`:transition` is documented as the escape hatch for tooling that
    really does want to name a state. Making it start work would give it a
    side effect its one caller does not expect."""
    client, worker = worker_client
    task = add(client, "https://www.instagram.com/p/ABC123/")["tasks"][0]

    client.post(f"/v1/queue/{task['id']}:transition", json={"to": "PROBING"})

    assert worker.submitted == []


def test_an_app_without_a_worker_still_serves_every_action(client) -> None:
    """The buttons still change state; nothing moves bytes. That is what
    `capabilities` reports, and it must not be a crash."""
    task = add(client, "https://www.instagram.com/p/ABC123/")["tasks"][0]
    assert client.post(f"/v1/queue/{task['id']}:start").status_code == 200
    assert client.post("/v1/queue:startAll").status_code == 200
    assert client.delete(f"/v1/queue/{task['id']}").status_code == 200


# --- O-6 / B-2: the sweep the setting was always supposed to drive ----------


def _completed(client, url: str, *, age_days: float = 0.0) -> str:
    """A COMPLETED row, optionally backdated. Driven through the real state
    machine rather than written into the queue, so INV-5's transitions stay
    the only way a row reaches COMPLETED here too."""
    task = add(client, url)["tasks"][0]
    for state in ("PROBING", "READY", "DOWNLOADING", "COMPLETED"):
        response = client.post(f"/v1/queue/{task['id']}:transition", json={"to": state})
        assert response.status_code == 200, response.text
    if age_days:
        row = client.app.state.queue.get(task["id"])
        # `completedAt` is an ISO string on the wire and in the record, so
        # backdating means moving the timestamp, not subtracting seconds.
        stamped = datetime.fromisoformat(row.completed_at) - timedelta(days=age_days)
        row.completed_at = stamped.isoformat()
    return task["id"]


class _Recorder:
    """Wraps the real broadcaster so a test can read what was published.

    Subclassed rather than stubbed: `sweep_completed` publishes through
    whatever is on `app.state`, and a stub with a different signature would
    let a wrong call site pass.
    """

    def __init__(self, inner) -> None:
        self._inner = inner
        self.events: list[tuple[str, object]] = []

    def publish(self, event, data, *, coalesce_key=None):
        self.events.append((event, data))
        return self._inner.publish(event, data, coalesce_key=coalesce_key)


def _swept(app, days) -> "_Recorder":
    """Run one sweep pass against a live app object."""
    recorder = _Recorder(app.state.broadcaster)
    app.state.broadcaster = recorder
    app.state.config = app.state.config.model_copy(update={"auto_clear_days": days})
    app_module.sweep_completed(app)
    return recorder


def test_the_sweep_drops_a_completed_record_past_its_age(client) -> None:
    """`queue.sweep` has existed since O-6 was ruled and nothing called it,
    so the setting was a switch wired to nothing."""
    task_id = _completed(client, IG, age_days=10)

    _swept(client.app, 3)

    # `get` RAISES for a missing id rather than returning None, so the
    # absence is asserted against the listing -- which is also what the GUI
    # reads.
    assert task_id not in {row.id for row in client.app.state.queue.list()}


def test_a_recent_record_survives_the_same_sweep(client) -> None:
    """The calibration. A sweep that removes everything would pass the test
    above while being catastrophic."""
    task_id = _completed(client, IG)

    _swept(client.app, 3)

    assert task_id in {row.id for row in client.app.state.queue.list()}


def test_zero_days_disables_it_entirely(client) -> None:
    """`0` is the documented off switch, and off has to mean off -- an
    unattended sweep is not something a user should have to watch."""
    task_id = _completed(client, IG, age_days=999)

    _swept(client.app, 0)

    assert task_id in {row.id for row in client.app.state.queue.list()}


def test_the_sweep_announces_itself_the_same_way_a_manual_clear_does(client) -> None:
    """From the user's side it is the same event. A sweep that happened in
    silence would read as rows going missing on their own."""
    task_id = _completed(client, IG, age_days=10)

    broadcaster = _swept(client.app, 3)
    notices = [p for name, p in broadcaster.events if name == "notice"]
    removed = [p for name, p in broadcaster.events if name == "removed"]

    assert removed and task_id in removed[-1]["ids"]
    assert notices and notices[-1]["code"] == "records_removed"
    assert notices[-1]["removed"] == 1


def test_a_sweep_that_finds_nothing_says_nothing(client) -> None:
    """Otherwise the user gets an hourly toast reporting zero removals."""
    assert _swept(client.app, 3).events == []
