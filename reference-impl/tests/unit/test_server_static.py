"""The SPA static mount (G6 §7.4).

Lives in its own file rather than in `test_server_api.py` so that the G6 and
M8 branches touch disjoint files and merge without a conflict.

The test that earns its place here is `test_v1_health_still_answers_json`.
Starlette matches mounts in registration order, and a `Mount("/")` matches
*everything*. If someone later moves the mount up the factory -- to group it
with the other `app.mount` calls, say, or because an import got reordered --
the SPA silently swallows the entire API and every request returns
`index.html` with a 200. Nothing else in the suite would notice: the GUI
would just look like it lost its server.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mfp.config import AppConfig
from mfp.queue import TaskQueue
from mfp.server.app import create_app

INDEX_HTML = '<!doctype html><html><body><div id="root"></div></body></html>'

#: The guard (O-3) rejects TestClient's default "testserver" host, so every
#: client here has to look like the loopback caller it is standing in for.
BASE_URL = "http://127.0.0.1:47821"


@pytest.fixture
def gui_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (dist / "assets" / "app.js").write_text("export const x = 1;\n", encoding="utf-8")
    return dist


@pytest.fixture
def client(tmp_path: Path, gui_dist: Path) -> TestClient:
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(),
        gui_dist=gui_dist,
    )
    return TestClient(app, base_url=BASE_URL)


class TestStaticMount:
    def test_root_serves_the_spa(self, client: TestClient) -> None:
        response = client.get("/")
        assert response.status_code == 200
        assert '<div id="root">' in response.text

    def test_assets_are_served_from_the_dist_tree(self, client: TestClient) -> None:
        assert client.get("/assets/app.js").status_code == 200

    def test_v1_health_still_answers_json(self, client: TestClient) -> None:
        """The ordering assertion. A `Mount("/")` registered before the
        routers would answer this with index.html and a 200, so checking the
        status code alone would pass while the API was entirely gone."""
        response = client.get("/v1/health")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")
        assert response.json()["ok"] is True

    def test_v1_routes_are_not_shadowed_by_a_file_of_the_same_name(
        self, gui_dist: Path, tmp_path: Path
    ) -> None:
        """The concrete version of the same risk: a real file at the same
        path as an API route."""
        (gui_dist / "v1").mkdir()
        (gui_dist / "v1" / "health").write_text("I am a file", encoding="utf-8")

        app = create_app(
            queue=TaskQueue(tmp_path / "queue.json"), config=AppConfig(), gui_dist=gui_dist
        )
        response = TestClient(app, base_url=BASE_URL).get("/v1/health")
        assert response.json()["ok"] is True

    def test_an_unknown_path_is_a_404_rather_than_a_silent_index_html(
        self, client: TestClient
    ) -> None:
        """`StaticFiles(html=True)` serves `index.html` for a *directory*,
        not as a catch-all history fallback -- and that is the behaviour we
        want. The GUI has no client-side router (one page, tabs in local
        state), so a history fallback would buy nothing while turning every
        mistyped asset path into a 200 that renders an empty app.
        """
        assert client.get("/some/client/route").status_code == 404

    def test_the_loopback_guard_still_wraps_the_static_mount(
        self, client: TestClient
    ) -> None:
        """O-3 is installed as middleware, so it must cover the SPA too --
        otherwise the one route a hostile page can reach is the one that
        hands it the app."""
        response = client.get("/", headers={"Host": "attacker.example"})
        assert response.status_code == 403
        assert response.json()["errorCode"] == "forbidden_host"


class TestNoGuiDist:
    def test_omitting_gui_dist_leaves_the_api_exactly_as_it_was(
        self, tmp_path: Path
    ) -> None:
        app = create_app(queue=TaskQueue(tmp_path / "queue.json"), config=AppConfig())
        client = TestClient(app, base_url=BASE_URL)
        assert client.get("/v1/health").json()["ok"] is True
        assert client.get("/").status_code == 404

    def test_a_nonexistent_directory_is_refused_at_construction(
        self, tmp_path: Path
    ) -> None:
        with pytest.raises(ValueError, match="index.html"):
            create_app(
                queue=TaskQueue(tmp_path / "queue.json"),
                config=AppConfig(),
                gui_dist=tmp_path / "never-built",
            )

    def test_a_directory_without_an_index_is_refused_too(self, tmp_path: Path) -> None:
        """`--gui-dist` pointed at the wrong folder is the realistic mistake,
        and it must not degrade into a blank window (batch 1 §14.1)."""
        empty = tmp_path / "empty"
        empty.mkdir()
        with pytest.raises(ValueError, match="index.html"):
            create_app(
                queue=TaskQueue(tmp_path / "queue.json"), config=AppConfig(), gui_dist=empty
            )
