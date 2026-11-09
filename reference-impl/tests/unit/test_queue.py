"""Tests for `mfp.queue` (PSM Batch 2 GUI §4.2, §13).

Every invariant INV-1, INV-4, INV-5, INV-6, INV-8 has at least one test that
names it, plus exhaustive coverage of the legal-transition whitelist and its
complement (every illegal edge is rejected).
"""

from __future__ import annotations

import itertools
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mfp.inputs import ParsedItem
from mfp.queue import (
    LEGAL_TRANSITIONS,
    TERMINAL_STATES,
    IllegalTransition,
    QueueFile,
    Task,
    TaskNotFound,
    TaskQueue,
)

ALL_STATES = sorted(LEGAL_TRANSITIONS)
T0 = 1_754_000_000.0  # fixed epoch so every timestamp assertion is stable


class FakeClock:
    def __init__(self, start: float = T0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def counter_ids():
    counter = itertools.count(1)
    return lambda: f"task-{next(counter):03d}"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def queue(tmp_path, clock) -> TaskQueue:
    return TaskQueue(tmp_path / "queue.json", clock=clock, new_id=counter_ids())


def item(post_id: str = "ABC", platform: str = "instagram", hint: int | None = None) -> ParsedItem:
    return ParsedItem(
        platform=platform,
        post_id=post_id,
        canonical_url=f"https://www.instagram.com/p/{post_id}/",
        source_url=f"https://www.instagram.com/p/{post_id}/?igsh=xx",
        hint_index=hint,
    )


def drive(queue: TaskQueue, task_id: str, *states: str) -> None:
    for state in states:
        queue.transition(task_id, state)


# --- add / identity (INV-1) --------------------------------------------------


def test_add_creates_a_parsed_task(queue) -> None:
    task = queue.add(item())
    assert task.state == "PARSED"
    assert task.identity == ("instagram", "ABC")
    assert task.selected is True
    assert task.policy is None and task.policy_pinned is False


def test_inv1_adding_the_same_identity_merges_instead_of_doubling(queue) -> None:
    first = queue.add(item())
    second = queue.add(item())
    assert first.id == second.id
    assert len(queue.list()) == 1


def test_inv1_merge_updates_hint_and_source_but_not_state(queue) -> None:
    task = queue.add(item(hint=None))
    drive(queue, task.id, "PROBING", "READY")
    merged = queue.add(item(hint=5))
    assert merged.hint_index == 5
    assert merged.source_url.endswith("igsh=xx")
    assert merged.state == "READY"  # never reset by a re-paste


def test_inv1_merge_keeps_existing_hint_when_new_paste_has_none(queue) -> None:
    queue.add(item(hint=3))
    merged = queue.add(item(hint=None))
    assert merged.hint_index == 3


def test_same_post_id_on_different_platforms_are_distinct(queue) -> None:
    queue.add(item("ABC", platform="instagram"))
    queue.add(item("ABC", platform="threads"))
    assert len(queue.list()) == 2


def test_add_many_returns_one_task_per_unique_identity(queue) -> None:
    tasks = queue.add_many([item("A"), item("B"), item("A")])
    assert len(tasks) == 3  # one per call...
    assert len({t.id for t in tasks}) == 2  # ...but only two distinct tasks


def test_known_ids_feeds_the_input_deduper(queue) -> None:
    queue.add(item("A"))
    queue.add(item("B", platform="threads"))
    assert queue.known_ids() == {("instagram", "A"), ("threads", "B")}


# --- reads -------------------------------------------------------------------


def test_get_raises_for_unknown_id(queue) -> None:
    with pytest.raises(TaskNotFound):
        queue.get("nope")


def test_list_filters_by_state_and_sorts_by_creation(queue, clock) -> None:
    a = queue.add(item("A"))
    clock.advance(10)
    b = queue.add(item("B"))
    queue.transition(b.id, "PROBING")
    assert [t.id for t in queue.list()] == [a.id, b.id]
    assert [t.id for t in queue.list(state="PROBING")] == [b.id]
    assert queue.list(state="COMPLETED") == []


def test_find_by_identity_returns_none_when_absent(queue) -> None:
    assert queue.find_by_identity("instagram", "missing") is None


# --- state machine -----------------------------------------------------------


@pytest.mark.parametrize(
    "from_state, to_state",
    [(f, t) for f, allowed in LEGAL_TRANSITIONS.items() for t in sorted(allowed)],
)
def test_every_legal_transition_is_accepted(queue, from_state: str, to_state: str) -> None:
    task = queue.add(item())
    task.state = from_state  # place directly; the edge under test is the point
    assert queue.transition(task.id, to_state).state == to_state


@pytest.mark.parametrize(
    "from_state, to_state",
    [
        (f, t)
        for f in ALL_STATES
        for t in ALL_STATES
        if t not in LEGAL_TRANSITIONS[f]
    ],
)
def test_every_illegal_transition_is_rejected(queue, from_state: str, to_state: str) -> None:
    task = queue.add(item())
    task.state = from_state
    with pytest.raises(IllegalTransition):
        queue.transition(task.id, to_state)
    assert queue.get(task.id).state == from_state  # unchanged on rejection


def test_inv5_completed_cannot_go_straight_back_to_downloading(queue) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING", "COMPLETED")
    with pytest.raises(IllegalTransition):
        queue.transition(task.id, "DOWNLOADING")
    # The only sanctioned way out is an explicit retry, which re-probes.
    assert queue.transition(task.id, "PROBING").state == "PROBING"


def test_o5_expired_re_probes_rather_than_asking(queue) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY", "EXPIRED")
    assert queue.transition(task.id, "PROBING").state == "PROBING"


def test_failed_records_error_code_and_clears_it_on_recovery(queue) -> None:
    task = queue.add(item())
    queue.transition(task.id, "PROBING")
    queue.transition(task.id, "FAILED", error_code="upstream_structure_change")
    assert queue.get(task.id).error_code == "upstream_structure_change"
    queue.transition(task.id, "PROBING")
    assert queue.get(task.id).error_code is None


def test_completed_at_is_stamped_once_completed(queue) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING")
    assert queue.get(task.id).completed_at is None
    queue.transition(task.id, "COMPLETED")
    assert queue.get(task.id).completed_at is not None


def test_transition_on_unknown_id_raises(queue) -> None:
    with pytest.raises(TaskNotFound):
        queue.transition("nope", "PROBING")


# --- policy pinning (§7.4) ---------------------------------------------------


def test_setting_a_policy_pins_the_row(queue) -> None:
    task = queue.add(item())
    assert queue.set_policy(task.id, "max-height:720").policy_pinned is True


def test_clearing_a_policy_unpins_the_row(queue) -> None:
    task = queue.add(item())
    queue.set_policy(task.id, "max-height:720")
    reset = queue.set_policy(task.id, None)
    assert reset.policy is None and reset.policy_pinned is False


# --- 一併存字幕, the same three states as policy -------------------------------
#
# Tri-state, so the enumeration is what proves it: inherit / pinned on /
# pinned off, and the one that a plain boolean would lose is 「pinned off」 --
# indistinguishable from 「never asked」 unless the pin is carried separately.


def test_a_new_row_inherits_the_caption_setting(queue) -> None:
    task = queue.add(item())
    assert task.write_subs is None and task.write_subs_pinned is False


@pytest.mark.parametrize("wanted", [True, False])
def test_setting_write_subs_pins_the_row_either_way(queue, wanted: bool) -> None:
    task = queue.add(item())
    updated = queue.set_write_subs(task.id, wanted)
    assert updated.write_subs is wanted and updated.write_subs_pinned is True


def test_clearing_write_subs_hands_the_row_back_to_the_setting(queue) -> None:
    task = queue.add(item())
    queue.set_write_subs(task.id, True)
    reset = queue.set_write_subs(task.id, None)
    assert reset.write_subs is None and reset.write_subs_pinned is False


def test_add_many_leaves_rows_inheriting_when_the_paste_said_nothing(queue) -> None:
    # What every caller written before the field existed gets, including
    # `add_many(items)` from the CLI side.
    tasks = queue.add_many([item("A"), item("B")])
    assert [t.write_subs for t in tasks] == [None, None]
    assert [t.write_subs_pinned for t in tasks] == [False, False]


@pytest.mark.parametrize("wanted", [True, False])
def test_add_many_pins_every_row_of_the_paste_it_was_given(queue, wanted: bool) -> None:
    tasks = queue.add_many([item("A"), item("B")], write_subs=wanted)
    assert [t.write_subs for t in tasks] == [wanted, wanted]
    assert [t.write_subs_pinned for t in tasks] == [True, True]


def test_the_pin_survives_a_save_and_reload(tmp_path, clock) -> None:
    # A pin that evaporates on restart is worse than no pin: the row would
    # quietly rejoin the global setting and nothing would say so.
    path = tmp_path / "queue.json"
    first = TaskQueue(path, clock=clock)
    task = first.add_many([item("A")], write_subs=False)[0]
    first.save()

    reloaded = TaskQueue(path, clock=clock).get(task.id)
    assert reloaded.write_subs is False and reloaded.write_subs_pinned is True


# --- expiry ------------------------------------------------------------------


def _iso_at(clock: FakeClock, offset_seconds: float) -> str:
    return datetime.fromtimestamp(clock.now + offset_seconds, timezone.utc).isoformat()


def test_mark_expired_moves_a_ready_task_past_its_expiry(queue, clock) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY")
    task.expires_at = _iso_at(clock, 60)
    clock.advance(120)
    assert queue.mark_expired_if_due(task.id).state == "EXPIRED"


def test_mark_expired_leaves_a_still_valid_task_alone(queue, clock) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY")
    task.expires_at = _iso_at(clock, 32 * 3600)
    assert queue.mark_expired_if_due(task.id).state == "READY"


def test_mark_expired_applies_to_paused_tasks_too(queue, clock) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING", "PAUSED")
    task.expires_at = _iso_at(clock, -1)
    assert queue.mark_expired_if_due(task.id).state == "EXPIRED"


def test_mark_expired_ignores_states_where_expiry_is_meaningless(queue, clock) -> None:
    task = queue.add(item())
    task.expires_at = _iso_at(clock, -1)
    assert queue.mark_expired_if_due(task.id).state == "PARSED"


def test_mark_expired_ignores_a_task_without_an_expiry(queue) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY")
    assert queue.mark_expired_if_due(task.id).state == "READY"


def test_mark_expired_tolerates_a_malformed_timestamp(queue) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY")
    task.expires_at = "not-a-timestamp"
    assert queue.mark_expired_if_due(task.id).state == "READY"


# --- persistence (INV-4) -----------------------------------------------------


def test_save_and_reload_round_trips(tmp_path, clock) -> None:
    path = tmp_path / "queue.json"
    q1 = TaskQueue(path, clock=clock, new_id=counter_ids())
    task = q1.add(item())
    drive(q1, task.id, "PROBING", "READY")
    q1.save()

    q2 = TaskQueue(path, clock=clock)
    assert [t.post_id for t in q2.list()] == ["ABC"]
    assert q2.list()[0].state == "READY"


def test_an_old_queue_file_with_no_captions_unconfirmed_field_still_loads(
    tmp_path, clock
) -> None:
    """Q2: `captions_unconfirmed` shipped after tasks already existed on
    disk -- a stored file that predates it must load exactly as it did
    before, defaulting the new field rather than refusing to parse."""
    path = tmp_path / "queue.json"
    q1 = TaskQueue(path, clock=clock, new_id=counter_ids())
    q1.add(item())
    q1.save()

    raw = json.loads(path.read_text(encoding="utf-8"))
    for row in raw["tasks"]:
        row.pop("captionsUnconfirmed", None)
    path.write_text(json.dumps(raw), encoding="utf-8")

    q2 = TaskQueue(path, clock=clock)
    [task] = q2.list()
    assert task.captions_unconfirmed is False


def test_inv4_live_states_demote_to_paused_on_load(tmp_path, clock) -> None:
    path = tmp_path / "queue.json"
    q1 = TaskQueue(path, clock=clock, new_id=counter_ids())
    probing = q1.add(item("A"))
    downloading = q1.add(item("B"))
    q1.transition(probing.id, "PROBING")
    drive(q1, downloading.id, "PROBING", "READY", "DOWNLOADING")
    q1.save()

    q2 = TaskQueue(path, clock=clock)
    assert {t.state for t in q2.list()} == {"PAUSED"}


def test_save_is_atomic_and_leaves_no_temp_file(tmp_path, clock) -> None:
    path = tmp_path / "queue.json"
    q = TaskQueue(path, clock=clock, new_id=counter_ids())
    q.add(item())
    q.save()
    assert path.is_file()
    assert not path.with_name(path.name + ".tmp").exists()
    assert QueueFile.model_validate(json.loads(path.read_text(encoding="utf-8")))


def test_save_creates_the_parent_directory(tmp_path, clock) -> None:
    path = tmp_path / "nested" / "deeper" / "queue.json"
    q = TaskQueue(path, clock=clock, new_id=counter_ids())
    q.add(item())
    q.save()
    assert path.is_file()


def test_corrupt_state_file_rebuilds_empty_without_crashing(tmp_path, clock) -> None:
    path = tmp_path / "queue.json"
    path.write_text("{not json at all", encoding="utf-8")
    assert TaskQueue(path, clock=clock).list() == []


def test_schema_violating_state_file_rebuilds_empty(tmp_path, clock) -> None:
    path = tmp_path / "queue.json"
    path.write_text(json.dumps({"schemaVersion": 1, "tasks": [{"nope": 1}]}), encoding="utf-8")
    assert TaskQueue(path, clock=clock).list() == []


def test_missing_state_file_starts_empty(tmp_path, clock) -> None:
    assert TaskQueue(tmp_path / "absent.json", clock=clock).list() == []


def test_a_rebuilt_queue_says_so(tmp_path, clock) -> None:
    """Silence here would mean the user's whole queue vanishes unexplained."""
    path = tmp_path / "queue.json"
    path.write_text("{not json at all", encoding="utf-8")
    assert TaskQueue(path, clock=clock).load_degraded is True


def test_a_healthy_queue_is_not_flagged_as_rebuilt(tmp_path, clock) -> None:
    path = tmp_path / "queue.json"
    queue = TaskQueue(path, clock=clock)
    queue.add(item())
    queue.save()
    assert TaskQueue(path, clock=clock).load_degraded is False


def test_a_missing_file_is_not_a_rebuild(tmp_path, clock) -> None:
    """First run is not a failure and must not raise a warning."""
    assert TaskQueue(tmp_path / "absent.json", clock=clock).load_degraded is False


def test_the_corrupt_file_is_preserved_rather_than_overwritten(tmp_path, clock) -> None:
    """It is the only copy of whatever was in there."""
    path = tmp_path / "queue.json"
    path.write_text("{not json at all", encoding="utf-8")

    queue = TaskQueue(path, clock=clock)
    queue.add(item())
    queue.save()  # would otherwise clobber the original

    preserved = tmp_path / "queue.json.corrupt"
    assert preserved.is_file()
    assert preserved.read_text(encoding="utf-8") == "{not json at all"
    assert path.is_file()  # the new, healthy file


def test_preserving_the_corrupt_file_never_blocks_startup(
    tmp_path, clock, monkeypatch
) -> None:
    """A failed rename must degrade to "queue lost" rather than "app dead"."""
    path = tmp_path / "queue.json"
    path.write_text("{not json at all", encoding="utf-8")

    def _refuse(self, target):  # noqa: ANN001, ARG001
        raise OSError("locked by another process")

    monkeypatch.setattr(Path, "replace", _refuse)

    queue = TaskQueue(path, clock=clock)
    assert queue.list() == []
    assert queue.load_degraded is True


# --- removal (O-6, INV-6, INV-8) ---------------------------------------------


def _completed_task_with_files(queue, tmp_path, post_id: str = "ABC") -> Task:
    task = queue.add(item(post_id))
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING", "COMPLETED")
    out = tmp_path / "out" / post_id
    out.mkdir(parents=True)
    (out / f"{post_id}_00.jpg").write_bytes(b"finished")
    task.output_dir = str(out)
    return task


def test_inv6_removing_a_record_keeps_completed_files(queue, tmp_path) -> None:
    task = _completed_task_with_files(queue, tmp_path)
    out = tmp_path / "out" / "ABC"
    result = queue.remove([task.id])
    assert result.removed == 1
    assert result.output_files_deleted == 0
    assert (out / "ABC_00.jpg").is_file()
    assert queue.list() == []


def test_inv6_delete_files_is_opt_in_and_removes_the_output_dir(queue, tmp_path) -> None:
    task = _completed_task_with_files(queue, tmp_path)
    out = tmp_path / "out" / "ABC"
    result = queue.remove([task.id], delete_files=True)
    assert result.output_files_deleted == 1
    assert not out.exists()


def test_inv6_the_part_file_is_always_deleted(queue, tmp_path) -> None:
    task = queue.add(item())
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING", "PAUSED")
    part = tmp_path / "ABC_00.jpg.part"
    part.write_bytes(b"half")
    task.part_path = str(part)

    result = queue.remove([task.id])  # delete_files NOT passed
    assert result.part_files_deleted == 1
    assert not part.exists()


def test_removal_tolerates_a_part_path_that_no_longer_exists(queue, tmp_path) -> None:
    task = queue.add(item())
    task.part_path = str(tmp_path / "gone.part")
    result = queue.remove([task.id])
    assert result.removed == 1
    assert result.part_files_deleted == 0


def test_removal_tolerates_a_locked_part_file(queue, tmp_path, monkeypatch) -> None:
    task = queue.add(item())
    part = tmp_path / "locked.part"
    part.write_bytes(b"x")
    task.part_path = str(part)

    def boom(self, missing_ok: bool = False) -> None:
        raise OSError("in use by another process")

    monkeypatch.setattr("pathlib.Path.unlink", boom)
    # A locked temp file must not block record removal.
    assert queue.remove([task.id]).removed == 1
    assert queue.list() == []


def test_delete_files_tolerates_a_missing_output_dir(queue, tmp_path) -> None:
    task = queue.add(item())
    task.output_dir = str(tmp_path / "never-created")
    assert queue.remove([task.id], delete_files=True).output_files_deleted == 0


def test_delete_files_tolerates_an_unremovable_output_dir(queue, tmp_path, monkeypatch) -> None:
    task = _completed_task_with_files(queue, tmp_path)

    def boom(self) -> None:
        raise OSError("directory not empty")

    monkeypatch.setattr("pathlib.Path.rmdir", boom)
    assert queue.remove([task.id], delete_files=True).removed == 1


@pytest.mark.parametrize("state", sorted(set(LEGAL_TRANSITIONS) - TERMINAL_STATES))
def test_inv8_removing_a_non_terminal_task_cancels_it_first(queue, state: str) -> None:
    task = queue.add(item())
    task.state = state
    result = queue.remove([task.id])
    assert result.cancelled_in_flight == 1


@pytest.mark.parametrize("state", sorted(TERMINAL_STATES))
def test_removing_a_terminal_task_cancels_nothing(queue, state: str) -> None:
    task = queue.add(item())
    task.state = state
    assert queue.remove([task.id]).cancelled_in_flight == 0


def test_remove_ignores_unknown_ids(queue) -> None:
    task = queue.add(item())
    assert queue.remove([task.id, "ghost"]).removed == 1


def test_remove_on_an_empty_list_is_a_no_op(queue) -> None:
    queue.add(item())
    assert queue.remove([]).removed == 0
    assert len(queue.list()) == 1


def test_clear_completed_removes_only_completed(queue) -> None:
    done = queue.add(item("A"))
    drive(queue, done.id, "PROBING", "READY", "DOWNLOADING", "COMPLETED")
    pending = queue.add(item("B"))

    result = queue.clear_completed()
    assert result.removed == 1
    assert result.cancelled_in_flight == 0
    assert [t.id for t in queue.list()] == [pending.id]


def test_clear_all_removes_everything_and_reports_cancellations(queue) -> None:
    done = queue.add(item("A"))
    drive(queue, done.id, "PROBING", "READY", "DOWNLOADING", "COMPLETED")
    live = queue.add(item("B"))
    drive(queue, live.id, "PROBING", "READY", "DOWNLOADING")

    result = queue.clear_all()
    assert result.removed == 2
    assert result.cancelled_in_flight == 1  # the GUI must surface this in its confirm
    assert queue.list() == []


def test_clear_all_never_deletes_output_files(queue, tmp_path) -> None:
    _completed_task_with_files(queue, tmp_path)
    queue.clear_all()
    assert (tmp_path / "out" / "ABC" / "ABC_00.jpg").is_file()


# --- sweep (O-6) -------------------------------------------------------------


def _complete_at(queue, clock, post_id: str, days_ago: float):
    task = queue.add(item(post_id))
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING", "COMPLETED")
    stamp = datetime.fromtimestamp(clock.now, timezone.utc) - timedelta(days=days_ago)
    task.completed_at = stamp.isoformat()
    return task


def test_sweep_removes_records_older_than_the_cutoff(queue, clock) -> None:
    old = _complete_at(queue, clock, "OLD", days_ago=4)
    fresh = _complete_at(queue, clock, "NEW", days_ago=1)
    result = queue.sweep(max_age_days=3)
    assert result.removed == 1
    assert [t.id for t in queue.list()] == [fresh.id]
    assert old.id not in {t.id for t in queue.list()}


def test_sweep_never_removes_unfinished_tasks_however_old(queue, clock) -> None:
    task = queue.add(item("A"))
    clock.advance(30 * 86400)
    assert queue.sweep(max_age_days=3).removed == 0
    assert queue.get(task.id).state == "PARSED"


def test_sweep_disabled_by_zero(queue, clock) -> None:
    _complete_at(queue, clock, "OLD", days_ago=999)
    assert queue.sweep(max_age_days=0).removed == 0


def test_sweep_disabled_by_negative(queue, clock) -> None:
    _complete_at(queue, clock, "OLD", days_ago=999)
    assert queue.sweep(max_age_days=-1).removed == 0


def test_sweep_skips_a_completed_task_with_no_timestamp(queue) -> None:
    task = queue.add(item("A"))
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING", "COMPLETED")
    task.completed_at = None
    assert queue.sweep(max_age_days=3).removed == 0


def test_sweep_tolerates_a_malformed_completed_timestamp(queue) -> None:
    task = queue.add(item("A"))
    drive(queue, task.id, "PROBING", "READY", "DOWNLOADING", "COMPLETED")
    task.completed_at = "yesterday-ish"
    assert queue.sweep(max_age_days=3).removed == 0


def test_sweep_never_deletes_output_files(queue, clock, tmp_path) -> None:
    task = _complete_at(queue, clock, "OLD", days_ago=10)
    out = tmp_path / "out" / "OLD"
    out.mkdir(parents=True)
    (out / "OLD_00.jpg").write_bytes(b"keep me")
    task.output_dir = str(out)
    assert queue.sweep(max_age_days=3).output_files_deleted == 0
    assert (out / "OLD_00.jpg").is_file()


# --- wire format -------------------------------------------------------------


def test_task_serializes_camel_case(queue) -> None:
    dumped = queue.add(item(hint=3)).model_dump(by_alias=True)
    assert dumped["postId"] == "ABC"
    assert dumped["hintIndex"] == 3
    assert dumped["canonicalUrl"].endswith("/p/ABC/")
    assert dumped["policyPinned"] is False
    assert dumped["progress"]["bytesDone"] == 0


# --- semantic actions (PSM §4.1, audit A-1) ----------------------------------


def test_every_action_target_is_a_legal_transition() -> None:
    """The whole point of ACTIONS is to hide the state machine from callers.
    If it disagrees with LEGAL_TRANSITIONS the abstraction is a liability."""
    from mfp.queue import ACTIONS

    for action, mapping in ACTIONS.items():
        for from_state, to_state in mapping.items():
            assert to_state in LEGAL_TRANSITIONS[from_state], (
                f"{action}: {from_state} -> {to_state} is not a legal edge"
            )


def test_every_state_offers_at_least_one_action() -> None:
    """PSM §11: no row may be a dead end."""
    from mfp.queue import ACTIONS

    for state in ALL_STATES:
        applicable = [a for a, m in ACTIONS.items() if state in m]
        assert applicable, f"{state} offers no action at all"


@pytest.mark.parametrize(
    "action, from_state, expected",
    [
        ("probe", "PARSED", "PROBING"),
        ("start", "PARSED", "PROBING"),
        ("start", "READY", "DOWNLOADING"),
        ("start", "PAUSED", "DOWNLOADING"),
        ("pause", "DOWNLOADING", "PAUSED"),
        ("cancel", "DOWNLOADING", "CANCELLED"),
        ("retry", "FAILED", "PROBING"),
        ("retry", "COMPLETED", "PROBING"),
    ],
)
def test_action_applies(queue, action: str, from_state: str, expected: str) -> None:
    task = queue.add(item())
    task.state = from_state
    assert queue.apply_action(task.id, action).state == expected


@pytest.mark.parametrize(
    "action, from_state",
    [
        ("pause", "READY"),
        ("pause", "COMPLETED"),
        ("start", "COMPLETED"),
        ("start", "DOWNLOADING"),
        ("cancel", "COMPLETED"),
        ("cancel", "CANCELLED"),
        ("retry", "READY"),
        ("probe", "PROBING"),
    ],
)
def test_action_that_does_not_apply_is_refused(queue, action: str, from_state: str) -> None:
    """Not a silent no-op: a button that reports success without acting is
    worse than an error."""
    task = queue.add(item())
    task.state = from_state
    with pytest.raises(IllegalTransition):
        queue.apply_action(task.id, action)
    assert queue.get(task.id).state == from_state


def test_unknown_action_is_a_usage_error(queue) -> None:
    from mfp.queue import UnknownAction

    task = queue.add(item())
    with pytest.raises(UnknownAction):
        queue.apply_action(task.id, "explode")


def test_bulk_action_skips_what_it_cannot_do_rather_than_failing(queue) -> None:
    ready = queue.add(item("A"))
    ready.state = "READY"
    done = queue.add(item("B"))
    done.state = "COMPLETED"

    changed, skipped = queue.apply_action_many([ready.id, done.id], "start")

    assert [t.id for t in changed] == [ready.id]
    assert skipped == 1
    assert queue.get(done.id).state == "COMPLETED"


def test_bulk_action_on_an_empty_list_is_not_an_error(queue) -> None:
    assert queue.apply_action_many([], "start") == ([], 0)


def test_action_target_reports_without_acting(queue) -> None:
    task = queue.add(item())
    task.state = "READY"
    assert queue.action_target(task.id, "start") == "DOWNLOADING"
    assert queue.get(task.id).state == "READY"  # untouched


class TestRestartRecovery:
    """The one write that does not go through `transition()`.

    `load()` reconstructs tasks rather than moving live ones, so it assigns
    the field directly -- there is no live task to transition yet. That makes
    it a second writer, and the only thing that can keep a second writer
    honest is a rule stated where both writers can be checked against it.
    """

    def test_every_recovery_lands_on_an_edge_the_machine_has(self) -> None:
        """The invariant the direct assignment used to break.

        Until 2026-08-23 `load()` demoted PROBING to PAUSED, and PROBING had
        no PAUSED edge -- so the table claimed a state was unreachable while
        a restart reached it every time.
        """
        from mfp.queue import LEGAL_TRANSITIONS, RESTART_RECOVERY

        illegal = {
            src: dst
            for src, dst in RESTART_RECOVERY.items()
            if dst not in LEGAL_TRANSITIONS.get(src, frozenset())
        }
        assert illegal == {}, (
            f"restart recovery would write edges the machine forbids: {illegal}"
        )

    def test_only_in_flight_states_are_recovered(self) -> None:
        """A terminal or resting task survived the crash intact; rewriting it
        would lose what the user last saw."""
        from mfp.queue import RESTART_RECOVERY

        assert set(RESTART_RECOVERY) == {"PROBING", "DOWNLOADING"}

    def test_an_interrupted_run_comes_back_paused(self, tmp_path) -> None:
        from mfp.queue import TaskQueue

        path = tmp_path / "queue.json"
        first = TaskQueue(path)
        probing = first.add(item("ONE"))
        downloading = first.add(item("TWO"))
        resting = first.add(item("THREE"))
        probing.state, downloading.state, resting.state = (
            "PROBING", "DOWNLOADING", "READY",
        )
        first.save()

        # The process dies here; a new one opens the same file. Loading is
        # what construction does, which is why recovery lives there.
        second = TaskQueue(path)
        assert second.get(probing.id).state == "PAUSED"
        assert second.get(downloading.id).state == "PAUSED"
        assert second.get(resting.id).state == "READY", "a resting task is not touched"
