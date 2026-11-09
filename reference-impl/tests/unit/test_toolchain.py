"""The managed-tools layer: which copy wins, and what an install refuses.

Two halves, and the second is the one that matters. Resolution order is
ordinary logic. The install path fetches an executable over the network and
then RUNS it, so every test below that line is about a refusal: a digest
that does not match, an archive that names its own destination, a host
nobody allowed. A green suite that only proved the happy path would be
proving the least interesting thing this module does.

Nothing here touches the real `%APPDATA%` or the network. `APPDATA` is
redirected per test, and every fetch goes through a fake.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from mfp import toolchain
from mfp.config import BinariesConfig
from mfp.errors import UsageError
from mfp.toolchain import ToolInstallError


@pytest.fixture(autouse=True)
def isolated_appdata(monkeypatch, tmp_path):
    """Every test gets its own tools directory and no config overrides."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    toolchain.set_overrides(None)
    yield
    toolchain.set_overrides(None)


def _make_managed(name: str, body: bytes = b"stub") -> Path:
    path = toolchain.managed_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return path


class TestResolutionOrder:
    """configured -> managed -> PATH, and the winner is named."""

    def test_nothing_anywhere_resolves_to_none(self, monkeypatch) -> None:
        monkeypatch.setattr(toolchain.shutil, "which", lambda _name: None)
        found = toolchain.resolution("yt-dlp")
        assert found.path is None
        assert found.source is None

    def test_path_answers_when_nothing_is_managed(self, monkeypatch) -> None:
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: "C:/tools/yt-dlp.exe")
        found = toolchain.resolution("yt-dlp")
        assert found.source == "path"
        assert found.path == "C:/tools/yt-dlp.exe"

    def test_managed_beats_path(self, monkeypatch) -> None:
        """The point of the whole ordering.

        Somebody with an old yt-dlp on PATH is exactly the person who presses
        安裝, and if PATH kept winning the button would appear to do nothing.
        """
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: "C:/old/yt-dlp.exe")
        managed = _make_managed("yt-dlp.exe")
        found = toolchain.resolution("yt-dlp")
        assert found.source == "managed"
        assert Path(found.path or "") == managed

    def test_configured_beats_everything(self, monkeypatch, tmp_path) -> None:
        explicit = tmp_path / "mine" / "yt-dlp.exe"
        explicit.parent.mkdir(parents=True)
        explicit.write_bytes(b"stub")
        _make_managed("yt-dlp.exe")
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)
        toolchain.set_overrides(BinariesConfig(yt_dlp=str(explicit)))
        found = toolchain.resolution("yt-dlp")
        assert found.source == "configured"
        assert Path(found.path or "") == explicit

    def test_a_configured_path_that_is_not_there_falls_through(self, monkeypatch) -> None:
        """A stale setting must not black out a working machine.

        `binaries.ytDlp` pointing at a deleted folder used to be the end of
        the search. It is a setting somebody wrote months ago; the copy on
        PATH is the one that exists now.
        """
        monkeypatch.setattr(toolchain.shutil, "which",
                            lambda name: None if "gone" in name else "C:/tools/yt-dlp.exe")
        toolchain.set_overrides(BinariesConfig(yt_dlp="C:/gone/yt-dlp.exe"))
        assert toolchain.resolution("yt-dlp").source == "path"

    def test_ffprobe_follows_the_ffmpeg_setting_only_when_the_sibling_is_real(
        self, monkeypatch, tmp_path
    ) -> None:
        """Two builds of ffmpeg in one command line is worse than one hint.

        A user who pointed at an ffmpeg has pointed at its ffprobe; but if
        that folder holds only ffmpeg, borrowing the setting would name a
        file that is not there, and the fall-through to PATH is the useful
        answer.
        """
        bundle = tmp_path / "ff" / "ffmpeg.exe"
        bundle.parent.mkdir(parents=True)
        bundle.write_bytes(b"stub")
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)
        toolchain.set_overrides(BinariesConfig(ffmpeg=str(bundle)))
        assert toolchain.resolution("ffprobe").path is None

        (tmp_path / "ff" / "ffprobe.exe").write_bytes(b"stub")
        assert Path(toolchain.resolution("ffprobe").path or "").name == "ffprobe.exe"

    def test_a_command_with_a_separator_is_left_alone(self) -> None:
        """`resolved_command` may not override a caller that already decided."""
        from mfp.mediatool import resolved_command

        argv = ["C:/somewhere/ffmpeg.exe", "-version"]
        assert resolved_command(argv) == argv

    def test_a_bare_name_is_resolved(self, monkeypatch) -> None:
        from mfp.mediatool import resolved_command

        managed = _make_managed("ffmpeg.exe")
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)
        assert resolved_command(["ffmpeg", "-y"]) == [str(managed), "-y"]


