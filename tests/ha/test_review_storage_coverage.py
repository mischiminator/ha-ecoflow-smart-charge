"""Fail-closed journal validation and durable error-path regressions."""

from copy import deepcopy
from dataclasses import asdict
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from custom_components.ecoflow_smart_charge.storage import (
    PersistentSessionStore,
    SessionRecord,
    finite,
    iso_day,
    validate_learning,
    validate_session,
)


def session():
    return asdict(
        SessionRecord(
            "review",
            datetime.now(UTC).isoformat(),
            {"number.a": 13},
            {"number.a": 100},
            charge_targets={"number.a": 100},
        )
    )


@pytest.mark.parametrize("value", [True, "50", None, float("nan"), float("inf"), -1, 101])
def test_finite_rejects_non_numeric_and_out_of_range_values(value):
    with pytest.raises(ValueError):
        finite(value)


@pytest.mark.parametrize("value", [None, "2026-06-02"])
def test_canonical_day_round_trips(value):
    assert iso_day(value) == value


@pytest.mark.parametrize("value", [3, "20260602", "2026-02-30", "2026-06-02T00:00:00"])
def test_noncanonical_day_is_rejected(value):
    with pytest.raises(ValueError):
        iso_day(value)


@pytest.mark.parametrize(
    "raw",
    [
        [],
        {"unknown": 1},
        {"ratios": "bad"},
        {"ratios": [1] * 15},
        {"probe_day": "2026-06-02"},
        {"probe_kwh": 4},
        {"correction": float("nan")},
    ],
)
def test_invalid_learning_state_is_rejected(raw):
    with pytest.raises(ValueError):
        validate_learning(raw)


@pytest.mark.parametrize("raw", [[], "session", 1])
def test_non_object_session_is_rejected(raw):
    with pytest.raises(ValueError):
        validate_session(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("charge_targets", {"number.a": 100, "number.unrelated": 60}),
        ("charge_targets", {"number.other": 60}),
        ("charge_targets", []),
        ("pending_targets", {"number.unrelated": 60}),
        ("pending_targets", []),
        ("intent_targets", {"number.unrelated": 60}),
        ("intent_targets", []),
        ("command_ids", {"number.unrelated": "command"}),
        ("command_ids", []),
        ("readback", {"number.unrelated": {}}),
        ("readback", []),
        ("intent_at", {"number.unrelated": "2026-06-02T12:00:00+00:00"}),
        ("intent_at", {"number.a": "2026-06-02T12:00:00"}),
        ("intent_at", []),
        ("restore_started_at", "2026-06-02T12:00:00"),
        ("created_at", "2026-06-02T12:00:00"),
        ("solar_day", "20260602"),
        ("full_marker_day", "2026-02-30"),
    ],
)
async def test_malformed_bookkeeping_blocks_recovery_without_rewriting_disk(field, value):
    raw = session()
    raw[field] = value
    envelope = {"schema_version": 1, "session": raw, "learning": {}, "full_marker_day": None}
    before = deepcopy(envelope)
    backend = AsyncMock()
    backend.async_load.return_value = envelope
    journal = PersistentSessionStore(backend)
    assert await journal.async_load() is None
    assert journal.blocked and journal.record is None
    backend.async_save.assert_not_awaited()
    assert envelope == before


@pytest.mark.parametrize("field", ["charge_targets", "pending_targets", "intent_targets"])
@pytest.mark.parametrize("value", [True, "50", float("nan"), float("inf"), 2.99, 100.01])
def test_persisted_targets_require_finite_reserve_percentages(field, value):
    raw = session()
    raw[field] = {"number.a": value}
    with pytest.raises(ValueError):
        validate_session(raw)


def test_charge_targets_must_cover_all_writers_but_pending_targets_may_be_partial():
    raw = session()
    raw["reserves_before"] = {"number.a": 13, "number.b": 13}
    with pytest.raises(ValueError, match="incomplete charge targets"):
        validate_session(raw)
    raw["charge_targets"] = {"number.a": 100, "number.b": 100}
    record = validate_session(raw)
    assert record.pending_targets == {"number.a": 100}
    assert record.charge_targets == {"number.a": 100, "number.b": 100}


@pytest.mark.parametrize("target", [3, 100])
def test_target_boundaries_and_legacy_empty_targets_remain_valid(target):
    raw = session()
    raw["reserves_before"] = {"number.a": 3}
    raw["charge_targets"] = {"number.a": target}
    assert validate_session(raw).charge_targets == {"number.a": target}
    del raw["charge_targets"]
    assert validate_session(raw).charge_targets == {}
    raw["pending_targets"] = {}
    assert validate_session(raw).pending_targets == {}


@pytest.mark.parametrize(
    "raw", [{}, {"schema_version": True}, {"schema_version": 1, "session": None}]
)
async def test_incomplete_or_wrongly_typed_envelope_blocks_future_writes(raw):
    backend = AsyncMock()
    backend.async_load.return_value = raw
    journal = PersistentSessionStore(backend)
    await journal.async_load()
    assert journal.blocked
    with pytest.raises(ValueError, match="blocked"):
        await journal.async_clear_after_readback()
    backend.async_save.assert_not_awaited()


async def test_storage_load_error_blocks_without_mutating_backend():
    backend = AsyncMock()
    backend.async_load.side_effect = OSError("read failure")
    journal = PersistentSessionStore(backend)
    await journal.async_load()
    assert journal.blocked
    backend.async_save.assert_not_awaited()


@pytest.mark.parametrize(
    "method,args",
    [
        ("async_update_phase", ("charging",)),
        ("async_intent", ("number.a", 100, "charging")),
        ("async_set_charge_targets", ({"number.a": 100},)),
    ],
)
async def test_session_updates_require_existing_session(method, args):
    journal = PersistentSessionStore(AsyncMock())
    with pytest.raises(ValueError):
        await getattr(journal, method)(*args)


async def test_existing_session_cannot_be_overwritten_and_invalid_phase_is_rejected():
    journal = PersistentSessionStore(AsyncMock())
    await journal.async_capture_before_command("review", {"number.a": 13}, {"number.a": 100})
    before = journal.record
    with pytest.raises(ValueError, match="existing session"):
        await journal.async_capture_before_command("second", {"number.a": 13}, {"number.a": 100})
    with pytest.raises(ValueError, match="invalid phase"):
        await journal.async_update_phase("unknown")
    assert journal.record is before


async def test_unchanged_envelope_does_not_repeat_disk_write():
    backend = AsyncMock()
    journal = PersistentSessionStore(backend)
    await journal.async_set_marker("2026-06-02")
    await journal.async_set_marker("2026-06-02")
    backend.async_save.assert_awaited_once()
    assert journal.full_marker_day == "2026-06-02"
