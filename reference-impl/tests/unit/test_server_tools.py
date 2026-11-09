"""`/v1/tools` and `/v1/guides`: the two surfaces first-run setup rides on.

The interesting cases are not the happy ones. `GET /v1/tools` must re-read
the config's binary overrides on every call, because `PUT /v1/config` can
change them while the panel is open; and `POST /v1/guides:seen` must APPEND
server-side, because the first launch is precisely when two of them are
dismissed within a second of each other.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from mfp import toolchain
from mfp.config import AppConfig
from mfp.queue import TaskQueue
from mfp.server.app import create_app
from mfp.server.events import EventBroadcaster
from mfp.toolchain import ToolInstallError

BASE_URL = "http://127.0.0.1:47821"


@pytest.fixture(autouse=True)
def isolated_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    toolchain.set_overrides(None)
    yield
    toolchain.set_overrides(None)


@pytest.fixture
def client(tmp_path) -> TestClient:
    saved: list[AppConfig] = []
    app = create_app(
        queue=TaskQueue(tmp_path / "queue.json"),
        config=AppConfig(output_root=str(tmp_path / "out")),
        broadcaster=EventBroadcaster(),
        save_config=saved.append,
    )
    app.state.saved_configs = saved
    return TestClient(app, base_url=BASE_URL)


class TestToolsListing:
    def test_lists_every_program_the_setup_panel_shows(self, client) -> None:
        names = [row["name"] for row in client.get("/v1/tools").json()["tools"]]
        assert names == ["yt-dlp", "ffmpeg", "chrome"]

    def test_a_row_says_which_copy_is_in_use(self, client, monkeypatch) -> None:
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: "C:/tools/yt-dlp.exe")
        monkeypatch.setattr(toolchain, "_run_version", lambda *_a, **_k: "2026.08.19")
        row = next(r for r in client.get("/v1/tools").json()["tools"] if r["name"] == "yt-dlp")
        assert row["installed"] is True
        assert row["source"] == "path"
        assert row["version"] == "2026.08.19"

    def test_chrome_is_never_offered_as_installable(self, client) -> None:
        """We can link to a browser. We may not install one."""
        row = next(r for r in client.get("/v1/tools").json()["tools"] if r["name"] == "chrome")
        assert row["manageable"] is False
        assert row["homepage"]

    def test_a_config_change_is_seen_without_a_restart(self, client, tmp_path) -> None:
        """The reason the route re-announces the overrides on every read.

        Setting a path in 設定 and then opening 診斷 must not report the
        state from before the change -- that would make this panel the one
        place still showing a setting the user had already replaced.
        """
        explicit = tmp_path / "mine" / "yt-dlp.exe"
        explicit.parent.mkdir(parents=True)
        explicit.write_bytes(b"stub")

        config = client.get("/v1/config").json()
        config["binaries"] = {"ytDlp": str(explicit), "galleryDl": None, "ffmpeg": None}
        assert client.put("/v1/config", json=config).status_code == 200

        row = next(r for r in client.get("/v1/tools").json()["tools"] if r["name"] == "yt-dlp")
        assert row["source"] == "configured"


class TestInstallEndpoint:
    def test_a_failed_install_is_a_502_with_its_code(self, client, monkeypatch) -> None:
        """Not 503. `dependency_missing` means the tool is not here;
        `tool_install_failed` means fetching it did not work, and the panel
        offers different things for each."""

        def boom(_name, **_kwargs):
            raise ToolInstallError("來源掛了")

        monkeypatch.setattr(toolchain, "install", boom)
        response = client.post("/v1/tools:install", json={"name": "yt-dlp"})
        assert response.status_code == 502
        assert response.json()["errorCode"] == "tool_install_failed"

    def test_an_unknown_name_is_a_400(self, client) -> None:
        response = client.post("/v1/tools:install", json={"name": "gallery-dl"})
        assert response.status_code == 400
        assert response.json()["errorCode"] == "usage_error"

    def test_progress_reaches_the_event_stream(self, client, monkeypatch) -> None:
        """The reason the button is not a frozen dialog for two minutes."""
        seen: list[dict] = []

        def fake_install(name, *, on_progress=None):
            if on_progress is not None:
                on_progress({"tool": name, "phase": "downloading", "bytes": 1, "total": 2})
            return toolchain.ToolStatus(name=name, installed=True, source="managed",
                                        path="C:/x", version="1", manageable=True)

        monkeypatch.setattr(toolchain, "install", fake_install)
        broadcaster = client.app.state.broadcaster
        monkeypatch.setattr(
            broadcaster, "publish",
            lambda name, record, **_kw: seen.append({"event": name, **record}),
        )
        assert client.post("/v1/tools:install", json={"name": "yt-dlp"}).status_code == 200
        assert seen and seen[0]["event"] == "toolInstall"
        assert seen[0]["bytes"] == 1


class TestGuides:
    def test_a_fresh_config_has_seen_nothing(self, client) -> None:
        assert client.get("/v1/guides").json() == {"seen": []}

    def test_marking_one_seen_appends_and_persists(self, client) -> None:
        assert client.post("/v1/guides:seen", json={"id": "first-run"}).json() == {
            "seen": ["first-run"]
        }
        assert client.get("/v1/guides").json() == {"seen": ["first-run"]}
        assert client.app.state.saved_configs[-1].guides.seen == ["first-run"]

    def test_two_marks_in_a_row_do_not_lose_the_first(self, client) -> None:
        """The defect a client-side `PUT /config` would have.

        Two guides dismissed in the same second each send the config they
        read before the other's write, and the second silently drops the
        first. Appending on this side is what makes that impossible.
        """
        client.post("/v1/guides:seen", json={"id": "first-run"})
        client.post("/v1/guides:seen", json={"id": "transcript"})
        assert client.get("/v1/guides").json() == {"seen": ["first-run", "transcript"]}

    def test_marking_the_same_one_twice_does_not_duplicate_it(self, client) -> None:
        client.post("/v1/guides:seen", json={"id": "transcript"})
        assert client.post("/v1/guides:seen", json={"id": "transcript"}).json() == {
            "seen": ["transcript"]
        }

    def test_reset_brings_them_all_back(self, client) -> None:
        client.post("/v1/guides:seen", json={"id": "transcript"})
        assert client.post("/v1/guides:reset").json() == {"seen": []}
        assert client.app.state.saved_configs[-1].guides.seen == []

    def test_marking_a_guide_leaves_every_other_setting_alone(self, client) -> None:
        """It writes the whole config file, so it has to.

        A `guides:seen` that reset `outputRoot` would move where every later
        download lands -- and the trigger would be closing a help box.
        """
        before = client.get("/v1/config").json()
        client.post("/v1/guides:seen", json={"id": "first-run"})
        after = client.get("/v1/config").json()
        assert after["outputRoot"] == before["outputRoot"]
        assert after["policy"] == before["policy"]
