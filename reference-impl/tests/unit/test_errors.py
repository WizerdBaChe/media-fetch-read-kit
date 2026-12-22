"""Tests for the PSM §10 error taxonomy: every row's error_code/exit_code
mapping, and the `exit_code_for` lookup helper."""

from __future__ import annotations

import pytest

from mfp import errors

TAXONOMY_TABLE = [
    # Exit 2, inherited from `UsageError`: the argument cannot be used, which
    # is what it always was -- only the SENTENCE the user reads changed
    # (UX walkthrough 2026-09-07, F1). Its parent stays out of TAXONOMY and
    # this row is in it, because `exit_code_for` answering None for a class
    # that plainly declares an exit code is a lookup that lies.
    pytest.param(errors.SourceNotFound, "source_not_found", 2, id="source_not_found"),
    pytest.param(errors.UnsupportedUrlError, "unsupported_url", 3, id="unsupported_url"),
    pytest.param(errors.DependencyMissingError, "dependency_missing", 6, id="dependency_missing"),
    pytest.param(errors.ChromeDefaultProfileError, "chrome_default_profile", 6, id="chrome_default_profile"),
    # Exit 6 beside chrome_default_profile: the machine's configuration must
    # change first (an unparsable NO_PROXY entry, encode/httpx#2659).
    pytest.param(errors.ProxyEnvInvalid, "proxy_env_invalid", 6, id="proxy_env_invalid"),
    pytest.param(errors.CdpTimeoutError, "cdp_timeout", None, id="cdp_timeout"),
    pytest.param(errors.LoginWallError, "login_wall", 4, id="login_wall"),
    pytest.param(errors.RateLimitedError, "rate_limited", 4, id="rate_limited"),
    pytest.param(errors.BudgetExhausted, "budget_exhausted", 7, id="budget_exhausted"),
    pytest.param(errors.UpstreamStructureChange, "upstream_structure_change", 5, id="upstream_structure_change"),
    # Exit 1, and the number is the point. The agent surface tells a reader
    # that exit 5 needs a code fix and that exit 4 must never be loop-retried;
    # a platform that did not answer is neither. 1 is the residual "did not
    # fully succeed, read errorCode for what happened", which is the honest
    # answer and the only one that needs no change to that table (D-155).
    pytest.param(errors.UpstreamUnreachable, "upstream_unreachable", 1, id="upstream_unreachable"),
    # Exit 3, sharing it with unsupported_url on purpose: both mean "nothing
    # here can be fetched, do not retry and do not try a variation". Exit 5
    # would tell an agent to go fix the parser over a tweet that simply has
    # no video (O-10).
    pytest.param(errors.NoMediaInPost, "no_media_in_post", 3, id="no_media_in_post"),
    # Exit 3 for the same reason (P-94): the platform answered with its own
    # "cannot be shown" page. Exit 5 sent a reader to fix a parser that had
    # read the page correctly.
    pytest.param(errors.PostUnavailable, "post_unavailable", 3, id="post_unavailable"),
    pytest.param(errors.MediaTransferFailedError, "media_transfer_failed", 1, id="media_transfer_failed"),
    # Exit 4 with login_wall and rate_limited: all three mean "the platform is
    # refusing, stop". Absent from TAXONOMY between 2026-08-18 and 2026-08-23,
    # which silently downgraded it to exit 1 -- see the round-trip test below.
    pytest.param(errors.PlatformTransferBlocked, "platform_transfer_blocked", 4, id="platform_transfer_blocked"),
    pytest.param(errors.LinkExpired, "link_expired", 1, id="link_expired"),
    pytest.param(errors.PathEscape, "path_escape", 1, id="path_escape"),
    pytest.param(errors.PathTooLong, "path_too_long", 1, id="path_too_long"),
    pytest.param(errors.OutsideStore, "outside_store", 3, id="outside_store"),
    pytest.param(errors.QueueLocked, "queue_locked", 1, id="queue_locked"),
    # The quote-stack / transcript family, which moved into `errors.py` with
    # the 2026-08-30 split of `stack.py`. All exit 3: a clip with nothing to
    # stack in the given window is "nothing here can be used", not a parser
    # break -- the same reading `no_media_in_post` gets, and for the same
    # reason (telling an agent exit 5 sends it hunting a code fix that does
    # not exist). `media_tool_failed` shares it because a tool that RAN and
    # refused this particular work is still "this input, not this build".
    pytest.param(errors.StackError, "nothing_to_stack", 3, id="nothing_to_stack"),
    pytest.param(
        errors.NoSubtitlePixelsInBand,
        "no_subtitle_pixels_in_band",
        3,
        id="no_subtitle_pixels_in_band",
    ),
    pytest.param(errors.MediaToolFailed, "media_tool_failed", 3, id="media_tool_failed"),
    # 2026-12-22: the connection broke at every mirror. Split from
    # `media_transfer_failed` because the next step differs (P-100).
    pytest.param(
        errors.TransferInterrupted, "transfer_interrupted", 1, id="transfer_interrupted"
    ),
]


