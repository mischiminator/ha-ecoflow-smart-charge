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
