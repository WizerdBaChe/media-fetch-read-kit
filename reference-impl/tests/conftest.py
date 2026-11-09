"""Test-wide guards.

Both rules here are about the DEVELOPER'S MACHINE leaking into a test run,
which is the one thing a unit suite must never depend on:

- The run log defaults to `%APPDATA%/media-fetch-pipeline/logs`. A suite
  that exercises the CLI would otherwise append to the log a person reads to
  find out what THEY did, and a sweep under test would delete files that
  were never the test's to delete.

- The fetch budget's sliding window is persisted to
  `%APPDATA%/media-fetch-pipeline/budget-state.json`, and any test that
  reaches a default-constructed governor would READ the developer's own
  hour and WRITE its fake clock's timestamps back into it. That was true
  before `shared_governor` existed and merely rare; a process-wide instance
  makes it a leak between tests as well, so both halves are pinned here.
"""

from __future__ import annotations

import pytest

from mfp import budget, logs


@pytest.fixture(autouse=True)
def _log_into_tmp(tmp_path_factory, monkeypatch):
    """Point every test's logging at a throwaway directory.

    `monkeypatch` restores the module global afterwards even if a test sets
    it itself, so a test that wants its own root can still call
    `logs.configure` without leaking it into the next one.
    """
    monkeypatch.setattr(logs, "_ROOT", tmp_path_factory.mktemp("logs"))
    yield


@pytest.fixture(autouse=True)
def _budget_state_is_never_the_developers(tmp_path_factory, monkeypatch):
    """Give each test its own budget state file, and its own governor.

    Two separate leaks, one fixture, because they only look different:
    the FILE is the developer's real sliding hour (a suite that spends it
    would throttle the person running the suite), and the process-wide
    governor is the previous test's sliding hour (a suite that keeps it
    would fail differently depending on what ran first, which is the shape
    `test_error_registry.py` already records for import order).

    `reset_shared_governor` runs on the way out as well as in: a test that
    builds one through `shared_governor` must not hand it to the next.
    """
    state = tmp_path_factory.mktemp("budget") / "budget-state.json"
    monkeypatch.setattr(budget, "default_state_path", lambda: state)
    budget.reset_shared_governor()
    yield
    budget.reset_shared_governor()
