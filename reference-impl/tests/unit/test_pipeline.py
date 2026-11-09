"""Tests for `mfp.pipeline` -- the batching, stopping and exit-code rules
that `cli.py` and the queue worker both depend on (PSM §4.2, M8).

No network, no browser, no ffmpeg: every adapter here is a fake, because
what is under test is the orchestration around adapters rather than any
adapter. The one thing deliberately NOT faked is the error taxonomy --
`fetch_exit_code` reads `exit_code` off the real exception classes, and a
fake taxonomy would let the mapping drift from §4.2 without a test noticing.
"""

from __future__ import annotations

import json

import pytest

from mfp.adapters.base import FetchContext
from mfp.config import AppConfig
from mfp.errors import (
    BudgetExhausted,
    DependencyMissingError,
    LinkExpired,
    LoginWallError,
    MediaTransferFailedError,
    RateLimitedError,
    UnsupportedUrlError,
    UpstreamStructureChange,
    UsageError,
)
from mfp.models import (
    BudgetSnapshot,
    FetchResult,
    FetchResultBudget,
    FetchResultItem,
    Manifest,
    ManifestSource,
    MediaItem,
    Variant,
)
from mfp.pipeline import (
    ProbeBatch,
    ProbeOutcome,
    build_adapter,
    build_context,
    default_adapter_for,
    fetch_exit_code,
    load_manifests,
    platform_of,
    probe_exit_code,
    probe_urls,
    run_fetch,
)

IG_URL = "https://www.instagram.com/p/ABC123/"
IG_URL_2 = "https://www.instagram.com/reel/DEF456/"
YT_URL = "https://www.youtube.com/watch?v=demoVideo01"


# --- fakes -------------------------------------------------------------------


class FakeBudget:
    def __init__(self) -> None:
        self.acquired: list[str] = []
        #: Absent from this fake until 2026-09-03, and its absence was the
        #: accurate part: the fake was written against the surface the
        #: pipeline actually used, and the pipeline never called
        #: `report_block`. Every one of these tests passed on a governor that
        #: could not have been told about a block, which is why none of them
        #: noticed there was nothing to tell it.
        self.blocked: list[str] = []

    def acquire(self, platform: str) -> None:
        self.acquired.append(platform)

    def report_block(self, platform: str) -> None:
        self.blocked.append(platform)

    def snapshot(self, platform: str) -> BudgetSnapshot:
        return BudgetSnapshot(
            platform=platform,
            requests_used_hour=len(self.acquired),
            requests_remaining_hour=120 - len(self.acquired),
            requests_used_run=len(self.acquired),
            requests_remaining_run=40 - len(self.acquired),
        )


def make_manifest(post_id: str, *, platform: str = "instagram", items: int = 1) -> Manifest:
    return Manifest(
        source=ManifestSource(
            platform=platform, url=f"https://host/p/{post_id}/", id=post_id, author="someone"
        ),
        items=[
            MediaItem(
                index=i,
                kind="image",
                variants=[Variant(url=f"https://cdn/{post_id}-{i}.jpg", ext="jpg", width=1080)],
            )
            for i in range(items)
        ],
    )


class FakeAdapter:
    """Scripted probe/fetch. `raises` maps a URL to the error it should raise."""

    name = "fake"

    def __init__(self, *, raises=None, fetch_raises=None, fetch_result=None, items=1) -> None:
        self.raises = raises or {}
        self.fetch_raises = fetch_raises or {}
        self.fetch_result = fetch_result
        self.items = items
        self.probed: list[str] = []
        self.fetched: list[str] = []

    def matches(self, url: str) -> bool:
        return True

    def probe(self, url: str, ctx):
        self.probed.append(url)
        if url in self.raises:
            raise self.raises[url]
        return make_manifest(url.rstrip("/").rsplit("/", 1)[-1], items=self.items)

    def fetch(self, manifest, policy, ctx):
        self.fetched.append(manifest.source.url)
        if manifest.source.url in self.fetch_raises:
            raise self.fetch_raises[manifest.source.url]
        if self.fetch_result is not None:
            return self.fetch_result
        return FetchResult(
            ok=True,
            output_root=str(ctx.output_root),
            items=[
                FetchResultItem(
                    index=item.index,
                    status="ok",
                    path=f"{ctx.output_root}/{manifest.source.id}-{item.index}.jpg",
                    bytes=1024,
                )
                for item in manifest.items
            ],
            budget=FetchResultBudget(
                platform=manifest.source.platform, requests_used=1, requests_remaining=119
            ),
        )