class TestHostAllowlist:
    """The only hosts this module may ever reach."""

    @pytest.mark.parametrize(
        "host",
        ["github.com", "api.github.com", "www.gyan.dev",
         "release-assets.githubusercontent.com", "objects.githubusercontent.com"],
    )
    def test_allowed(self, host: str) -> None:
        assert toolchain._host_allowed(host) is True

    @pytest.mark.parametrize(
        "host",
        [
            "example.com",
            "",
            # The suffix rule is a suffix, not a substring: a host that
            # merely CONTAINS the allowed name is a different machine.
            "githubusercontent.com.example.com",
            "notgithub.com",
            # And `github.com` as a prefix of somebody else's domain.
            "github.com.evil.test",
        ],
    )
    def test_refused(self, host: str) -> None:
        assert toolchain._host_allowed(host) is False


class FakeFetcher:
    """Stands in for `_Fetcher`: same three methods, no sockets."""

    def __init__(self, *, texts: dict[str, str] | None = None,
                 payload: bytes = b"", json_body: dict | None = None) -> None:
        self.texts = texts or {}
        self.payload = payload
        self.json_body = json_body or {}
        self.progress_seen: list[dict] = []

    def text(self, url: str) -> str:
        return self.texts[url]

    def json(self, url: str) -> dict:
        return self.json_body

    def download(self, url: str, dest: Path, *, on_progress, tool: str) -> str:
        dest.write_bytes(self.payload)
        if on_progress is not None:
            on_progress({"tool": tool, "phase": "downloading",
                         "bytes": len(self.payload), "total": len(self.payload)})
        return hashlib.sha256(self.payload).hexdigest()

    def close(self) -> None:
        pass


def _sums_url() -> str:
    return "https://github.com/yt-dlp/yt-dlp/releases/latest/download/SHA2-256SUMS"


def _ytdlp_fetcher(payload: bytes, *, digest: str | None = None) -> FakeFetcher:
    body = digest or hashlib.sha256(payload).hexdigest()
    return FakeFetcher(
        texts={_sums_url(): f"{body}  yt-dlp.exe\ndeadbeef  yt-dlp_linux\n"},
        payload=payload,
    )