@pytest.mark.parametrize("exc_class, expected_code, expected_exit", TAXONOMY_TABLE)
def test_taxonomy_class_attributes(exc_class, expected_code, expected_exit) -> None:
    assert exc_class.error_code == expected_code
    assert exc_class.exit_code == expected_exit


@pytest.mark.parametrize("exc_class, expected_code, expected_exit", TAXONOMY_TABLE)
def test_exit_code_for_lookup(exc_class, expected_code, expected_exit) -> None:
    assert errors.exit_code_for(expected_code) == expected_exit


def test_exit_code_for_unknown_code_returns_none() -> None:
    assert errors.exit_code_for("not_a_real_error_code") is None


def test_error_carries_detail_and_serializes_to_dict() -> None:
    exc = errors.PathEscape("resolved path escapes output root: 'x'", extra_field="y")
    d = exc.to_dict()
    assert d["errorCode"] == "path_escape"
    assert d["errorDetail"] == "resolved path escapes output root: 'x'"
    assert d["extra_field"] == "y"


def test_usage_error_maps_to_exit_2() -> None:
    assert errors.UsageError.error_code == "usage_error"
    assert errors.UsageError.exit_code == 2


def test_all_taxonomy_rows_are_registered() -> None:
    assert set(errors.TAXONOMY.keys()) == {p.values[1] for p in TAXONOMY_TABLE}


def test_every_declared_exit_code_survives_the_round_trip() -> None:
    """A class's `exit_code` must be reachable from its wire string.

    The check above compares TAXONOMY against TAXONOMY_TABLE, and both are
    hand-maintained -- so a class missing from BOTH passes. That is exactly
    what happened: `PlatformTransferBlocked` declared exit 4, was in neither
    list, and `pipeline.fetch_exit_code` therefore reported a CDN block as
    exit 1 (partial, retryable) instead of exit 4 (blocked, stop). The one
    code whose purpose is to stop an agent retrying came back as the code
    that invites one.

    This derives its expectation from the CLASSES instead, so it cannot be
    satisfied by updating a mirror. Scope is `mfp/errors.py` deliberately:
    the codes defined in `mfp.transcript` and `mfp.queue` are raised and
    caught as exceptions, and their exit code is read off the instance --
    they never travel as an `errorCode` string through a FetchResult, which
    is the only path `exit_code_for` serves.

    That scope is a PROXY for "travels on the wire", and the 2026-08-30
    split of `stack.py` is what showed it: three classes moved into this
    module without their raising behaviour changing at all, and this test
    duly demanded rows for them. The rows were added rather than the filter
    widened -- a lookup that answers None for a class declaring exit 3 is
    wrong whether or not anybody currently calls it.
    """
    declared = {
        name: cls
        for name, cls in vars(errors).items()
        if isinstance(cls, type)
        and issubclass(cls, errors.MfpError)
        and cls is not errors.MfpError
        and "error_code" in cls.__dict__
        # The one documented exception, and it says so in its own docstring:
        # a bad CLI invocation never reaches the FetchResult stage, so it has
        # no row in the §10 table to look up.
        and cls is not errors.UsageError
    }
    assert len(declared) > 10, "the reflection found nothing -- check the filter"

    lost = {
        name: (cls.exit_code, errors.exit_code_for(cls.error_code))
        for name, cls in declared.items()
        if errors.exit_code_for(cls.error_code) != cls.exit_code
    }
    assert lost == {}, (
        "these classes declare an exit code that exit_code_for cannot return "
        f"(class says, lookup says): {lost}. Add them to errors.TAXONOMY."
    )


def test_raising_and_catching_as_base_class() -> None:
    with pytest.raises(errors.MfpError):
        raise errors.BudgetExhausted("cap reached")
