"""Persisted safety data and executor targets cannot escape configured reserves."""

from copy import deepcopy

import pytest
from test_executor import rig
from test_journal import MemoryStore

from custom_components.ecoflow_smart_charge.storage import PersistentSessionStore


@pytest.mark.parametrize(
    "field,value",
    [
        ("charge_targets", {"number.a": 70, "number.unrelated": 55}),
        ("charge_targets", {"number.unrelated": 55}),
        ("charge_targets", {"number.a": True}),
        ("charge_targets", {"number.a": float("nan")}),
        ("charge_targets", {"number.a": 101}),
        ("charge_targets", {"number.a": 2}),
        ("charge_targets", {"number.a": 9}),
        ("charge_targets", []),
        ("pending_targets", {"number.unrelated": 55}),
        ("pending_targets", {"number.a": "70"}),
        ("pending_targets", {"number.a": 9}),
        ("pending_targets", None),
        ("intent_targets", {"number.unrelated": 55}),
        ("intent_targets", {"number.a": float("inf")}),
        ("intent_targets", {"number.a": 9}),
        ("intent_targets", []),
        ("intent_at", {"number.unrelated": "2026-01-04T20:00:00+00:00"}),
        ("intent_at", {"number.a": "2026-01-04T20:00:00"}),
        ("intent_at", {"number.a": "invalid"}),
        ("intent_at", {"number.a": 7}),
        ("intent_at", []),
        ("restore_started_at", "2026-01-04T20:00:00"),
        ("restore_started_at", "invalid"),
        ("restore_started_at", 7),
        ("command_ids", {"number.unrelated": "old-id"}),
        ("command_ids", {"number.a": 7}),
        ("command_ids", []),
        ("readback", {"number.unrelated": {}}),
        ("readback", {"number.a": 70}),
        ("readback", []),
        ("solar_day", "invalid"),
        ("full_marker_day", "invalid"),
        ("session_id", None),
        ("session_id", ""),
    ],
)
async def test_malformed_bookkeeping_blocks_without_overwriting_disk(field, value):
    disk = MemoryStore()
    journal = PersistentSessionStore(disk)
    await journal.async_capture_before_command("test", {"number.a": 10}, {"number.a": 70})
    disk.data["session"][field] = value
    before = deepcopy(disk.data)
    loaded = PersistentSessionStore(disk)
    await loaded.async_load()
    assert loaded.blocked and loaded.record is None
    assert disk.data == before


async def test_legacy_journal_without_new_target_bookkeeping_still_loads():
    disk = MemoryStore()
    journal = PersistentSessionStore(disk)
    await journal.async_capture_before_command("old", {"number.a": 10}, {"number.a": 100})
    for key in ("charge_targets", "intent_targets", "intent_at", "restore_started_at"):
        disk.data["session"].pop(key)
    loaded = PersistentSessionStore(disk)
    await loaded.async_load()
    assert not loaded.blocked and loaded.record is not None
    assert loaded.record.charge_targets == {}


@pytest.mark.parametrize("restore", [False, True])
@pytest.mark.parametrize(
    "invalid", ["extra", "missing", "nonfinite", "out_of_range", "below_original"]
)
async def test_executor_rejects_bad_target_set_before_saving_or_writing(restore, invalid):
    runtime, disk, values, _, calls, _ = await rig()
    await runtime.journal.async_capture_before_command("test", values, dict.fromkeys(values, 70))
    targets = dict.fromkeys(values, 70)
    if invalid == "extra":
        targets["number.unrelated"] = 55
    elif invalid == "missing":
        targets.pop(next(iter(values)))
    elif invalid == "nonfinite":
        targets[next(iter(values))] = float("nan")
    elif invalid == "below_original":
        targets[next(iter(values))] = values[next(iter(values))] - 1
    else:
        targets[next(iter(values))] = 101
    before = deepcopy(disk.data)
    assert not await runtime._execute(targets, restore=restore)
    assert not calls and disk.data == before
    assert runtime.last_error == "invalid_command_targets"