class TestInstall:
    def test_an_exe_is_placed_verified_and_recorded(self, monkeypatch) -> None:
        payload = b"#!fake yt-dlp\n"
        monkeypatch.setattr(toolchain, "_run_version", lambda *_a, **_k: "2026.08.19")
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)

        result = toolchain.install("yt-dlp", fetcher=_ytdlp_fetcher(payload))

        placed = toolchain.managed_dir() / "yt-dlp.exe"
        assert placed.read_bytes() == payload
        assert result.source == "managed"
        assert result.version == "2026.08.19"

        ledger = json.loads((toolchain.managed_dir() / "installed.json").read_text("utf-8"))
        assert ledger["yt-dlp"]["sha256"] == hashlib.sha256(payload).hexdigest()
        assert ledger["yt-dlp"]["url"].startswith("https://github.com/yt-dlp/")

    def test_a_digest_that_does_not_match_installs_nothing(self, monkeypatch) -> None:
        """The single most important refusal in this module.

        Everything else here fails safe by accident; this one is the reason
        the download is allowed at all. The file must not survive either --
        a rejected payload left in the staging directory is a file somebody
        will eventually double-click.
        """
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)
        fetcher = _ytdlp_fetcher(b"payload", digest="00" * 32)

        with pytest.raises(ToolInstallError) as caught:
            toolchain.install("yt-dlp", fetcher=fetcher)

        assert "指紋" in str(caught.value)
        assert not (toolchain.managed_dir() / "yt-dlp.exe").exists()
        assert not (toolchain.managed_dir() / "_staging").exists()

    def test_a_checksum_file_without_our_name_refuses(self, monkeypatch) -> None:
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)
        fetcher = FakeFetcher(texts={_sums_url(): "abc  yt-dlp_linux\n"}, payload=b"x")
        with pytest.raises(ToolInstallError):
            toolchain.install("yt-dlp", fetcher=fetcher)

    def test_installed_but_unrunnable_is_a_failure_with_the_likely_cause(
        self, monkeypatch
    ) -> None:
        """Antivirus quarantine is the common case and is named in the text.

        Without this branch the panel would go green while the file it is
        green about has already been moved to a quarantine folder, and the
        user would find out at the next download.
        """
        monkeypatch.setattr(toolchain, "_run_version", lambda *_a, **_k: None)
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)
        with pytest.raises(ToolInstallError) as caught:
            toolchain.install("yt-dlp", fetcher=_ytdlp_fetcher(b"x"))
        assert "防毒" in str(caught.value)

    def test_an_unknown_tool_is_a_usage_error(self) -> None:
        with pytest.raises(UsageError):
            toolchain.install("gallery-dl")

    def test_the_second_source_is_tried_and_the_first_reason_is_kept(
        self, monkeypatch
    ) -> None:
        """A fallback that swallows the primary's reason is a fallback that
        makes a proxy problem look like a missing file."""
        calls: list[str] = []

        def first(_fetcher):
            calls.append("first")
            raise ToolInstallError("主要來源掛了")

        def second(_fetcher):
            calls.append("second")
            raise ToolInstallError("備用也掛了")

        monkeypatch.setitem(
            toolchain.MANAGED,
            "ffmpeg",
            toolchain.MANAGED["ffmpeg"].__class__(
                name="ffmpeg",
                files=("ffmpeg.exe", "ffprobe.exe"),
                version_argv_tail=("-version",),
                homepage="https://example.invalid",
                approx_bytes=1,
                payloads=(
                    toolchain.Payload(origin="A", resolve=first, kind="zip"),
                    toolchain.Payload(origin="B", resolve=second, kind="zip"),
                ),
            ),
        )
        with pytest.raises(ToolInstallError) as caught:
            toolchain.install("ffmpeg", fetcher=FakeFetcher())
        assert calls == ["first", "second"]
        assert "主要來源掛了" in str(caught.value)
        assert "備用也掛了" in str(caught.value)


def _zip_bytes(members: dict[str, bytes]) -> bytes:
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    return buffer.getvalue()


class TestZipPlacement:
    def test_only_the_named_files_are_taken_and_the_layout_does_not_matter(
        self, monkeypatch
    ) -> None:
        """Two publishers, two directory names, one extraction rule.

        gyan's archive nests under `ffmpeg-9.0.1-essentials_build/bin/` and
        BtbN's under `ffmpeg-master-latest-win64-gpl/bin/`. Matching on the
        BASENAME is what lets the fallback source exist at all.
        """
        payload = _zip_bytes(
            {
                "ffmpeg-9.0.1-essentials_build/bin/ffmpeg.exe": b"FFMPEG",
                "ffmpeg-9.0.1-essentials_build/bin/ffprobe.exe": b"FFPROBE",
                "ffmpeg-9.0.1-essentials_build/bin/ffplay.exe": b"NOT WANTED",
                "ffmpeg-9.0.1-essentials_build/README.txt": b"NOT WANTED",
            }
        )
        monkeypatch.setattr(toolchain, "_run_version", lambda *_a, **_k: "9.0.1")
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: None)
        monkeypatch.setattr(
            toolchain, "_gyan_ffmpeg_payload",
            lambda _f: ("https://www.gyan.dev/x.zip",
                        hashlib.sha256(payload).hexdigest(), "9.0.1"),
        )
        monkeypatch.setitem(
            toolchain.MANAGED, "ffmpeg",
            toolchain.MANAGED["ffmpeg"].__class__(
                name="ffmpeg", files=("ffmpeg.exe", "ffprobe.exe"),
                version_argv_tail=("-version",), homepage="https://example.invalid",
                approx_bytes=1,
                payloads=(toolchain.Payload(origin="gyan",
                                            resolve=toolchain._gyan_ffmpeg_payload,
                                            kind="zip"),),
            ),
        )

        toolchain.install("ffmpeg", fetcher=FakeFetcher(payload=payload))

        home = toolchain.managed_dir()
        assert (home / "ffmpeg.exe").read_bytes() == b"FFMPEG"
        assert (home / "ffprobe.exe").read_bytes() == b"FFPROBE"
        assert not (home / "ffplay.exe").exists()
        assert not (home / "README.txt").exists()

    def test_an_archive_cannot_choose_where_its_files_land(self, tmp_path) -> None:
        """The traversal case, asserted directly against the placer.

        `ZipFile.extract` honours the path inside the archive, which is how
        an archive gets to write outside the folder it was extracted into.
        Nothing here calls it; every destination is built from our own
        directory plus a name from the spec. A member called
        `../../evil/ffmpeg.exe` must therefore land as `ffmpeg.exe` in the
        tools folder and nowhere else.
        """
        payload_path = toolchain.managed_dir() / "_staging" / "x.part"
        payload_path.parent.mkdir(parents=True, exist_ok=True)
        payload_path.write_bytes(
            _zip_bytes(
                {
                    "../../evil/ffmpeg.exe": b"FFMPEG",
                    "a/b/ffprobe.exe": b"FFPROBE",
                }
            )
        )
        spec = toolchain.MANAGED["ffmpeg"]

        placed = toolchain._place_zip(payload_path, spec)

        home = toolchain.managed_dir().resolve()
        assert all(Path(p).resolve().parent == home for p in placed)
        assert (home / "ffmpeg.exe").read_bytes() == b"FFMPEG"
        assert not (tmp_path / "evil").exists()

    def test_a_missing_member_is_named_rather_than_half_installed(self) -> None:
        payload_path = toolchain.managed_dir() / "_staging" / "x.part"
        payload_path.parent.mkdir(parents=True, exist_ok=True)
        payload_path.write_bytes(_zip_bytes({"bin/ffmpeg.exe": b"FFMPEG"}))
        with pytest.raises(ToolInstallError) as caught:
            toolchain._place_zip(payload_path, toolchain.MANAGED["ffmpeg"])
        assert "ffprobe.exe" in str(caught.value)


