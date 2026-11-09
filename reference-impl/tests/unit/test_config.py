"""Tests for `mfp.config` load/save and fail-safe rebuild behaviour
(PSM Batch 1 core §4.6, §13)."""

from __future__ import annotations

import json

from mfp.config import AppConfig, BudgetConfig, default_config, load_config, save_config


def test_default_config_matches_psm_4_6_values() -> None:
    cfg = default_config()
    assert cfg.schema_version == 1
    # O-2 ruling 2026-08-12; "D:/Media" was the pre-ruling placeholder.
    assert cfg.output_root == "D:/output/MediaGrabbed"
    assert cfg.policy == "best"
    # Off, like `mfp fetch` without `--write-subs`: a caption track is a
    # second file in the user's folder, so it is asked for rather than
    # arriving by default.
    assert cfg.write_subs is False
    assert cfg.serve.host == "127.0.0.1"
    assert cfg.serve.port == 47821
    assert cfg.chrome.window_position == (-32000, -32000)
    assert cfg.chrome.visible is False
    assert cfg.budget.instagram.max_requests_per_hour == 120
    assert cfg.budget.instagram.max_requests_per_run == 40
    assert cfg.budget.instagram.min_interval_ms == 4000
    assert cfg.budget.instagram.jitter_ms == 2500
    assert cfg.budget.instagram.cooldown_on_block_ms == 1_800_000
    assert cfg.budget.default.max_requests_per_hour == 300
    assert cfg.budget.default.max_requests_per_run == 100
    assert cfg.budget.default.min_interval_ms == 1000
    assert cfg.budget.default.jitter_ms == 500
    assert cfg.budget.default.cooldown_on_block_ms == 300_000


def test_budget_config_for_platform_routes_instagram_and_falls_back_to_default() -> None:
    budget = BudgetConfig()
    assert budget.for_platform("instagram") is budget.instagram
    assert budget.for_platform("bilibili") is budget.bilibili
    assert budget.for_platform("youtube") is budget.default
    assert budget.for_platform("anything-else") is budget.default


def test_for_platform_reads_a_field_and_never_a_method_or_an_internal() -> None:
    """`for_platform` looks the bucket up by attribute name, which is what
    makes declaring the field the whole of adding a bucket. The cost of that
    is a lookup over the class's entire namespace, so the type check is
    load-bearing rather than defensive: `for_platform("for_platform")` and
    `for_platform("model_config")` must both reach `default`."""
    budget = BudgetConfig()
    for hostile in ("for_platform", "model_config", "model_fields", "__class__"):
        assert budget.for_platform(hostile) is budget.default


def test_bilibili_is_paced_slower_than_the_default_bucket() -> None:
    """D-155. Bilibili answers HTTP 412 on request frequency, and it sat in
    the `default` bucket at 1s intervals -- four times faster than Instagram,
    which is throttled for exactly this reason. The assertion is relative on
    purpose: the numbers are a judgement and will be tuned, the ORDER is the
    finding and must not silently invert.
    """
    budget = BudgetConfig()
    assert budget.bilibili.min_interval_ms > budget.default.min_interval_ms
    assert budget.bilibili.max_requests_per_hour < budget.default.max_requests_per_hour


def test_load_config_creates_file_with_defaults_when_missing(tmp_path) -> None:
    path = tmp_path / "config.json"
    assert not path.exists()
    cfg = load_config(path)
    assert path.exists()
    assert cfg == default_config()


def test_save_then_load_round_trips(tmp_path) -> None:
    path = tmp_path / "config.json"
    cfg = default_config()
    cfg.output_root = "E:/Custom"
    cfg.chrome.profile_dir = "E:/Custom/chrome-profile"
    cfg.write_subs = True
    save_config(cfg, path)

    loaded = load_config(path)
    assert loaded.output_root == "E:/Custom"
    assert loaded.chrome.profile_dir == "E:/Custom/chrome-profile"
    # Persisted, not view state: every unpinned queue row reads this at the
    # moment it runs, so a setting that did not survive a restart would
    # silently stop applying to rows that are already queued.
    assert loaded.write_subs is True


def test_load_config_rebuilds_from_defaults_on_invalid_json(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{ not valid json", encoding="utf-8")
    cfg = load_config(path)
    assert cfg == default_config()
    # And it must have overwritten the invalid file with valid JSON.
    json.loads(path.read_text(encoding="utf-8"))


def test_load_config_rebuilds_from_defaults_on_schema_validation_failure(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"schemaVersion": 1, "outputRoot": 12345}), encoding="utf-8")
    cfg = load_config(path)
    assert cfg == default_config()


def test_load_config_rebuilds_from_defaults_on_unknown_schema_version(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"schemaVersion": 99}), encoding="utf-8")
    cfg = load_config(path)
    assert cfg == default_config()


def test_save_config_is_atomic_no_tmp_file_left_behind(tmp_path) -> None:
    path = tmp_path / "config.json"
    save_config(default_config(), path)
    assert path.exists()
    assert not (tmp_path / "config.json.tmp").exists()


def test_load_config_drops_a_retired_key_and_keeps_the_rest(tmp_path) -> None:
    """D2: an old config.json with the retired `asr` block must not fall into
    the rebuild-from-defaults branch -- `AppConfig` forbids extra fields, so
    without the drop this would silently wipe `outputRoot` and every other
    setting the user had.
    """
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({
            "schemaVersion": 1,
            "outputRoot": "E:/Custom",
            "asr": {"model": "large-v3", "device": "cpu"},
        }),
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.output_root == "E:/Custom"
    # Loading a valid (post-drop) file must not write it back -- the file on
    # disk still carries the retired key untouched.
    assert "asr" in json.loads(path.read_text(encoding="utf-8"))


def test_the_retired_key_control_can_see_the_defect(tmp_path, monkeypatch) -> None:
    """The negative control for the test above: with `_RETIRED_KEYS` emptied,
    the same file must fail validation on the unknown `asr` key and rebuild
    from defaults -- proving the surrounding test would have caught a
    regression, rather than passing regardless of what `load_config` does.
    """
    import mfp.config as config_module

    monkeypatch.setattr(config_module, "_RETIRED_KEYS", ())
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({
            "schemaVersion": 1,
            "outputRoot": "E:/Custom",
            "asr": {"model": "large-v3", "device": "cpu"},
        }),
        encoding="utf-8",
    )
    cfg = config_module.load_config(path)
    assert cfg == default_config()
    assert cfg.output_root != "E:/Custom"