def make_ctx(tmp_path, **kwargs) -> FetchContext:
    return FetchContext(
        budget=FakeBudget(),  # type: ignore[arg-type]
        config=AppConfig(),
        output_root=str(tmp_path / "out"),
        **kwargs,
    )


def ok_outcomes(*post_ids: str, platform: str = "instagram") -> list[ProbeOutcome]:
    return [
        ProbeOutcome(
            url=f"https://host/p/{pid}/",
            platform=platform,
            manifest=make_manifest(pid, platform=platform),
        )
        for pid in post_ids
    ]


# --- platform resolution -----------------------------------------------------


@pytest.mark.parametrize(
    "url,expected",
    [
        (IG_URL, "instagram"),
        ("https://www.threads.com/@a/post/XYZ", "threads"),
        (YT_URL, "youtube"),
        ("https://x.com/user/status/1234567890", "x"),
        ("https://www.bilibili.com/video/BV1xx", "bilibili"),
        ("https://some-random-site.example/watch/9", "generic"),
    ],
)
def test_platform_of_matches_the_paste_box(url: str, expected: str) -> None:
    assert platform_of(url) == expected


def test_a_known_host_with_a_non_post_path_is_not_a_platform() -> None:
    """A profile page must not resolve: handing it to yt-dlp downloads the
    whole account, which is the crawl D-2 forbids."""
    assert platform_of("https://www.instagram.com/someuser/") is None


def test_build_adapter_refuses_a_platform_nothing_serves() -> None:
    with pytest.raises(UnsupportedUrlError):
        build_adapter("myspace", state_dir=None)  # type: ignore[arg-type]


def test_adapters_are_built_once_per_platform(tmp_path) -> None:
    """Eight Instagram URLs is one adapter, not eight."""
    resolve = default_adapter_for(tmp_path)
    assert resolve("youtube") is resolve("youtube")


def test_build_context_defaults_the_output_root_to_config(tmp_path) -> None:
    config = AppConfig(output_root=str(tmp_path / "configured"))
    ctx = build_context(config, governor=FakeBudget())  # type: ignore[arg-type]
    assert ctx.output_root == str(tmp_path / "configured")
    assert build_context(config, governor=FakeBudget(), output_root="D:/elsewhere").output_root == (  # type: ignore[arg-type]
        "D:/elsewhere"
    )


# --- probe batching ----------------------------------------------------------


def test_every_url_is_probed_and_reported(tmp_path) -> None:
    adapter = FakeAdapter()
    batch = probe_urls([IG_URL, IG_URL_2], ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter)

    assert [o.status for o in batch.outcomes] == ["ok", "ok"]
    assert adapter.probed == [IG_URL, IG_URL_2]
    assert batch.stop_reason is None


def test_an_unsupported_url_fails_without_reaching_an_adapter(tmp_path) -> None:
    adapter = FakeAdapter()
    batch = probe_urls(
        ["https://www.instagram.com/someuser/"],
        ctx=make_ctx(tmp_path),
        adapter_for=lambda p: adapter,
    )

    assert batch.outcomes[0].error_code == "unsupported_url"
    assert adapter.probed == []


def test_one_bad_url_does_not_take_the_batch_with_it(tmp_path) -> None:
    adapter = FakeAdapter(raises={IG_URL: UpstreamStructureChange("payload moved")})
    batch = probe_urls(
        [IG_URL, IG_URL_2], ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter
    )

    assert [o.status for o in batch.outcomes] == ["failed", "ok"]
    assert batch.stop_reason is None


