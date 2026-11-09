"""One code for 「那個檔案不在」, on every route that reads a path.

UX walkthrough 2026-09-07, F1. Until then a mistyped path came back as
`usage_error`, whose presentation is 「請求格式錯誤：呼叫端送出了服務無法解讀
的參數」 -- a sentence that tells the user the PROGRAM sent a malformed
request. It is the shape D-155 named: an error message may not claim a cause
the program did not determine. The one error message the 逐字稿 workspace can
produce by hand was blaming itself for the most ordinary typo there is.

This file is the contract, not an example. Three things are asserted
together, because any one of them alone can pass for the wrong reason:

  * every route that takes a filesystem path answers `source_not_found`
    when the path is not there (the reading);
  * an EXISTING path never gets that code, on the same routes (the positive
    control -- a guard that refused everything would satisfy the first
    assertion completely);
  * a genuinely malformed request still gets `usage_error` (the negative
    control -- one code collapsing into the other is the failure this whole
    change exists to undo, and it would look like a pass from either side).

`transcript`/`correct`/`tidy`/`refine` left this list with the transcript
family (2026-09-16); `stack` is what remains to prove the split on.

The route list is written out rather than derived. It is a CLAIM about which
routes read a path, and a claim is what should be checked -- deriving it from
the router would make this test agree with the code by construction.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mfp.config import AppConfig
from mfp.queue import TaskQueue
from mfp.server import routes_stack
from mfp.server.app import create_app
from mfp.server.events import EventBroadcaster

BASE_URL = "http://127.0.0.1:47821"

SRT = """\
1
00:00:01,000 --> 00:00:03,000
第一句

2
00:00:03,000 --> 00:00:05,000
第二句
"""


#: `(route, the field that names a path, any other required fields)`.
PATH_ROUTES: list[tuple[str, str, dict]] = [
    ("/v1/stack:sources", "path", {}),
    ("/v1/stack:frame", "video", {"at": "0:01"}),
]

IDS = [route for route, _field, _rest in PATH_ROUTES]


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    # The two calls that would shell out to ffprobe/ffmpeg. Stubbed so the
    # EXISTING-path control below measures the route rather than whether the
    # machine running the suite has ffmpeg on it.
    monkeypatch.setattr(routes_stack, "probe_video", lambda _p: (640, 360, 10.0))
    monkeypatch.setattr(
        routes_stack,
        "grab_frame",
        lambda _video, _at, shot, **_kw: Path(shot).write_bytes(b"\xff\xd8\xff\xd9"),
    )
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=EventBroadcaster(),
    )
    with TestClient(app, base_url=BASE_URL) as client:
        yield client


@pytest.fixture
def srt(tmp_path) -> Path:
    path = tmp_path / "talk.zh.srt"
    path.write_text(SRT, encoding="utf-8")
    return path


@pytest.mark.parametrize("route, field, rest", PATH_ROUTES, ids=IDS)
def test_a_path_that_is_not_there_is_source_not_found(client, tmp_path, route, field, rest):
    absent = tmp_path / "gone" / "talk.zh.srt"
    response = client.post(route, json={field: str(absent), **rest})

    assert response.status_code == 400, response.text
    body = response.json()
    assert body["errorCode"] == "source_not_found", response.text
    # The path survives into the message. It is the one thing the reader
    # needs to see to know WHICH file the sentence is about -- and it is
    # what the GUI's own hint (「請確認路徑」) sends them to look at.
    assert "talk.zh.srt" in body["message"]


@pytest.mark.parametrize("route, field, rest", PATH_ROUTES, ids=IDS)
def test_a_path_that_is_there_gets_some_other_answer(client, srt, route, field, rest):
    """The positive control for the test above it.

    A guard that refused every request would pass the whole parametrization
    above and be completely broken. This asserts only what all nine routes
    can agree on -- that they got PAST the existence check -- because what
    they do next differs by route and belongs to their own test files.
    """
    target = str(srt.parent) if route == "/v1/stack:sources" else str(srt)
    response = client.post(route, json={field: target, **rest})

    assert response.status_code < 500, response.text
    if response.status_code != 200:
        assert response.json()["errorCode"] != "source_not_found", response.text


def test_a_request_that_really_is_malformed_is_still_usage_error(client, srt):
    """The negative control, and the point of splitting the code at all.

    `usage_error` keeps the requests its wording was written for. If this
    ever answers `source_not_found`, the two have collapsed back into one
    and the split bought nothing. `srt`'s PARENT stands in for an existing
    video here -- `probe_video` is stubbed by the `client` fixture, so the
    route never actually reads it -- and the malformed `at` is what earns
    `usage_error`, checked only once the existence guard has passed.
    """
    video = srt.parent / "clip.mp4"
    video.write_bytes(b"")
    response = client.post(
        "/v1/stack:frame", json={"video": str(video), "at": "not-a-timecode"}
    )

    assert response.status_code == 400
    assert response.json()["errorCode"] == "usage_error"


def test_the_gui_has_a_sentence_for_it_that_does_not_blame_the_caller():
    """The half of F1 that lives in the renderer, checked from here.

    `test_error_registry.py` already refuses a code with no GUI row. What it
    cannot see is that the row says something USEFUL: the defect was never a
    missing presentation, it was a present one that named 「呼叫端」.
    """
    gui = (
        Path(__file__).resolve().parents[2]
        / "gui" / "src" / "shared" / "lib" / "errors.ts"
    )
    text = gui.read_text(encoding="utf-8")
    row = text.split("source_not_found: {")[1].split("},")[0]
    assert "找不到這個檔案" in row
    assert "呼叫端" not in row
