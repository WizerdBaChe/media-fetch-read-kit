"""Tests for the media transfer engine (PSM §12 M4).

What is pinned here is that the engine is *honest about incompleteness*.
Every interesting case in this file is one where a half-finished transfer
could have been renamed into the user's folder wearing a normal filename:
a truncated stream, a `.part` left by a different asset, a server that
ignored our Range and re-sent the prefix, a muxed rendition whose audio
never arrived. None of those raise anything by themselves -- they all
produce plausible bytes -- so each one gets a test rather than a comment.

No test in this file touches the network: the CDN is an `httpx.MockTransport`
that speaks ranged GETs, and ffmpeg is a callable.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from mfp import download
from mfp.download import (
    ProgressEvent,
    TransferCancelled,
    TransferPlan,
    asset_key,
    check_not_expired,
    download_item,
    download_manifest,
    measured_size,
    mux_streams,
    probe_total_bytes,
    resume_offset,
    selected_indices,
    transfer_stream,
)
from mfp.errors import (
    DependencyMissingError,
    LinkExpired,
    MediaTransferFailedError,
    MfpError,
    PlatformTransferBlocked,
    RateLimitedError,
    TransferInterrupted,
)
from mfp.models import (
    FetchResultBudget,
    Manifest,
    ManifestSource,
    MediaItem,
    SidecarAsset,
    Variant,
)

NOW = datetime(2026, 8, 17, 12, 0, tzinfo=timezone.utc)
CDN = "https://scontent-lax3-1.cdninstagram.com"
SIG = "_nc_cat=110&oh=00_AYA&oe=6A7D6456"
VIDEO_BYTES = b"V" * 5000
AUDIO_BYTES = b"A" * 700


def budget_block() -> FetchResultBudget:
    return FetchResultBudget(platform="instagram", requests_used=1, requests_remaining=119)


class FakeCdn:
    """A CDN that honours `Range` the way fbcdn was measured to (spike-02 §3)."""

    def __init__(self, assets: dict[str, bytes] | None = None) -> None:
        self.assets = assets or {}
        self.requests: list[tuple[str, str | None]] = []
        self.honour_range = True
        self.status_for: dict[str, int] = {}
        #: Raise a transport error on the first N requests for a path.
        self.flaky: dict[str, int] = {}
        #: Claim a bigger total than the body delivers.
        self.overstate: set[str] = set()

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        range_header = request.headers.get("range")
        self.requests.append((path, range_header))

        remaining = self.flaky.get(path, 0)
        if remaining:
            self.flaky[path] = remaining - 1
            raise httpx.ConnectError("connection reset", request=request)

        status = self.status_for.get(path)
        if status:
            return httpx.Response(status, text="denied")

        body = self.assets.get(path)
        if body is None:
            return httpx.Response(404, text="no such asset")

        total = len(body)
        if path in self.overstate:
            # Content-Range promises more than the body carries.
            return httpx.Response(
                206,
                content=body,
                headers={"content-range": f"bytes 0-{total * 2 - 1}/{total * 2}"},
            )
        if range_header and self.honour_range:
            start = int(range_header.removeprefix("bytes=").split("-")[0])
            chunk = body[start:]
            return httpx.Response(
                206,
                content=chunk,
                headers={"content-range": f"bytes {start}-{total - 1}/{total}"},
            )
        return httpx.Response(200, content=body)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))


@pytest.fixture
def cdn() -> FakeCdn:
    return FakeCdn({"/v.mp4": VIDEO_BYTES, "/a.m4a": AUDIO_BYTES})


def part_of(destination: Path) -> Path:
    return destination.with_name(destination.name + ".part")


# --- atomicity ---------------------------------------------------------------


class TestAtomicWrite:
    def test_the_final_name_appears_only_when_the_file_is_whole(self, cdn, tmp_path) -> None:
        destination = tmp_path / "out.mp4"
        seen_midway: list[bool] = []

        def watch(event: ProgressEvent) -> None:
            seen_midway.append(destination.exists())

        with cdn.client() as client:
            transfer_stream(
                f"{CDN}/v.mp4?{SIG}",
                destination,
                client=client,
                pump=_pump(watch),
                chunk_size=512,
            )

        assert destination.read_bytes() == VIDEO_BYTES
        # The destination name must never have existed while bytes were
        # still arriving -- that is the whole point of the `.part`.
        assert seen_midway and not any(seen_midway[:-1])
        assert not part_of(destination).exists()
        assert not part_of(destination).with_name(part_of(destination).name + ".meta").exists()

    def test_a_stream_that_ends_early_is_refused_not_renamed(self, cdn, tmp_path) -> None:
        """The silent-lie case: a truncated file with a perfectly normal name."""
        cdn.overstate.add("/v.mp4")
        destination = tmp_path / "out.mp4"

        with cdn.client() as client:
            with pytest.raises(MediaTransferFailedError, match="ended early"):
                transfer_stream(f"{CDN}/v.mp4?{SIG}", destination, client=client)

        assert not destination.exists()
        assert not part_of(destination).exists()


# --- resume ------------------------------------------------------------------


class TestResume:
    def test_a_matching_part_is_continued_not_refetched(self, cdn, tmp_path) -> None:
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        part.write_bytes(VIDEO_BYTES[:2000])
        part.with_name(part.name + ".meta").write_text(
            json.dumps({"schemaVersion": 1, "assetKey": "/v.mp4", "expectedTotal": 5000})
        )

        with cdn.client() as client:
            size = transfer_stream(f"{CDN}/v.mp4?{SIG}", destination, client=client)

        assert size == 5000
        assert destination.read_bytes() == VIDEO_BYTES
        # The range is bounded (one HTTP chunk per request, so googlevideo
        # serves at line speed rather than pacing us); what this test is
        # about is where it STARTS.
        assert len(cdn.requests) == 1
        assert cdn.requests[0][0] == "/v.mp4"
        assert cdn.requests[0][1].startswith("bytes=2000-")

    def test_a_signature_refresh_does_not_invalidate_the_partial_file(
        self, cdn, tmp_path
    ) -> None:
        """Resume keys on the asset path: `oh=`/`oe=` rotate on every probe,
        and keying on the full URL would discard good bytes every time."""
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        part.write_bytes(VIDEO_BYTES[:1000])
        part.with_name(part.name + ".meta").write_text(
            json.dumps({"schemaVersion": 1, "assetKey": "/v.mp4", "expectedTotal": 5000})
        )

        with cdn.client() as client:
            transfer_stream(
                f"https://scontent-fra5-2.cdninstagram.com/v.mp4?oh=DIFFERENT&oe=6B000000",
                destination,
                client=client,
            )

        assert destination.read_bytes() == VIDEO_BYTES
        assert cdn.requests[0][1].startswith("bytes=1000-")

    @pytest.mark.parametrize(
        "sidecar,label",
        [
            (None, "no sidecar at all"),
            ("not json", "unparseable sidecar"),
            (json.dumps({"assetKey": "/somebody-elses.mp4", "expectedTotal": 5000}), "wrong asset"),
            (json.dumps({"assetKey": "/v.mp4", "expectedTotal": 999}), "wrong size"),
        ],
    )
    def test_an_unvouched_part_is_discarded_rather_than_appended_to(
        self, cdn, tmp_path, sidecar, label
    ) -> None:
        """Appending to the wrong partial file produces a corrupt output that
        looks fine until playback -- strictly worse than re-fetching."""
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        part.write_bytes(b"Z" * 2000)
        if sidecar is not None:
            part.with_name(part.name + ".meta").write_text(sidecar)

        with cdn.client() as client:
            transfer_stream(f"{CDN}/v.mp4?{SIG}", destination, client=client)

        assert destination.read_bytes() == VIDEO_BYTES, label
        # Every request carries a bounded Range now, so "sent no Range" is no
        # longer the signal that we started over -- where it starts is. An
        # append to the unvouched 2000 bytes would ask for `bytes=2000-`.
        assert cdn.requests[0][1].startswith(
            "bytes=0-"
        ), f"{label}: must have restarted from the first byte"

    def test_a_server_that_ignores_the_range_restarts_instead_of_appending(
        self, cdn, tmp_path
    ) -> None:
        cdn.honour_range = False
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        part.write_bytes(VIDEO_BYTES[:2000])
        part.with_name(part.name + ".meta").write_text(
            json.dumps({"schemaVersion": 1, "assetKey": "/v.mp4", "expectedTotal": 5000})
        )

        with cdn.client() as client:
            transfer_stream(f"{CDN}/v.mp4?{SIG}", destination, client=client)

        # 5000, not 7000: the prefix was not duplicated.
        assert destination.read_bytes() == VIDEO_BYTES

    def test_a_part_already_at_full_size_is_refetched_rather_than_trusted(
        self, cdn, tmp_path
    ) -> None:
        """The window between the last write and `os.replace` is microseconds,
        and nothing in a size check proves the bytes are the right ones."""
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        part.write_bytes(b"Z" * 5000)
        part.with_name(part.name + ".meta").write_text(
            json.dumps({"schemaVersion": 1, "assetKey": "/v.mp4", "expectedTotal": 5000})
        )

        with cdn.client() as client:
            transfer_stream(f"{CDN}/v.mp4?{SIG}", destination, client=client)

        assert destination.read_bytes() == VIDEO_BYTES

    def test_asset_key_ignores_signature_and_cdn_edge(self) -> None:
        assert asset_key(f"{CDN}/v.mp4?{SIG}") == asset_key(
            "https://scontent-fra5-2.cdninstagram.com/v.mp4?oh=OTHER&oe=6B000000"
        )

    def test_asset_key_separates_two_sizes_of_one_x_picture(self) -> None:
        """`/media/<id>` is every size of the picture; `name` says which."""
        picture = "https://pbs.twimg.com/media/AbC?format=jpg"
        assert asset_key(f"{picture}&name=orig") != asset_key(f"{picture}&name=small")

    def test_asset_key_separates_two_renditions_that_share_a_path(self) -> None:
        """ADR-B2. All thirteen Instagram renditions of one photo live on ONE
        CDN path and differ only by `stp` -- so a key made of the path alone
        cannot tell a 1122x1402 original from a 720x900 scale of it."""
        photo = f"{CDN}/v/t51.71878-15/767389470_179.heic?{SIG}"
        assert asset_key(f"{photo}&stp=dst-jpg_e35_tt6") != asset_key(
            f"{photo}&stp=dst-jpg_e35_p720x720_tt6"
        )

    def test_resume_rejects_a_part_from_another_rendition(self, tmp_path) -> None:
        """ADR-B2, end to end: the corruption this prevents is SIZE-CORRECT.

        Interrupt `--policy best` at 800 of 5000 bytes, then run
        `--policy max-height:720`. Same path, so the old asset key matched;
        the single-stream path never passes `expected_total`, so the
        discriminating branch in `resume_offset` is skipped; and 800 is less
        than the recorded 5000, so the size check does not fire either. The
        transfer then appends 400 bytes of the small rendition to 800 bytes of
        the large one and lands on exactly 1200 bytes -- the small rendition's
        true length. Every check downstream reads that as success.

        This was latent while `--policy` was broken (every policy returned the
        same file, so one path really did mean one set of bytes). Fixing the
        extractor is what made it reachable.
        """
        original_url = f"{CDN}/photo.heic?{SIG}&stp=dst-jpg_e35_tt6"
        small_url = f"{CDN}/photo.heic?{SIG}&stp=dst-jpg_e35_p720x720_tt6"
        original_bytes, small_bytes = b"O" * 5000, b"S" * 1200

        def handler(request: httpx.Request) -> httpx.Response:
            body = (
                original_bytes
                if "p720x720" not in str(request.url)
                else small_bytes
            )
            range_header = request.headers.get("range")
            if range_header:
                start = int(range_header.removeprefix("bytes=").split("-")[0])
                return httpx.Response(
                    206,
                    content=body[start:],
                    headers={
                        "content-range": f"bytes {start}-{len(body) - 1}/{len(body)}"
                    },
                )
            return httpx.Response(200, content=body)

        destination = tmp_path / "photo.jpg"
        part = part_of(destination)
        part.write_bytes(original_bytes[:800])
        part.with_name(part.name + ".meta").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "assetKey": asset_key(original_url),
                    "expectedTotal": len(original_bytes),
                }
            )
        )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            transfer_stream(small_url, destination, client=client)

        written = destination.read_bytes()
        assert written == small_bytes, "a rendition boundary was crossed mid-file"
        assert b"O" not in written, "bytes from the other rendition survived"

    def test_resume_offset_sweeps_a_sidecar_orphaned_by_a_finished_transfer(
        self, tmp_path
    ) -> None:
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        orphan = part.with_name(part.name + ".meta")
        orphan.write_text(json.dumps({"assetKey": "/v.mp4", "expectedTotal": 5000}))

        assert resume_offset(part, url=f"{CDN}/v.mp4", expected_total=None) == 0
        assert not orphan.exists()


# --- retries -----------------------------------------------------------------


class TestRetries:
    def test_a_dropped_connection_resumes_from_what_landed(self, cdn, tmp_path) -> None:
        destination = tmp_path / "out.mp4"
        events: list[ProgressEvent] = []
        cdn.flaky["/v.mp4"] = 1  # first attempt dies before any bytes

        with cdn.client() as client:
            transfer_stream(
                f"{CDN}/v.mp4?{SIG}", destination, client=client, pump=_pump(events.append)
            )

        assert destination.read_bytes() == VIDEO_BYTES
        assert len(cdn.requests) == 2
        # The retry must not have counted the resumed prefix twice.
        assert max(event.bytes_done for event in events) == 5000

    def test_a_403_is_terminal_and_names_the_two_known_causes(self, cdn, tmp_path) -> None:
        """A mangled or expired signature is a verdict, not a hiccup;
        retrying it just spends requests."""
        cdn.status_for["/v.mp4"] = 403

        with cdn.client() as client:
            with pytest.raises(MediaTransferFailedError, match="TRAP-4|expired"):
                transfer_stream(f"{CDN}/v.mp4?{SIG}", tmp_path / "out.mp4", client=client)

        assert len(cdn.requests) == 1

    def test_a_429_surfaces_as_rate_limited_not_as_a_transfer_failure(
        self, cdn, tmp_path
    ) -> None:
        cdn.status_for["/v.mp4"] = 429
        with cdn.client() as client:
            with pytest.raises(RateLimitedError):
                transfer_stream(f"{CDN}/v.mp4?{SIG}", tmp_path / "out.mp4", client=client)


# --- a mirror whose copy has a hole in it (P-100) ----------------------------


class _Severed(httpx.SyncByteStream):
    """A body that stops arriving part-way, the way the Akamai mirror did."""

    def __init__(self, body: bytes) -> None:
        self.body = body

    def __iter__(self):
        yield self.body
        raise httpx.RemoteProtocolError("peer closed connection")


class FakeMirrors:
    """One asset on two hosts. `bad.test` closes at `HOLE`, every time.

    Measured 2026-12-22 on a 22 MB Bilibili audio track: the server closes at
    the same absolute byte whatever the range asked for, and serves the bytes
    after the hole normally. `good.test` holds the whole file.
    """

    BODY = bytes(range(256)) * 40
    HOLE = 3000

    def __init__(self) -> None:
        self.requests: list[tuple[str, int]] = []
        self.status: dict[str, int] = {}
        self.body_on: dict[str, bytes] = {}
        #: Hosts that take the `Range` and answer from byte zero all the same.
        self.from_zero: set[str] = set()

    def handler(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        start = int(
            request.headers.get("range", "bytes=0-").removeprefix("bytes=").split("-")[0]
        )
        self.requests.append((host, start))
        if host in self.status:
            return httpx.Response(self.status[host], text="denied")
        body = self.body_on.get(host, self.BODY)
        if host in self.from_zero:
            start = 0
        headers = {"content-range": f"bytes {start}-{len(body) - 1}/{len(body)}"}
        if host == "bad.test" and start <= self.HOLE:
            return httpx.Response(
                206, headers=headers, stream=_Severed(body[start : self.HOLE])
            )
        return httpx.Response(206, headers=headers, content=body[start:])

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))


BAD = "https://bad.test/upgcxcode/1-30280.m4s?sig=one"
GOOD = "https://good.test/upgcxcode/1-30280.m4s?sig=one"


class TestAMirrorWithAHole:
    def test_the_hole_alone_is_never_passed(self, tmp_path) -> None:
        """The control: without a second mirror this is the fault as reported,
        and what is left behind stops at the same byte on every attempt."""
        mirrors = FakeMirrors()
        destination = tmp_path / "a.m4a"
        with mirrors.client() as client:
            with pytest.raises(TransferInterrupted) as caught:
                transfer_stream(BAD, destination, client=client, chunk_size=1000)

        assert not destination.exists()
        assert part_of(destination).stat().st_size == 3000
        assert [host for host, _ in mirrors.requests] == ["bad.test"] * 3
        assert caught.value.error_code == "transfer_interrupted"
        # Where it stopped, out of how much, and what broke.
        assert "byte 3000 of 10240" in str(caught.value)
        assert "RemoteProtocolError" in str(caught.value)

    def test_the_next_mirror_continues_what_landed(self, tmp_path) -> None:
        mirrors = FakeMirrors()
        destination = tmp_path / "a.m4a"
        with mirrors.client() as client:
            transfer_stream(
                BAD, destination, client=client, chunk_size=1000, backup_urls=[GOOD]
            )

        assert destination.read_bytes() == FakeMirrors.BODY
        # Continued, not started over: the second mirror was asked for the rest.
        assert mirrors.requests[-1] == ("good.test", 3000)

    def test_a_mirror_that_works_never_reaches_the_backup(self, tmp_path) -> None:
        mirrors = FakeMirrors()
        with mirrors.client() as client:
            transfer_stream(GOOD, tmp_path / "a.m4a", client=client, backup_urls=[BAD])
        assert [host for host, _ in mirrors.requests] == ["good.test"]

    def test_a_refusal_from_the_first_mirror_is_still_a_verdict(self, tmp_path) -> None:
        """A 4xx says something about the link, and the backup carries the same
        one; only a connection that broke moves on."""
        mirrors = FakeMirrors()
        mirrors.status["bad.test"] = 404
        with mirrors.client() as client:
            with pytest.raises(MediaTransferFailedError, match="HTTP 404"):
                transfer_stream(BAD, tmp_path / "a.m4a", client=client, backup_urls=[GOOD])
        assert len(mirrors.requests) == 1

    def test_a_refusing_backup_does_not_hide_the_break(self, tmp_path) -> None:
        mirrors = FakeMirrors()
        mirrors.status["good.test"] = 403
        with mirrors.client() as client:
            with pytest.raises(TransferInterrupted) as caught:
                transfer_stream(
                    BAD, tmp_path / "a.m4a", client=client, chunk_size=1000,
                    backup_urls=[GOOD],
                )
        assert "bad.test broke 3 times" in str(caught.value)
        assert "HTTP 403" in str(caught.value)
        assert "sig=one" not in str(caught.value)

    def test_a_copy_of_another_size_is_never_spliced_on(self, tmp_path) -> None:
        mirrors = FakeMirrors()
        mirrors.body_on["good.test"] = b"x" * 9000
        destination = tmp_path / "a.m4a"
        with mirrors.client() as client:
            with pytest.raises(TransferInterrupted, match="states 9000 bytes"):
                transfer_stream(
                    BAD, destination, client=client, chunk_size=1000, backup_urls=[GOOD]
                )
        assert not destination.exists()

    def test_a_mirror_under_another_path_has_to_be_the_same_size(self, tmp_path) -> None:
        """Its `.part` starts over, so nothing on disk remembers the size."""
        elsewhere = "https://good.test/v1/resource/1-30280.m4s?sig=one"
        mirrors = FakeMirrors()
        destination = tmp_path / "a.m4a"
        with mirrors.client() as client:
            transfer_stream(
                BAD, destination, client=client, chunk_size=1000, backup_urls=[elsewhere]
            )
            assert destination.read_bytes() == FakeMirrors.BODY
            mirrors.body_on["good.test"] = b"x" * 9000
            with pytest.raises(TransferInterrupted, match="states 9000 bytes"):
                transfer_stream(
                    BAD, tmp_path / "b.m4a", client=client, chunk_size=1000,
                    backup_urls=[elsewhere],
                )
        assert not (tmp_path / "b.m4a").exists()

    def test_a_mirror_answering_from_zero_never_finishes_a_partial_file(self, tmp_path) -> None:
        """Before the fix the 3000 bytes on disk were renamed as the whole
        file and reported `ok`: no total had been read when the loop stopped."""
        mirrors = FakeMirrors()
        mirrors.from_zero.add("good.test")
        destination = tmp_path / "a.m4a"
        with mirrors.client() as client:
            with pytest.raises(TransferInterrupted, match="from byte 0 when asked for byte 3000"):
                transfer_stream(
                    BAD, destination, client=client, chunk_size=1000, backup_urls=[GOOD]
                )
        assert not destination.exists()

    def test_a_stop_is_heard_while_no_source_connects(self, tmp_path) -> None:
        asked: list[str] = []

        def refuse(request: httpx.Request) -> httpx.Response:
            asked.append(request.url.host)
            raise httpx.ConnectError("refused")

        with httpx.Client(transport=httpx.MockTransport(refuse)) as client:
            with pytest.raises(TransferCancelled):
                transfer_stream(
                    BAD, tmp_path / "a.m4a", client=client, backup_urls=[GOOD],
                    cancel=lambda: len(asked) >= 1,
                )
        assert asked == ["bad.test"]

    @pytest.mark.parametrize("holed", ["video", "audio"])
    def test_each_half_of_a_muxed_item_has_its_own_backups(self, tmp_path, holed) -> None:
        """The reported fault was the AUDIO of a muxed video."""
        mirrors = FakeMirrors()
        broken = {"url": BAD, "backup_urls": [GOOD], "expires_at": None}
        whole = {"url": GOOD, "expires_at": None}
        item = _video_item(needs_mux=True)
        item = item.model_copy(
            update={
                "chosen": item.chosen.model_copy(update=broken if holed == "video" else whole),
                "audio": item.audio.model_copy(update=broken if holed == "audio" else whole),
            }
        )
        with mirrors.client() as client:
            row = download_item(
                item, _plan(tmp_path, ffmpeg="ffmpeg"), client=client,
                post_url="https://ig/p/X/", now=NOW,
                mux=lambda v, a, d, *, ffmpeg: d.write_bytes(v.read_bytes() + a.read_bytes()),
            )
        assert row.status == "ok", row.error_detail
        assert Path(row.path).read_bytes() == FakeMirrors.BODY * 2

    def test_an_item_hands_its_backups_to_the_transfer(self, tmp_path) -> None:
        """The wiring, not the engine: a field no transfer reads is not a fix."""
        mirrors = FakeMirrors()
        item = _video_item()
        item = item.model_copy(
            update={"chosen": item.chosen.model_copy(
                update={"url": BAD, "backup_urls": [GOOD], "expires_at": None})}
        )
        with mirrors.client() as client:
            row = download_item(
                item, _plan(tmp_path), client=client, post_url="https://ig/p/X/", now=NOW
            )
        assert row.status == "ok", row.error_detail
        assert Path(row.path).read_bytes() == FakeMirrors.BODY


# --- expiry ------------------------------------------------------------------


class TestExpiry:
    def test_a_dead_signature_is_refused_before_a_single_byte_moves(self, cdn, tmp_path) -> None:
        """§5.7: name the post, never collect a folder of 403s."""
        item = _video_item(expires_at=(NOW - timedelta(hours=1)).isoformat())

        with cdn.client() as client:
            row = download_item(
                item, _plan(tmp_path), client=client, post_url="https://ig/p/X/", now=NOW
            )

        assert row.status == "failed"
        assert row.error_code == "link_expired"
        assert cdn.requests == []

    def test_an_unknown_expiry_is_not_treated_as_an_expiry(self) -> None:
        check_not_expired(Variant(url="x", ext="mp4", expires_at=None), post_url="p", now=NOW)

    def test_an_expiry_in_the_future_passes(self) -> None:
        check_not_expired(
            Variant(url="x", ext="mp4", expires_at=(NOW + timedelta(hours=2)).isoformat()),
            post_url="p",
            now=NOW,
        )

    def test_an_expiry_exactly_now_is_treated_as_expired(self) -> None:
        with pytest.raises(LinkExpired):
            check_not_expired(
                Variant(url="x", ext="mp4", expires_at=NOW.isoformat()), post_url="p", now=NOW
            )


# --- mux ---------------------------------------------------------------------


class TestMux:
    def test_a_muxed_item_transfers_both_streams_and_joins_them(self, cdn, tmp_path) -> None:
        calls: list[tuple[Path, Path, Path]] = []

        def fake_mux(video: Path, audio: Path, destination: Path, *, ffmpeg: str) -> None:
            calls.append((video, audio, destination))
            destination.write_bytes(video.read_bytes() + audio.read_bytes())

        item = _video_item(needs_mux=True)
        with cdn.client() as client:
            row = download_item(
                item,
                _plan(tmp_path, ffmpeg="ffmpeg"),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
                mux=fake_mux,
            )

        assert row.status == "ok"
        video_path, audio_path, destination = calls[0]
        assert Path(str(row.path)) == destination
        assert destination.read_bytes() == VIDEO_BYTES + AUDIO_BYTES
        # The intermediates are ours, not the user's: they go away.
        assert not video_path.exists() and not audio_path.exists()
        assert list(destination.parent.glob("*.part")) == []

    def test_the_total_covers_both_streams_before_the_first_byte(self, cdn, tmp_path) -> None:
        """Otherwise the bar fills on the video and jumps backwards when the
        audio starts."""
        events: list[ProgressEvent] = []
        with cdn.client() as client:
            download_item(
                _video_item(needs_mux=True),
                _plan(tmp_path, ffmpeg="ffmpeg"),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
                on_progress=events.append,
                mux=lambda v, a, d, *, ffmpeg: d.write_bytes(b"muxed"),
            )

        transferring = [event for event in events if event.phase == "transferring"]
        assert {event.bytes_total for event in transferring} == {len(VIDEO_BYTES + AUDIO_BYTES)}
        done = [event.bytes_done for event in transferring]
        assert done == sorted(done), "progress must never move backwards"

    def test_the_mux_gets_its_own_phase_so_the_bar_is_not_stuck_at_full(
        self, cdn, tmp_path
    ) -> None:
        events: list[ProgressEvent] = []
        with cdn.client() as client:
            download_item(
                _video_item(needs_mux=True),
                _plan(tmp_path, ffmpeg="ffmpeg"),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
                on_progress=events.append,
                mux=lambda v, a, d, *, ffmpeg: d.write_bytes(b"muxed"),
            )

        assert events[-1].phase == "muxing"
        assert events[-1].bytes_done == events[-1].bytes_total

    def test_needing_a_mux_without_ffmpeg_fails_loudly(self, cdn, tmp_path) -> None:
        with cdn.client() as client:
            row = download_item(
                _video_item(needs_mux=True),
                _plan(tmp_path, ffmpeg=None),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
            )
        assert row.status == "failed"
        assert row.error_code == DependencyMissingError.error_code

    def test_a_mux_variant_with_no_audio_track_refuses_to_write_a_silent_video(
        self, cdn, tmp_path
    ) -> None:
        """`needsMux` is a promise that a second stream exists. A broken
        promise must not resolve to "ship the video-only bytes"."""
        item = _video_item(needs_mux=True)
        item.audio = None

        with cdn.client() as client:
            row = download_item(
                item,
                _plan(tmp_path, ffmpeg="ffmpeg"),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
            )

        assert row.status == "failed"
        assert "no audio track" in (row.error_detail or "")
        assert list(tmp_path.rglob("*.mp4")) == []

    def test_a_dead_audio_signature_is_caught_before_the_video_transfer(
        self, cdn, tmp_path
    ) -> None:
        item = _video_item(needs_mux=True)
        assert item.audio is not None
        item.audio.expires_at = (NOW - timedelta(minutes=5)).isoformat()

        with cdn.client() as client:
            row = download_item(
                item,
                _plan(tmp_path, ffmpeg="ffmpeg"),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
            )

        assert row.error_code == "link_expired"
        assert cdn.requests == [], "the expensive transfer must not have started"

    def test_ffmpeg_argv_copies_streams_and_never_goes_through_a_shell(self, tmp_path) -> None:
        seen: dict[str, object] = {}

        def runner(argv, **kwargs):
            seen["argv"] = argv
            seen["kwargs"] = kwargs
            Path(argv[-1]).write_bytes(b"muxed")

            class Completed:
                returncode = 0
                stderr = ""

            return Completed()

        destination = tmp_path / "out.mp4"
        mux_streams(
            tmp_path / "v", tmp_path / "a", destination, ffmpeg="C:/ff.exe", runner=runner
        )

        argv = seen["argv"]
        assert argv[0] == "C:/ff.exe"
        assert "-c" in argv and argv[argv.index("-c") + 1] == "copy"
        assert "+faststart" in argv
        assert seen["kwargs"]["shell"] is False
        assert destination.read_bytes() == b"muxed"

    def test_the_output_format_is_stated_because_the_filename_says_part(
        self, tmp_path
    ) -> None:
        """The defect the first live run found (2026-08-17). ffmpeg picks its
        muxer from the extension, and atomicity means writing to
        `<name>.mp4.part` -- so inference sees `.part`, knows no such format,
        and dies with `Invalid argument` after both streams have already
        transferred. Every test in this file supplies its own mux callable,
        so the suite was green while the real thing could not write a file.
        """
        seen: dict[str, list[str]] = {}

        def runner(argv, **kwargs):
            seen["argv"] = argv
            Path(argv[-1]).write_bytes(b"muxed")

            class Completed:
                returncode = 0
                stderr = ""

            return Completed()

        for suffix, expected in ((".mp4", "mp4"), (".webm", "webm")):
            mux_streams(
                tmp_path / "v",
                tmp_path / "a",
                tmp_path / f"out{suffix}",
                ffmpeg="ff",
                runner=runner,
            )
            argv = seen["argv"]
            assert "-f" in argv, f"{suffix}: no explicit format"
            assert argv[argv.index("-f") + 1] == expected
            assert argv[-1].endswith(".part"), "the output is still written atomically"
            # `+faststart` is an mp4 flag; passing it to the webm muxer is an
            # error, not a no-op.
            assert ("+faststart" in argv) is (expected == "mp4")

    def test_a_failing_ffmpeg_leaves_no_part_and_reports_its_last_line(self, tmp_path) -> None:
        def runner(argv, **kwargs):
            class Completed:
                returncode = 1
                stderr = "some noise\nInvalid data found when processing input"

            return Completed()

        destination = tmp_path / "out.mp4"
        with pytest.raises(MediaTransferFailedError, match="Invalid data found"):
            mux_streams(tmp_path / "v", tmp_path / "a", destination, ffmpeg="ff", runner=runner)

        assert not destination.exists()
        assert not part_of(destination).exists()


# --- manifest-level ----------------------------------------------------------


class TestDownloadManifest:
    def test_one_dead_item_does_not_cost_the_user_the_others(self, cdn, tmp_path) -> None:
        cdn.assets["/broken.jpg"] = b"x"
        cdn.status_for["/broken.jpg"] = 403
        cdn.assets["/good.jpg"] = b"J" * 40

        manifest = _manifest(
            [
                _image_item(0, "/good.jpg"),
                _image_item(1, "/broken.jpg"),
                _image_item(2, "/good.jpg"),
            ]
        )
        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                now=lambda: NOW,
            )

        assert [row.status for row in result.items] == ["ok", "failed", "ok"]
        assert result.ok is False
        assert result.items[1].error_code == "media_transfer_failed"

    def test_select_marks_the_rest_skipped_rather_than_failed(self, cdn, tmp_path) -> None:
        cdn.assets["/good.jpg"] = b"J" * 40
        manifest = _manifest([_image_item(index, "/good.jpg") for index in range(3)])

        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                select={1},
                now=lambda: NOW,
            )

        assert [row.status for row in result.items] == ["skipped", "ok", "skipped"]
        assert result.ok is True

    def test_cancelling_stops_the_run_and_skips_what_is_left(self, cdn, tmp_path) -> None:
        cdn.assets["/good.jpg"] = b"J" * 4000
        manifest = _manifest([_image_item(index, "/good.jpg") for index in range(3)])
        calls = {"n": 0}

        def cancel() -> bool:
            calls["n"] += 1
            return calls["n"] > 2

        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                cancel=cancel,
                now=lambda: NOW,
            )

        assert result.stop_reason == "user_cancelled"
        assert result.ok is False
        assert [row.status for row in result.items] == ["ok", "skipped", "skipped"]

    def test_a_cancel_mid_transfer_keeps_the_bytes_and_their_provenance(
        self, cdn, tmp_path
    ) -> None:
        """Queue INV-4 demotes live tasks to PAUSED, so a cancelled transfer
        is a *paused* one: throwing its bytes away would make resume a lie."""
        destination = tmp_path / "out.mp4"
        chunks = {"n": 0}

        def cancel() -> bool:
            chunks["n"] += 1
            return chunks["n"] > 3

        with cdn.client() as client:
            with pytest.raises(TransferCancelled):
                transfer_stream(
                    f"{CDN}/v.mp4?{SIG}",
                    destination,
                    client=client,
                    cancel=cancel,
                    chunk_size=512,
                )

        part = part_of(destination)
        assert not destination.exists()
        assert 0 < part.stat().st_size < len(VIDEO_BYTES)
        sidecar = json.loads(part.with_name(part.name + ".meta").read_text(encoding="utf-8"))
        assert sidecar["assetKey"] == "/v.mp4"

        # ...and the next run continues from exactly there.
        stopped_at = part.stat().st_size
        cdn.requests.clear()
        with cdn.client() as client:
            transfer_stream(f"{CDN}/v.mp4?{SIG}", destination, client=client, chunk_size=512)

        assert cdn.requests[0][1].startswith(f"bytes={stopped_at}-")
        assert destination.read_bytes() == VIDEO_BYTES

    def test_the_post_directory_carries_its_own_manifest_and_info(self, cdn, tmp_path) -> None:
        """`manifest.json` is what makes `fetch --manifest` work without a
        re-probe, which is why probe and fetch are separate verbs at all."""
        cdn.assets["/good.jpg"] = b"J" * 40
        manifest = _manifest([_image_item(0, "/good.jpg")])
        manifest.source.caption = "a caption"
        manifest.source.author = "someone"

        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                now=lambda: NOW,
            )

        post_dir = Path(str(result.items[0].path)).parent
        written = json.loads((post_dir / "manifest.json").read_text(encoding="utf-8"))
        assert written["source"]["id"] == "SHORT"
        info = (post_dir / "_info.txt").read_text(encoding="utf-8")
        assert "a caption" in info and "someone" in info

    def test_a_path_escape_attempt_is_refused(self, cdn, tmp_path) -> None:
        cdn.assets["/good.jpg"] = b"J" * 40
        manifest = _manifest([_image_item(0, "/good.jpg")])
        manifest.source.author = "../../../etc"

        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                now=lambda: NOW,
            )

        written = Path(str(result.items[0].path)).resolve()
        assert tmp_path.resolve() in written.parents

    def test_the_output_directory_uses_the_posts_own_date(self, cdn, tmp_path) -> None:
        cdn.assets["/good.jpg"] = b"J" * 40
        manifest = _manifest([_image_item(0, "/good.jpg")])
        manifest.source.timestamp = "2024-03-09T08:30:00+00:00"

        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                now=lambda: NOW,
            )

        assert "2024-03-09_SHORT" in str(result.items[0].path)


class TestSelectSpec:
    def test_a_range_and_a_list_both_parse(self) -> None:
        assert selected_indices("0,2,5-7", range(10)) == {0, 2, 5, 6, 7}

    def test_no_spec_means_everything_which_is_not_the_empty_set(self) -> None:
        assert selected_indices(None, range(3)) is None
        assert selected_indices("  ", range(3)) is None

    def test_naming_an_item_that_does_not_exist_is_an_error_not_a_silent_drop(self) -> None:
        with pytest.raises(ValueError, match="do not exist"):
            selected_indices("0,9", range(3))

    def test_unparseable_pieces_are_rejected(self) -> None:
        with pytest.raises(ValueError):
            selected_indices("0,x", range(3))


class TestProbeTotal:
    def test_a_one_byte_ranged_get_reports_the_whole_size(self, cdn) -> None:
        with cdn.client() as client:
            assert probe_total_bytes(f"{CDN}/v.mp4?{SIG}", client=client) == 5000
        assert cdn.requests == [("/v.mp4", "bytes=0-0")]

    def test_a_403_surfaces_here_rather_than_after_the_expensive_transfer(self, cdn) -> None:
        cdn.status_for["/a.m4a"] = 403
        with cdn.client() as client:
            with pytest.raises(MediaTransferFailedError):
                probe_total_bytes(f"{CDN}/a.m4a?{SIG}", client=client)

    @pytest.mark.parametrize("status", [403, 429, 500])
    def test_a_transfer_error_never_carries_the_signature(
        self, cdn, status, tmp_path
    ) -> None:
        """Security review, 2026-08-25. Pre-existing, and reachable from
        every verb -- but `mfp brief` gave it a new audience.

        These messages reach the terminal, the error bundle on disk, and an
        AI agent's own tool output, which gets pasted into bug reports. A
        signed CDN URL is a short-lived credential for somebody's bytes.
        `logs.safe_url` existed for this and was not applied here.
        """
        cdn.status_for["/v.mp4"] = status
        with cdn.client() as client:
            with pytest.raises(MfpError) as caught:
                transfer_stream(f"{CDN}/v.mp4?{SIG}", tmp_path / "out.mp4", client=client)

        message = f"{caught.value} {caught.value.context}"
        for secret in ("oh=00_AYA", "oe=6A7D6456", SIG):
            assert secret not in message, f"the signature leaked: {message}"
        assert "/v.mp4" in message, "the path is the diagnostic; keep it"


# --- measuring an image whose URL would not declare its size (M1) ------------


def jpeg_bytes(width: int, height: int) -> bytes:
    from io import BytesIO

    from PIL import Image

    buffer = BytesIO()
    Image.new("RGB", (width, height), (30, 60, 90)).save(buffer, format="JPEG")
    return buffer.getvalue()


class TestMeasuredSize:
    def test_reads_the_header_out_of_a_ranged_get(self) -> None:
        body = jpeg_bytes(720, 900)
        seen: list[str | None] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.headers.get("range"))
            return httpx.Response(206, content=body[:32768])

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            assert measured_size(f"{CDN}/a.jpg?{SIG}", client=client) == (720, 900)
        assert seen == ["bytes=0-32767"]

    def test_it_never_needs_the_whole_file(self) -> None:
        """A 4000x3000 JPEG is megabytes; the header is in the first blocks."""
        body = jpeg_bytes(4000, 3000)
        assert len(body) > 32768

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(206, content=body[:32768])

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            assert measured_size(f"{CDN}/a.jpg?{SIG}", client=client) == (4000, 3000)

    @pytest.mark.parametrize(
        ("status", "content", "label"),
        [
            (403, b"denied", "a refused thumbnail"),
            (404, b"gone", "a missing asset"),
            (500, b"boom", "a broken edge"),
            (206, b"not an image at all", "bytes that are not an image"),
            (206, b"", "an empty body"),
        ],
    )
    def test_every_failure_is_an_unknown_size_not_an_exception(
        self, status, content, label
    ) -> None:
        """This runs over EVERY unresolved candidate at probe time. One
        refused thumbnail must not fail the whole probe -- which is the
        difference from `probe_total_bytes`, which does raise on a 4xx
        because it guards a transfer about to happen."""

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(status, content=content)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            assert measured_size(f"{CDN}/a.jpg?{SIG}", client=client) is None, label

    def test_a_redirect_to_a_different_asset_is_not_trusted(self) -> None:
        """Review finding, 2026-08-25.

        `build_client` follows redirects because fbcdn moves between edge
        nodes -- but an edge failover keeps the asset's PATH, and a
        substituted placeholder does not. Parsing the placeholder would
        report its dimensions as this rendition's: a confident wrong number
        where the doctrine calls for None.
        """
        placeholder = jpeg_bytes(64, 64)

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/wanted.jpg":
                return httpx.Response(
                    302, headers={"location": f"{CDN}/content-unavailable.jpg"}
                )
            return httpx.Response(200, content=placeholder)

        with httpx.Client(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as client:
            assert measured_size(f"{CDN}/wanted.jpg?{SIG}", client=client) is None

    def test_a_redirect_to_the_same_path_on_another_edge_is_fine(self) -> None:
        """The negative control: fbcdn really does hand out these 302s, and
        refusing them would strand the fallback on a normal failover."""
        body = jpeg_bytes(720, 900)

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "scontent-lax3-1.cdninstagram.com":
                return httpx.Response(
                    302,
                    headers={
                        "location": "https://scontent-fra5-2.cdninstagram.com/a.jpg"
                    },
                )
            return httpx.Response(200, content=body)

        with httpx.Client(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as client:
            assert measured_size(f"{CDN}/a.jpg?{SIG}", client=client) == (720, 900)

    def test_a_server_ignoring_the_range_does_not_buffer_the_whole_image(self) -> None:
        """Review finding. A 200 answer carries the ENTIRE file, and this
        runs over every unresolved candidate of a post."""
        body = jpeg_bytes(4000, 3000)
        assert len(body) > 4 * download.IMAGE_HEADER_BYTES
        delivered = 0

        def handler(request: httpx.Request) -> httpx.Response:
            def stream():
                nonlocal delivered
                for start in range(0, len(body), 8192):
                    delivered += len(body[start : start + 8192])
                    yield body[start : start + 8192]

            return httpx.Response(200, content=stream())

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            assert measured_size(f"{CDN}/a.jpg?{SIG}", client=client) == (4000, 3000)

        assert delivered <= download.IMAGE_HEADER_BYTES + 8192, (
            f"read {delivered} bytes of a {len(body)}-byte file"
        )

    def test_a_transport_error_is_an_unknown_size_too(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("no route", request=request)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            assert measured_size(f"{CDN}/a.jpg?{SIG}", client=client) is None

    def test_the_static_parser_and_the_measurement_agree(self) -> None:
        """The watchdog on D-93.

        `stp` parsing answers for free and this fallback then never runs --
        which means nothing would notice if Instagram changed the token
        grammar and the parser started returning quietly wrong numbers. So
        the two paths are compared here, on the measured 13-row shape, with
        the bytes stubbed. If this fails, trust the measurement and not the
        parser.
        """
        from mfp.adapters.instagram.extract import classify_image_candidates
        from tests.unit.test_extract import MEASURED_SIZES, MEASURED_STP, ig_photo_node

        classified = classify_image_candidates(ig_photo_node())
        expected = dict(zip(MEASURED_STP, MEASURED_SIZES))
        # Without this the loop below passes by iterating nothing (P-4).
        assert len(classified.renditions) == 6

        for variant in classified.renditions:
            stp = httpx.URL(variant.url).params.get("stp")
            body = jpeg_bytes(*expected[stp])

            def handler(request: httpx.Request, body: bytes = body) -> httpx.Response:
                return httpx.Response(206, content=body[:32768])

            with httpx.Client(transport=httpx.MockTransport(handler)) as client:
                measured = measured_size(variant.url, client=client)

            assert (variant.width, variant.height) == measured, (
                f"static parse and measurement disagree for {stp}"
            )


# --- helpers -----------------------------------------------------------------


def _pump(callback):
    from mfp.download import _ProgressPump

    ticks = iter(range(0, 100000))
    return _ProgressPump(
        item_index=0, on_progress=callback, monotonic=lambda: next(ticks) * 0.5
    )


def _plan(tmp_path: Path, *, ffmpeg: str | None = None) -> TransferPlan:
    return TransferPlan(
        output_root=tmp_path,
        platform="instagram",
        author="someone",
        date="2026-08-17",
        post_id="SHORT",
        ffmpeg=ffmpeg,
    )


def _video_item(*, needs_mux: bool = False, expires_at: str | None = None) -> MediaItem:
    return MediaItem(
        index=0,
        kind="video",
        variants=[
            Variant(
                url=f"{CDN}/v.mp4?{SIG}",
                ext="mp4",
                height=1080,
                needs_mux=needs_mux,
                expires_at=expires_at,
            )
        ],
        chosen=Variant(
            url=f"{CDN}/v.mp4?{SIG}",
            ext="mp4",
            height=1080,
            needs_mux=needs_mux,
            expires_at=expires_at,
        ),
        audio=Variant(url=f"{CDN}/a.m4a?{SIG}", ext="m4a", has_audio=True),
    )


def _image_item(index: int, path: str) -> MediaItem:
    variant = Variant(url=f"{CDN}{path}?{SIG}", ext="jpg", width=1440)
    return MediaItem(index=index, kind="image", variants=[variant], chosen=variant)


def _manifest(items: list[MediaItem]) -> Manifest:
    return Manifest(
        source=ManifestSource(
            platform="instagram", url="https://www.instagram.com/p/SHORT/", id="SHORT"
        ),
        items=items,
    )


# --- the paths a first pass leaves uncovered ---------------------------------


class TestEdges:
    def test_a_sidecar_total_that_contradicts_the_callers_total_discards_the_part(
        self, cdn, tmp_path
    ) -> None:
        """The asset at this path changed size since the partial was written.
        Same path, different bytes -- resuming would splice two assets."""
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        part.write_bytes(b"Z" * 100)
        part.with_name(part.name + ".meta").write_text(
            json.dumps({"assetKey": "/v.mp4", "expectedTotal": 4096})
        )

        assert resume_offset(part, url=f"{CDN}/v.mp4", expected_total=5000) == 0
        assert not part.exists()

    def test_a_total_the_server_declines_to_state_is_reported_as_unknown(
        self, tmp_path
    ) -> None:
        """Neither Content-Range nor Content-Length: progress says None
        rather than inventing a denominator."""

        def handler(request: httpx.Request) -> httpx.Response:
            # An iterator body makes httpx stream it with no Content-Length,
            # which is what a chunked response looks like from our side.
            return httpx.Response(200, content=iter([b"J" * 40]))

        events: list[ProgressEvent] = []
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            transfer_stream(
                f"{CDN}/v.mp4", tmp_path / "out.mp4", client=client, pump=_pump(events.append)
            )
        assert events[-1].bytes_total is None
        assert events[-1].eta_seconds is None

    def test_probing_a_total_survives_a_dead_connection(self, cdn) -> None:
        """An unknown total is survivable; refusing to transfer over it is not."""
        cdn.flaky["/v.mp4"] = 5
        with cdn.client() as client:
            assert probe_total_bytes(f"{CDN}/v.mp4", client=client) is None

    def test_a_connection_that_keeps_dropping_gives_up_after_three_attempts(
        self, cdn, tmp_path
    ) -> None:
        cdn.flaky["/v.mp4"] = 99
        with cdn.client() as client:
            with pytest.raises(TransferInterrupted, match="broke 3 times"):
                transfer_stream(f"{CDN}/v.mp4", tmp_path / "out.mp4", client=client)
        assert len(cdn.requests) == 3

    def test_progress_rewinds_when_the_server_ignores_a_resume(self, cdn, tmp_path) -> None:
        """The counter has to give the prefix back, or the item finishes
        reporting more bytes than the file contains."""
        cdn.honour_range = False
        destination = tmp_path / "out.mp4"
        part = part_of(destination)
        part.write_bytes(VIDEO_BYTES[:2000])
        part.with_name(part.name + ".meta").write_text(
            json.dumps({"assetKey": "/v.mp4", "expectedTotal": 5000})
        )
        events: list[ProgressEvent] = []

        with cdn.client() as client:
            transfer_stream(
                f"{CDN}/v.mp4",
                destination,
                client=client,
                pump=_pump(events.append),
                chunk_size=512,
            )

        assert events[-1].bytes_done == 5000
        assert destination.stat().st_size == 5000

    def test_an_unparseable_expiry_does_not_block_the_transfer(self) -> None:
        """`expiresAt` is remote-derived. Garbage in it must not be read as
        "expired" -- that would refuse a perfectly good URL."""
        check_not_expired(
            Variant(url="x", ext="mp4", expires_at="not-a-timestamp"), post_url="p", now=NOW
        )

    def test_an_item_with_nothing_choosable_reports_the_missing_dependency(
        self, cdn, tmp_path
    ) -> None:
        item = _video_item()
        item.chosen = None

        with cdn.client() as client:
            row = download_item(
                item, _plan(tmp_path), client=client, post_url="https://ig/p/X/", now=NOW
            )

        assert row.status == "failed"
        assert row.error_code == DependencyMissingError.error_code
        assert "ffmpeg" in (row.error_detail or "")

    def test_the_run_that_asked_for_a_silent_video_gets_one_without_the_muxer(
        self, cdn, tmp_path
    ) -> None:
        """The answer to that refusal (user ruling 2026-08-20). Nothing is
        being joined -- there is no second stream to join -- so the muxer is
        not involved at all, and a `mux` that fires would mean this took the
        wrong path. The policy layer has already declared the loss as
        `no_audio_track_video_only`."""
        item = _video_item(needs_mux=True)
        item.audio = None

        def refuse_to_mux(*args, **kwargs):
            raise AssertionError("a silent video needs no muxer")

        with cdn.client() as client:
            row = download_item(
                item,
                TransferPlan(
                    output_root=tmp_path,
                    platform="instagram",
                    author="someone",
                    date="2026-08-17",
                    post_id="SHORT",
                    ffmpeg="ffmpeg",
                    allow_silent_video=True,
                ),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
                mux=refuse_to_mux,
            )

        assert row.status == "ok"
        assert row.path is not None and Path(row.path).exists()
        assert Path(row.path).read_bytes() == VIDEO_BYTES, "the video stream, and only it"

    def test_the_opt_in_is_off_unless_the_plan_carries_it(self, cdn, tmp_path) -> None:
        """The regression case for loosening the refusal: `_plan` is every
        other caller in this file, and none of them may start writing silent
        videos because this became possible."""
        assert _plan(tmp_path, ffmpeg="ffmpeg").allow_silent_video is False

    def test_a_portrait_rendition_is_named_by_the_rung_a_person_would_say(
        self, cdn, tmp_path
    ) -> None:
        """A 1080x1920 Reel is a 1080p video. Named off `height` it landed as
        `_1920p.mp4`, a rung no menu anywhere offers -- the same reading of
        `max-height` the user ruled out on 2026-08-17, in the other place it
        shows up."""
        variant = Variant(url=f"{CDN}/v.mp4?{SIG}", ext="mp4", width=1080, height=1920)
        item = MediaItem(index=0, kind="video", variants=[variant], chosen=variant)

        with cdn.client() as client:
            row = download_item(
                item,
                _plan(tmp_path),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
            )

        assert row.path is not None
        assert Path(row.path).name.endswith("_1080p.mp4"), row.path

    def test_a_video_only_item_with_no_track_blames_the_manifest_not_ffmpeg(
        self, cdn, tmp_path
    ) -> None:
        """The other way `chosen` comes back None, and it is reachable now
        that an audio row can no longer be the survivor (policy `_renditions`).
        ffmpeg is present here and installing it again would change nothing --
        the sound was never in the manifest."""
        item = _video_item(needs_mux=True)
        item.audio = None
        item.chosen = None

        with cdn.client() as client:
            row = download_item(
                item,
                _plan(tmp_path, ffmpeg="ffmpeg"),
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
            )

        assert row.status == "failed"
        assert "no audio track" in (row.error_detail or "")
        assert "ffmpeg" not in (row.error_detail or "")

    def test_a_cancel_inside_a_transfer_stops_the_whole_run(self, cdn, tmp_path) -> None:
        """Distinct from cancelling between items: this one unwinds out of
        `download_item` while bytes are moving."""
        cdn.assets["/big.jpg"] = b"J" * 40000
        manifest = _manifest([_image_item(index, "/big.jpg") for index in range(2)])
        calls = {"n": 0}

        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                cancel=lambda: (calls.update(n=calls["n"] + 1), calls["n"] > 1)[1],
                now=lambda: NOW,
            )

        assert result.stop_reason == "user_cancelled"
        assert [row.status for row in result.items] == ["skipped", "skipped"]

    def test_the_info_file_repeats_a_degradation_where_a_person_will_see_it(
        self, cdn, tmp_path
    ) -> None:
        """A `degradedReason` only in JSON is a degradation nobody reads."""
        cdn.assets["/good.jpg"] = b"J" * 40
        manifest = _manifest([_image_item(0, "/good.jpg")])
        manifest.degraded = True
        manifest.degraded_reason = "ffmpeg_missing_progressive_only: 1080p withheld"

        with cdn.client() as client:
            result = download_manifest(
                manifest,
                output_root=tmp_path,
                budget=budget_block(),
                client=client,
                now=lambda: NOW,
            )

        info = (Path(str(result.items[0].path)).parent / "_info.txt").read_text(encoding="utf-8")
        assert "ffmpeg_missing_progressive_only" in info

    def test_the_engine_opens_its_own_client_when_none_is_supplied(
        self, tmp_path, monkeypatch
    ) -> None:
        closed: list[bool] = []
        real_build = None

        from mfp import download as module

        real_build = module.build_client

        def tracked_build():
            client = httpx.Client(
                transport=httpx.MockTransport(lambda r: httpx.Response(404, text="x"))
            )
            original_close = client.close

            def close() -> None:
                closed.append(True)
                original_close()

            client.close = close  # type: ignore[method-assign]
            return client

        monkeypatch.setattr(module, "build_client", tracked_build)
        download_manifest(
            _manifest([_image_item(0, "/missing.jpg")]),
            output_root=tmp_path,
            budget=budget_block(),
            now=lambda: NOW,
        )
        assert closed == [True]
        assert real_build is not None

    def test_the_default_client_does_not_announce_itself_as_a_python_script(self) -> None:
        """A `python-httpx/x.y` User-Agent on every transfer is a free
        identifying signal; the standing instruction is to keep bot
        protection real (D-33)."""
        from mfp.download import build_client

        with build_client() as client:
            agent = client.headers["user-agent"]
        assert "httpx" not in agent.lower()
        assert "Chrome/" in agent

    def test_a_retry_after_a_failed_mux_does_not_refetch_the_streams(
        self, cdn, tmp_path
    ) -> None:
        """The other half of the first live failure: the mux died with both
        streams already on disk. Re-transferring ten megabytes to redo a
        two-second stream copy is work nobody asked for."""
        attempts = {"n": 0}

        def flaky_mux(video: Path, audio: Path, destination: Path, *, ffmpeg: str) -> None:
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise MediaTransferFailedError("ffmpeg fell over")
            destination.write_bytes(video.read_bytes() + audio.read_bytes())

        def run():
            with cdn.client() as client:
                return download_item(
                    _video_item(needs_mux=True),
                    _plan(tmp_path, ffmpeg="ffmpeg"),
                    client=client,
                    post_url="https://ig/p/X/",
                    now=NOW,
                    mux=flaky_mux,
                )

        assert run().status == "failed"
        transfers_after_first = [path for path, _ in cdn.requests]
        cdn.requests.clear()

        assert run().status == "ok"

        # The second attempt re-probes both totals but transfers neither.
        assert all(header == "bytes=0-0" for _, header in cdn.requests), cdn.requests
        assert transfers_after_first.count("/v.mp4") == 2  # one probe, one transfer

    def test_a_stale_intermediate_of_the_wrong_size_is_transferred_again(
        self, cdn, tmp_path
    ) -> None:
        """Reuse is allowed only because a `.v` is verified-complete by
        construction. A file that is not the right length is not that."""
        item = _video_item(needs_mux=True)
        destination = _plan(tmp_path).output_root
        with cdn.client() as client:
            plan = _plan(tmp_path, ffmpeg="ffmpeg")
            # Pre-place a truncated intermediate where the video stream goes.
            from mfp.download import _destination_for

            target = _destination_for(item, item.chosen, plan)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.with_name(target.name + ".v").write_bytes(b"V" * 12)

            row = download_item(
                item,
                plan,
                client=client,
                post_url="https://ig/p/X/",
                now=NOW,
                mux=lambda v, a, d, *, ffmpeg: d.write_bytes(v.read_bytes() + a.read_bytes()),
            )

        assert row.status == "ok"
        assert Path(str(row.path)).read_bytes() == VIDEO_BYTES + AUDIO_BYTES
        assert destination.exists()

    def test_a_malformed_range_in_select_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="unparseable range"):
            selected_indices("1-x", range(5))

    def test_empty_pieces_in_select_are_tolerated(self) -> None:
        assert selected_indices("0,,2", range(3)) == {0, 2}


# --- O-11: a refusal is not a broken link -----------------------------------


class _Refused:
    """The shape `_raise_for_transfer_status` reads, and nothing more."""

    def __init__(self, status: int) -> None:
        self.status_code = status
        self.headers: dict[str, str] = {}


def test_a_403_from_the_video_cdn_is_reported_as_a_platform_refusal() -> None:
    """Measured 2026-08-18: YouTube hands over a full format list and then
    refuses every transfer, including through yt-dlp itself. Calling that
    `media_transfer_failed` sent the reader to check their own network for a
    fault that is not there, and the row offered a retry that cannot work.
    """
    with pytest.raises(PlatformTransferBlocked) as caught:
        download._raise_for_transfer_status(
            _Refused(403), "https://rr1---sn-3cu-u2x6.googlevideo.com/videoplayback?x=1"
        )
    assert "not retryable" in str(caught.value)


def test_a_403_from_anywhere_else_keeps_the_old_reading() -> None:
    """The calibration. fbcdn's 403 really can be an entity-mangled
    signature (TRAP-4), and collapsing the two would trade one wrong
    diagnosis for another."""
    with pytest.raises(MediaTransferFailedError) as caught:
        download._raise_for_transfer_status(
            _Refused(403), "https://scontent.cdninstagram.com/v/t51/x.jpg"
        )
    assert "TRAP-4" in str(caught.value)


def test_the_host_test_matches_on_the_domain_not_the_query() -> None:
    """A URL can mention googlevideo.com anywhere; only the host decides."""
    assert download._blocks_transfers("https://a.googlevideo.com/videoplayback")
    assert not download._blocks_transfers("https://evil.test/?to=x.googlevideo.com")
    assert not download._blocks_transfers("https://notgooglevideo.com/x")


# --- headers the source said the URL needs -----------------------------------
#
# A CDN that refuses without them answers 403, which is indistinguishable
# from an expired signature -- so a header silently dropped between the
# manifest and the wire fails in the most misleading way available. These
# tests assert what actually reached the request, not what was passed in.


class _HeaderSpy:
    """A CDN that records every request it is asked to serve."""

    def __init__(self) -> None:
        self.seen: list[httpx.Headers] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request.headers)
        body = b"x" * 512
        if request.headers.get("range") == "bytes=0-0":
            return httpx.Response(
                206, content=body[:1], headers={"content-range": f"bytes 0-0/{len(body)}"}
            )
        return httpx.Response(200, content=body)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handler))


def test_a_variants_referer_reaches_the_wire(tmp_path: Path) -> None:
    spy = _HeaderSpy()
    with spy.client() as client:
        download.transfer_stream(
            "https://upos-sz-mirrorcosov.bilivideo.test/x.m4s",
            tmp_path / "out.m4s",
            client=client,
            headers={"Referer": "https://www.bilibili.com/video/BV1x/"},
        )

    assert spy.seen, "the transfer made no request at all"
    assert spy.seen[0].get("referer") == "https://www.bilibili.com/video/BV1x/"


def test_the_size_probe_carries_them_too(tmp_path: Path) -> None:
    """The probe runs BEFORE a muxed transfer specifically so a 403 on the
    audio track surfaces early. Without the headers it would 403 for the
    wrong reason and blame the wrong thing."""
    spy = _HeaderSpy()
    with spy.client() as client:
        download.probe_total_bytes(
            "https://upos-sz-mirrorcosov.bilivideo.test/a.m4s",
            client=client,
            headers={"Referer": "https://www.bilibili.com/video/BV1x/"},
        )

    assert spy.seen[0].get("referer") == "https://www.bilibili.com/video/BV1x/"
    assert spy.seen[0].get("range") == "bytes=0-0", "the probe's own Range must survive"


def test_a_source_header_cannot_override_the_transfers_range(tmp_path: Path) -> None:
    """The Range is the transfer's. A source able to narrow it could turn a
    resume into a truncated file whose header still parses."""
    spy = _HeaderSpy()
    destination = tmp_path / "out.m4s"
    part = destination.with_name(destination.name + ".part")
    part.write_bytes(b"x" * 128)
    download._write_sidecar(part, url="https://cdn.test/x.m4s", expected_total=512)

    with spy.client() as client:
        download.transfer_stream(
            "https://cdn.test/x.m4s",
            destination,
            client=client,
            expected_total=512,
            headers={"Range": "bytes=0-1023", "Referer": "https://ok.test/"},
        )

    assert spy.seen[0].get("range", "").startswith(
        "bytes=128-"
    ), "the source's Range won"
    assert spy.seen[0].get("referer") == "https://ok.test/"


def test_a_sidecar_lands_beside_the_media_under_the_same_stem(tmp_path: Path) -> None:
    spy = _HeaderSpy()
    destination = tmp_path / "BV1x_00_480p.mp4"
    destination.write_bytes(b"video")
    item = MediaItem(
        index=0,
        kind="video",
        sidecars=[
            SidecarAsset(kind="danmaku", url="https://comment.bilibili.test/1.xml", ext="xml")
        ],
    )

    with spy.client() as client:
        download._save_sidecars(item, destination, client=client)

    assert (tmp_path / "BV1x_00_480p.danmaku.xml").exists()
    # The media file it belongs to is untouched.
    assert destination.read_bytes() == b"video"


def test_a_sidecar_that_fails_does_not_fail_the_download(tmp_path: Path) -> None:
    """The item already succeeded. Losing the video the user asked for
    because a comments file did not arrive would be a bad trade."""
    destination = tmp_path / "BV1x_00_480p.mp4"
    destination.write_bytes(b"video")
    item = MediaItem(
        index=0,
        kind="video",
        sidecars=[SidecarAsset(kind="danmaku", url="https://dead.test/1.xml", ext="xml")],
    )

    with httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(403, text="no"))
    ) as client:
        download._save_sidecars(item, destination, client=client)  # must not raise

    assert not (tmp_path / "BV1x_00_480p.danmaku.xml").exists()
    assert destination.exists(), "the media survived"


def test_an_item_with_no_sidecars_writes_nothing_extra(tmp_path: Path) -> None:
    spy = _HeaderSpy()
    destination = tmp_path / "v.mp4"
    destination.write_bytes(b"video")

    with spy.client() as client:
        download._save_sidecars(MediaItem(index=0, kind="video"), destination, client=client)

    assert spy.seen == [], "an item with no sidecars made a request anyway"
    assert list(tmp_path.iterdir()) == [destination]


def test_no_headers_is_still_the_ordinary_case(tmp_path: Path) -> None:
    """Every platform measured before Bilibili needs none, so passing None
    must send exactly what it always did."""
    spy = _HeaderSpy()
    with spy.client() as client:
        download.transfer_stream(
            "https://cdn.test/x.mp4", tmp_path / "out.mp4", client=client, headers=None
        )

    assert "referer" not in spy.seen[0]
