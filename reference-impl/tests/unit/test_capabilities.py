"""What the machine can actually acquire, derived from a `doctor` report.

The rule under test is asymmetric on purpose: this module may only block on
a measurement, and every ambiguous state must resolve to "not blocked". A
false block takes a working download away from the user and gives them no
way to argue with it, while a false pass costs one honest error message at
transfer time -- which the transfer layer already produces.
"""

from __future__ import annotations

import pytest

from mfp.capabilities import (
    YTDLP_BELOW_MINIMUM,
    YTDLP_FLOOR_PLATFORMS,
    YTDLP_UNUSABLE,
    blocked_platforms,
)
from mfp.doctor import DoctorCheck, DoctorReport


def _report(**ytdlp) -> DoctorReport:
    defaults = dict(name="yt-dlp", found=True, ok=True, version="2026.08.18", version_status="ok")
    defaults.update(ytdlp)
    checks = [
        DoctorCheck(**defaults),
        DoctorCheck(name="ffmpeg", found=True, ok=True, version="8.0"),
    ]
    return DoctorReport(ok=True, checks=checks, exit_code=0)


def test_a_current_yt_dlp_blocks_nothing() -> None:
    assert blocked_platforms(_report()) == {}


def test_an_old_yt_dlp_blocks_youtube_with_a_reason_code() -> None:
    blocked = blocked_platforms(_report(version="2026.07.04", version_status="below_minimum"))

    assert blocked == {"youtube": YTDLP_BELOW_MINIMUM}


def test_a_missing_yt_dlp_blocks_the_same_platforms() -> None:
    """Absent is strictly worse than old, so it cannot block less."""
    blocked = blocked_platforms(
        _report(found=False, ok=False, version=None, version_status="unknown")
    )

    assert set(blocked) == set(YTDLP_FLOOR_PLATFORMS)
    assert set(blocked.values()) == {YTDLP_UNUSABLE}


def test_only_youtube_is_gated_on_the_yt_dlp_floor() -> None:
    """X and Bilibili go through yt-dlp too and were never affected.

    The 403 came from googlevideo, not from yt-dlp, so widening this set to
    "everything yt-dlp touches" would block platforms measured to work.
    """
    blocked = blocked_platforms(_report(version="2026.07.04", version_status="below_minimum"))

    assert "x" not in blocked
    assert "bilibili" not in blocked
    assert "instagram" not in blocked
    assert "threads" not in blocked
    assert "generic" not in blocked


@pytest.mark.parametrize("status", ["unpinned", "unknown", None])
def test_a_status_that_is_not_a_measurement_blocks_nothing(status: str | None) -> None:
    """`unknown` means our own comparison failed. Refusing the download
    because our parser could not read a version string would punish the
    user for our bug."""
    assert blocked_platforms(_report(version_status=status)) == {}


def test_a_report_with_no_yt_dlp_check_blocks_nothing() -> None:
    """A malformed report is not evidence that anything is broken."""
    report = DoctorReport(
        ok=True, checks=[DoctorCheck(name="ffmpeg", found=True, ok=True)], exit_code=0
    )

    assert blocked_platforms(report) == {}