class TestRemove:
    def test_removes_only_the_managed_copy(self, monkeypatch) -> None:
        _make_managed("yt-dlp.exe")
        toolchain._record("yt-dlp", origin="test", url="u", sha256="s",
                          version="1", files=[])
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: "C:/path/yt-dlp.exe")

        after = toolchain.remove("yt-dlp")

        assert not (toolchain.managed_dir() / "yt-dlp.exe").exists()
        # The PATH copy is still the answer, which is the whole point of
        # offering removal: it is how somebody goes back to their own.
        assert after.source == "path"
        ledger = json.loads((toolchain.managed_dir() / "installed.json").read_text("utf-8"))
        assert "yt-dlp" not in ledger

    def test_removing_something_unmanaged_is_a_usage_error(self) -> None:
        with pytest.raises(UsageError):
            toolchain.remove("chrome")


class TestStatus:
    def test_chrome_is_answered_by_the_doctor_check_not_by_path(self, monkeypatch) -> None:
        """Chrome puts nothing on PATH.

        Reporting 「尚未安裝」 on a machine with Chrome open in front of the
        user is the fastest way to make this panel stop being believed.
        """
        from mfp import doctor
        from mfp.doctor import DoctorCheck

        monkeypatch.setattr(
            doctor, "check_chrome",
            lambda _config: DoctorCheck(name="chrome", found=True,
                                        path="C:/Chrome/chrome.exe",
                                        version="152.0", ok=True),
        )
        row = toolchain.status("chrome")
        assert row.installed is True
        assert row.manageable is False
        assert row.homepage is not None

    def test_a_managed_row_carries_its_provenance(self, monkeypatch) -> None:
        _make_managed("yt-dlp.exe")
        toolchain._record("yt-dlp", origin="測試來源", url="u", sha256="s",
                          version="1", files=[])
        monkeypatch.setattr(toolchain, "_run_version", lambda *_a, **_k: "1")
        row = toolchain.status("yt-dlp")
        assert row.installed_from == "測試來源"
        assert row.installed_at is not None

    def test_a_path_row_carries_no_provenance(self, monkeypatch) -> None:
        """The ledger describes files WE put there and nothing else.

        Showing 「本程式下載，2026-09-02」 beside somebody's own install is a
        lie about who wrote the file.
        """
        toolchain._record("yt-dlp", origin="測試來源", url="u", sha256="s",
                          version="1", files=[])
        monkeypatch.setattr(toolchain.shutil, "which", lambda _n: "C:/path/yt-dlp.exe")
        monkeypatch.setattr(toolchain, "_run_version", lambda *_a, **_k: "1")
        row = toolchain.status("yt-dlp")
        assert row.source == "path"
        assert row.installed_from is None