@pytest.mark.parametrize(
    "error,reason",
    [
        (BudgetExhausted("hour spent"), "budget_exhausted"),
        (RateLimitedError("429"), "blocked"),
        (LoginWallError("login wall"), "blocked"),
    ],
)
def test_a_repeating_failure_stops_the_batch(tmp_path, error, reason) -> None:
    """Continuing would spend a cooldown on URLs that cannot succeed --
    the opposite of what the governor exists for."""
    adapter = FakeAdapter(raises={IG_URL: error})
    ctx = make_ctx(tmp_path)
    batch = probe_urls([IG_URL, IG_URL_2], ctx=ctx, adapter_for=lambda p: adapter)

    assert batch.stop_reason == reason
    assert [o.status for o in batch.outcomes] == ["failed", "skipped"]
    assert adapter.probed == [IG_URL], "the second URL must not have been attempted"
    assert reason in (batch.outcomes[1].error_detail or "")

    # The half of that sentence the suite never checked. Stopping the batch
    # protects the NEXT URL in this run; the cooldown protects the next run,
    # and until 2026-09-03 nothing started one -- so a user who was blocked
    # and pressed 重試 was let straight back through at the ordinary pace.
    expected = ["instagram"] if reason == "blocked" else []
    assert ctx.budget.blocked == expected  # type: ignore[attr-defined]


def test_running_out_of_budget_is_not_reported_as_a_block(tmp_path) -> None:
    """The negative control for the assertion above, and the one that keeps
    it from being satisfied by a `report_block` on every stop.

    `budget_exhausted` is OUR cap, not the platform's refusal. Reporting it
    as a block would start a cooldown for something the platform never did,
    and the cooldown outlives the process -- so a run that merely reached its
    own hourly limit would come back to a penalty it did not earn.
    """
    adapter = FakeAdapter(raises={IG_URL: BudgetExhausted("hour spent")})
    ctx = make_ctx(tmp_path)
    probe_urls([IG_URL, IG_URL_2], ctx=ctx, adapter_for=lambda p: adapter)

    assert ctx.budget.blocked == []  # type: ignore[attr-defined]


def test_force_platform_overrides_detection(tmp_path) -> None:
    """`--platform` exists precisely for a URL shape this build does not
    recognise, so it has to win over `platform_of` returning None."""
    adapter = FakeAdapter()
    seen: list[str] = []

    def adapter_for(platform: str):
        seen.append(platform)
        return adapter

    batch = probe_urls(
        ["https://www.instagram.com/someuser/"],
        ctx=make_ctx(tmp_path),
        adapter_for=adapter_for,
        force_platform="instagram",
    )

    assert seen == ["instagram"]
    assert batch.outcomes[0].status == "ok"


def test_probe_payload_is_the_same_shape_for_one_url_and_many(tmp_path) -> None:
    adapter = FakeAdapter()
    one = probe_urls([IG_URL], ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter)
    many = probe_urls(
        [IG_URL, IG_URL_2], ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter
    )

    assert set(one.to_payload()) == set(many.to_payload())
    assert len(one.to_payload()["results"]) == 1
    payload = json.loads(json.dumps(many.to_payload()))  # must be JSON-serialisable
    assert payload["results"][0]["manifest"]["schemaVersion"] == 1


# --- --manifest --------------------------------------------------------------


def test_load_manifests_reads_the_file_written_beside_the_media(tmp_path) -> None:
    """`manifest.json` is a bare Manifest, and it is the file §4.1 names as
    what makes a re-fetch at another quality possible."""
    path = tmp_path / "manifest.json"
    path.write_text(make_manifest("ABC").model_dump_json(by_alias=True), encoding="utf-8")

    manifests = load_manifests(path)

    assert len(manifests) == 1 and manifests[0].source.id == "ABC"


def test_load_manifests_reads_a_redirected_probe(tmp_path) -> None:
    """The other file a user plausibly has: `mfp probe --json > out.json`."""
    batch = ProbeBatch(outcomes=ok_outcomes("ABC", "DEF"))
    path = tmp_path / "probe.json"
    path.write_text(json.dumps(batch.to_payload()), encoding="utf-8")

    assert [m.source.id for m in load_manifests(path)] == ["ABC", "DEF"]


def test_load_manifests_reads_a_bare_list(tmp_path) -> None:
    path = tmp_path / "list.json"
    path.write_text(
        json.dumps([json.loads(make_manifest("ABC").model_dump_json(by_alias=True))]),
        encoding="utf-8",
    )
    assert [m.source.id for m in load_manifests(path)] == ["ABC"]


