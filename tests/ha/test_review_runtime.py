"""Regression gates for failed unload and synchronized reserve control."""

import asyncio
from datetime import UTC, datetime

import pytest
from test_executor import rig


@pytest.mark.parametrize("failure", ["save", "evaluate", "cancel"])
async def test_failed_unload_can_only_restore_existing_session(failure):
    runtime, disk, values, stamps, calls, gate = await rig()
    values.update(dict.fromkeys(values, 10.0))
    gate["targets"] = dict.fromkeys(values, 60.0)
    await runtime.async_recalculate()
    charged = len(calls)
    original_evaluate = runtime._evaluate

    async def broken_evaluate():
        if failure == "cancel":
            raise asyncio.CancelledError
        raise OSError("synthetic source failure during close")

    if failure == "save":
        disk.fail = True
    else:
        runtime._evaluate = broken_evaluate
    expected = asyncio.CancelledError if failure == "cancel" else OSError
    with pytest.raises(expected):
        await runtime.async_close()
    assert runtime.draining and not runtime.closed
    disk.fail = False
    runtime._evaluate = original_evaluate
    gate["targets"] = dict.fromkeys(values, 70.0)
    await runtime.async_recalculate()
    assert calls[charged:] == [(entity, 10.0) for entity in values]
    for entity in values:
        stamps[entity] = datetime.now(UTC)
    await runtime.async_recalculate()
    assert runtime.journal.record is None and runtime.draining
    await runtime.async_recalculate()
    assert len(calls) == charged + len(values)


async def test_synchronized_batteries_share_charge_and_restore_via_leader():
    runtime, _, values, stamps, calls, gate = await rig()
    values.update(dict.fromkeys(values, 10.0))
    leader = next(iter(values))
    runtime._leader = lambda: leader
    gate["targets"] = dict.fromkeys(values, 60.0)
    await runtime.async_recalculate()
    assert calls == [(leader, 60.0)]
    assert set(runtime.journal.record.reserves_before.values()) == {10.0}
    for entity in values:
        values[entity], stamps[entity] = 60.0, datetime.now(UTC)
    await runtime.async_recalculate()
    assert runtime.status == "charging" and calls == [(leader, 60.0)]
    gate["allowed"] = False
    await runtime.async_recalculate()
    assert calls == [(leader, 60.0), (leader, 10.0)]
    for entity in values:
        values[entity], stamps[entity] = 10.0, datetime.now(UTC)
    await runtime.async_recalculate()
    assert runtime.status == "restored" and runtime.journal.record is None


async def test_charge_gate_closing_during_intent_save_prevents_transport():
    runtime, disk, _, _, calls, gate = await rig()
    original_save = disk.async_save

    async def close_gate_after_intent(data):
        await original_save(data)
        if data["session"]["intent_at"]:
            gate["allowed"] = False

    disk.async_save = close_gate_after_intent
    await runtime.async_recalculate()
    assert not calls and runtime.journal.record is not None
    assert runtime.journal.record.intent_at


@pytest.mark.parametrize("targets", [None, {"number.slot_0": 60}, {"number.slot_0": None}])
async def test_invalid_retarget_keeps_persisted_safe_targets(targets):
    runtime, _, values, _, calls, gate = await rig()
    gate["targets"] = dict.fromkeys(values, 60)
    await runtime.async_recalculate()
    before = dict(runtime.journal.record.charge_targets)
    gate["targets"] = targets
    await runtime.async_recalculate()
    assert runtime.journal.record.charge_targets == before
    assert all(value == 60 for _, value in calls)


async def test_existing_session_cannot_be_recaptured():
    runtime, _, values, _, calls, _ = await rig()
    await runtime.async_recalculate()
    record = runtime.journal.record
    count = len(calls)
    assert not await runtime._start(values)
    assert runtime.status == "recovery_pending"
    assert runtime.journal.record is record and len(calls) == count


@pytest.mark.parametrize("originals", [{}, {"number.slot_0": 10}, {"number.unrelated": 10}])
async def test_original_reserve_set_must_match_configured_writers(originals):
    runtime, _, _, _, calls, _ = await rig()
    assert not await runtime._start(originals)
    assert not calls and runtime.journal.record is None


@pytest.mark.parametrize("bad", [None, True, float("nan"), 101])
async def test_invalid_initial_targets_do_not_create_journal(bad):
    runtime, _, values, _, calls, gate = await rig()
    gate["targets"] = dict.fromkeys(values, bad)
    assert not await runtime._start(values)
    assert not calls and runtime.journal.record is None


async def test_blocked_restore_never_commands_and_empty_restore_is_complete():
    runtime, _, _, _, calls, _ = await rig()
    assert await runtime._restore()
    runtime.journal.blocked = True
    assert not await runtime._restore()
    assert runtime.status == "recovery_blocked" and not calls


async def test_invalid_report_does_not_confirm_command():
    runtime, _, values, _, _, _ = await rig()
    await runtime.async_recalculate()

    async def unavailable(_entity):
        return None, None

    runtime._read = unavailable
    assert not await runtime._reported(next(iter(values)), 100)