@pytest.mark.parametrize(
    "content",
    ["{not json", json.dumps({"results": []}), json.dumps({"schemaVersion": 1, "items": []})],
    ids=["unparseable", "no-manifests", "wrong-shape"],
)
def test_an_unusable_manifest_file_is_a_usage_error(tmp_path, content: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(UsageError):
        load_manifests(path)


def test_a_missing_manifest_file_is_a_usage_error(tmp_path) -> None:
    with pytest.raises(UsageError):
        load_manifests(tmp_path / "nope.json")


# --- fetch batching ----------------------------------------------------------


def test_a_single_post_result_still_matches_the_psm_shape(tmp_path) -> None:
    """§4.4 field for field: the batch additions must not change what a
    one-URL fetch looks like to a consumer written against the spec."""
    result = run_fetch(
        ok_outcomes("ABC"), "best", ctx=make_ctx(tmp_path), adapter_for=lambda p: FakeAdapter()
    )

    payload = json.loads(result.model_dump_json(by_alias=True))
    for key in ("schemaVersion", "ok", "outputRoot", "items", "budget", "stopReason"):
        assert key in payload
    assert payload["ok"] is True
    assert payload["budgets"] is None, "one platform means no second budget block"


def test_items_of_a_batch_carry_the_post_they_came_from(tmp_path) -> None:
    """Two posts both have an item 0; without postId the rows cannot be told
    apart, and the identifying key is (postId, index)."""
    result = run_fetch(
        ok_outcomes("ABC", "DEF"),
        "best",
        ctx=make_ctx(tmp_path),
        adapter_for=lambda p: FakeAdapter(),
    )

    assert {row.post_id for row in result.items} == {"ABC", "DEF"}
    assert [p.ok for p in result.posts] == [True, True]
    assert result.ok is True


def test_a_post_that_never_probed_still_gets_a_row(tmp_path) -> None:
    """Reporting a failure by absence is what a silent failure looks like."""
    outcomes = ok_outcomes("ABC") + [
        ProbeOutcome(
            url="https://host/p/BAD/",
            status="failed",
            platform="instagram",
            error_code="upstream_structure_change",
            error_detail="payload moved",
        )
    ]

    result = run_fetch(
        outcomes, "best", ctx=make_ctx(tmp_path), adapter_for=lambda p: FakeAdapter()
    )

    assert len(result.posts) == 2
    failed = result.posts[1]
    assert failed.ok is False and failed.error_code == "upstream_structure_change"
    assert result.ok is False


def test_a_fetch_failure_is_recorded_against_its_post(tmp_path) -> None:
    adapter = FakeAdapter(fetch_raises={"https://host/p/DEF/": LinkExpired("signature dead")})
    result = run_fetch(
        ok_outcomes("ABC", "DEF"), "best", ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter
    )

    assert [p.ok for p in result.posts] == [True, False]
    assert result.posts[1].error_code == "link_expired"


def test_a_stop_during_probing_prevents_any_further_transfer(tmp_path) -> None:
    """The budget ran out mid-probe. Transferring the posts that got in
    first and staying silent about the rest is the failure this prevents."""
    adapter = FakeAdapter()
    result = run_fetch(
        ok_outcomes("ABC", "DEF"),
        "best",
        ctx=make_ctx(tmp_path),
        adapter_for=lambda p: adapter,
        stop_reason="budget_exhausted",
    )

    assert adapter.fetched == []
    assert result.stop_reason == "budget_exhausted"
    assert all(not p.ok for p in result.posts)
    assert "budget_exhausted" in (result.posts[0].error_detail or "")


def test_a_stop_raised_mid_batch_halts_the_rest(tmp_path) -> None:
    adapter = FakeAdapter(fetch_raises={"https://host/p/ABC/": RateLimitedError("429")})
    ctx = make_ctx(tmp_path)
    result = run_fetch(
        ok_outcomes("ABC", "DEF"), "best", ctx=ctx, adapter_for=lambda p: adapter
    )

    assert result.stop_reason == "blocked"
    assert adapter.fetched == ["https://host/p/ABC/"]
    # Both catch sites report, not just the probe one: a CDN 429 during the
    # transfer is the same platform saying the same no.
    assert ctx.budget.blocked == ["instagram"]  # type: ignore[attr-defined]


def test_a_multi_platform_batch_reports_every_budget(tmp_path) -> None:
    """§4.4 has one budget block and a batch can span platforms. Reporting
    one and dropping the other would answer "how much is left" wrongly for
    whichever platform lost the coin toss."""
    outcomes = ok_outcomes("ABC") + ok_outcomes("VID", platform="youtube")
    result = run_fetch(
        outcomes, "best", ctx=make_ctx(tmp_path), adapter_for=lambda p: FakeAdapter()
    )

    assert result.budgets is not None
    assert {b.platform for b in result.budgets} == {"instagram", "youtube"}
    assert result.budget is result.budgets[0]


def test_a_run_where_everything_failed_still_reports_a_budget(tmp_path) -> None:
    outcomes = [
        ProbeOutcome(
            url=IG_URL,
            status="failed",
            platform="instagram",
            error_code="login_wall",
            error_detail="wall",
        )
    ]
    result = run_fetch(
        outcomes, "best", ctx=make_ctx(tmp_path), adapter_for=lambda p: FakeAdapter()
    )

    assert result.budget.platform == "instagram"
    assert result.ok is False


def test_a_stop_reason_from_the_engine_reaches_the_batch(tmp_path) -> None:
    cancelled = FetchResult(
        ok=False,
        output_root="out",
        items=[FetchResultItem(index=0, status="skipped")],
        budget=FetchResultBudget(platform="instagram", requests_used=1, requests_remaining=1),
        stop_reason="user_cancelled",
    )
    result = run_fetch(
        ok_outcomes("ABC"),
        "best",
        ctx=make_ctx(tmp_path),
        adapter_for=lambda p: FakeAdapter(fetch_result=cancelled),
    )

    assert result.stop_reason == "user_cancelled"
    assert result.ok is False


# --- dry run -----------------------------------------------------------------


def test_dry_run_plans_paths_without_transferring(tmp_path) -> None:
    adapter = FakeAdapter()
    result = run_fetch(
        ok_outcomes("ABC"),
        "best",
        ctx=make_ctx(tmp_path),
        adapter_for=lambda p: adapter,
        dry_run=True,
    )

    assert adapter.fetched == [], "a dry run must not reach the adapter's fetch"
    assert result.dry_run is True
    assert all(row.status == "skipped" for row in result.items)
    assert result.items[0].path and result.items[0].path.endswith(".jpg")
    assert not (tmp_path / "out").exists(), "and must not create the output tree"


def test_dry_run_honours_select(tmp_path) -> None:
    result = run_fetch(
        ok_outcomes("ABC"),
        "best",
        ctx=make_ctx(tmp_path, select={1}),
        adapter_for=lambda p: FakeAdapter(),
        dry_run=True,
    )
    # The fake manifest has one item (index 0), so selecting index 1 leaves
    # nothing planned -- the row is still reported, without a path.
    assert result.items[0].path is None


# --- exit codes (§4.2) -------------------------------------------------------


def _result_with(*errors: str, stop=None) -> FetchResult:
    return FetchResult(
        ok=not errors and stop is None,
        output_root="out",
        items=[
            FetchResultItem(index=i, status="failed", error_code=code)
            for i, code in enumerate(errors)
        ],
        budget=FetchResultBudget(platform="instagram", requests_used=0, requests_remaining=120),
        stop_reason=stop,
        posts=[],
    )


@pytest.mark.parametrize(
    "codes,expected",
    [
        ((), 0),
        (("media_transfer_failed",), 1),
        (("unsupported_url",), 3),
        (("login_wall",), 4),
        (("rate_limited",), 4),
        # Regression: this row was missing, and so was the class's entry in
        # errors.TAXONOMY, so `exit_code_for` returned None and this table's
        # own rule (`or 1`) reported a CDN block as exit 1 -- partial and
        # retryable -- for the one code that exists to say "stop". The table
        # was the gate that should have caught it; it simply was never asked.
        (("platform_transfer_blocked",), 4),
        (("upstream_structure_change",), 5),
        (("dependency_missing",), 6),
        (("budget_exhausted",), 7),
        (("link_expired", "path_too_long"), 1),
        (("unsupported_url", "dependency_missing"), 1),
    ],
    ids=[
        "clean",
        "transfer-failed",
        "unsupported",
        "login-wall",
        "rate-limited",
        "transfer-blocked",
        "structure",
        "dependency",
        "budget",
        "same-exit-different-codes",
        "mixed",
    ],
)
def test_exit_code_table(codes, expected: int) -> None:
    assert fetch_exit_code(_result_with(*codes)) == expected


@pytest.mark.parametrize(
    "stop,expected",
    [("budget_exhausted", 7), ("blocked", 4), ("user_cancelled", 1)],
)
def test_a_stop_reason_outranks_the_item_rows(stop, expected: int) -> None:
    """"The budget ran out" is what the caller has to act on, and it is true
    of the run rather than of any one item."""
    assert fetch_exit_code(_result_with("media_transfer_failed", stop=stop)) == expected


def test_a_failed_post_with_no_items_still_sets_the_exit_code(tmp_path) -> None:
    result = run_fetch(
        [
            ProbeOutcome(
                url=IG_URL,
                status="failed",
                error_code="dependency_missing",
                error_detail="no yt-dlp",
            )
        ],
        "best",
        ctx=make_ctx(tmp_path),
        adapter_for=lambda p: FakeAdapter(),
    )
    assert fetch_exit_code(result) == 6


@pytest.mark.parametrize(
    "error,expected",
    [
        (None, 0),
        (UnsupportedUrlError("no"), 3),
        (DependencyMissingError("no chrome"), 6),
        (UpstreamStructureChange("moved"), 5),
        (MediaTransferFailedError("truncated"), 1),
    ],
)
def test_probe_exit_codes(tmp_path, error, expected: int) -> None:
    adapter = FakeAdapter(raises={IG_URL: error} if error else None)
    batch = probe_urls([IG_URL], ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter)
    assert probe_exit_code(batch) == expected


def test_a_stopped_probe_batch_reports_the_stop(tmp_path) -> None:
    adapter = FakeAdapter(raises={IG_URL: BudgetExhausted("spent")})
    batch = probe_urls(
        [IG_URL, IG_URL_2], ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter
    )
    assert probe_exit_code(batch) == 7


def test_mixed_probe_failures_are_partial(tmp_path) -> None:
    adapter = FakeAdapter(
        raises={IG_URL: UpstreamStructureChange("moved"), IG_URL_2: DependencyMissingError("no")}
    )
    batch = probe_urls(
        [IG_URL, IG_URL_2], ctx=make_ctx(tmp_path), adapter_for=lambda p: adapter
    )
    assert probe_exit_code(batch) == 1


def test_the_registry_builds_the_real_adapters(tmp_path) -> None:
    """Construction only -- no browser is launched. The value is that the
    registry and the adapters' constructors have not drifted apart, which a
    fake `adapter_for` can never catch."""
    from mfp.adapters.instagram.adapter import InstagramAdapter
    from mfp.adapters.ytdlp import YtDlpAdapter

    assert isinstance(build_adapter("instagram", state_dir=tmp_path), InstagramAdapter)
    assert isinstance(build_adapter("threads", state_dir=tmp_path), InstagramAdapter)
    assert isinstance(build_adapter("youtube", state_dir=tmp_path), YtDlpAdapter)
    assert isinstance(build_adapter("generic", state_dir=tmp_path), YtDlpAdapter)


def test_a_dry_run_reports_an_unresolvable_path_instead_of_raising(tmp_path) -> None:
    """Learning that a path is too long BEFORE the download rather than
    during it is the whole value of a dry run, so this branch must report
    rather than propagate."""
    manifest = make_manifest("ABC")
    manifest.source.author = "a" * 300

    outcome = ProbeOutcome(url=manifest.source.url, platform="instagram", manifest=manifest)
    result = run_fetch(
        [outcome],
        "best",
        ctx=make_ctx(tmp_path / ("d" * 120)),
        adapter_for=lambda p: FakeAdapter(),
        dry_run=True,
    )

    assert result.items == []
    assert result.posts[0].ok is False
    assert result.posts[0].error_code == "path_too_long"
