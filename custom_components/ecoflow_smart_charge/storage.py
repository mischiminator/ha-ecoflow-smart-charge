"""Awaited versioned intent journal. Store completion is not hardware readback."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime
from math import isfinite
from typing import Any, Protocol, TypedDict, Unpack, cast, overload

from .planner.core import MAX_BATTERIES

PHASES = {"intent_persisted", "charge_pending", "charging", "restore_pending", "recovery_pending"}


def finite(value: object, low: float = 0, high: float = 100) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("invalid numeric value")  # noqa: TRY004 - one validation error contract
    if not isfinite(value) or not low <= value <= high:
        raise ValueError("out of range")
    return float(value)


def iso_day(value: object) -> str | None:
    if value is not None and (
        not isinstance(value, str) or date.fromisoformat(value).isoformat() != value
    ):
        raise ValueError("invalid day")
    return value


class LearningState(TypedDict):
    ratios: list[float]
    correction: float
    probe_day: str | None
    probe_kwh: float | None
    learned_day: str | None


class JournalChanges(TypedDict, total=False):
    learning: LearningState
    full_marker_day: str | None


class JournalStore(Protocol):
    """The HA Store subset used by the validated journal."""

    async def async_load(self) -> dict[str, Any] | None: ...

    async def async_save(self, data: dict[str, Any]) -> None: ...


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    created_at: str
    reserves_before: dict[str, float]
    pending_targets: dict[str, float]
    phase: str = "intent_persisted"
    full_marker_day: str | None = None
    # No longer written; kept so journals from older versions still load.
    command_ids: dict[str, str] = field(default_factory=dict)
    readback: dict[str, dict[str, Any]] = field(default_factory=dict)
    solar_day: str | None = None
    intent_at: dict[str, str] = field(default_factory=dict)
    restore_started_at: str | None = None
    intent_targets: dict[str, float] = field(default_factory=dict)
    # Reserve each battery is charged to; empty in older journals means 100%.
    charge_targets: dict[str, float] = field(default_factory=dict)


@overload
def validate_session(raw: Mapping[str, Any]) -> SessionRecord: ...


@overload
def validate_session(raw: None) -> None: ...


def validate_session(raw: Mapping[str, Any] | None) -> SessionRecord | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("invalid session object")  # noqa: TRY004 - one validation error contract
    record = SessionRecord(**raw)
    if (
        not isinstance(record.session_id, str)
        or not record.session_id
        or datetime.fromisoformat(record.created_at).tzinfo is None
        or record.phase not in PHASES
        or not isinstance(record.reserves_before, dict)
        or not 1 <= len(record.reserves_before) <= MAX_BATTERIES
    ):
        raise ValueError("invalid session")
    for entity, value in record.reserves_before.items():
        if not isinstance(entity, str) or not entity.startswith("number."):
            raise ValueError("invalid writer")
        finite(value, 3)
    writers = set(record.reserves_before)
    for targets in (record.pending_targets, record.charge_targets, record.intent_targets):
        if not isinstance(targets, dict) or set(targets) - writers:
            raise ValueError("invalid target writers")
        for entity, value in targets.items():
            finite(value, record.reserves_before[entity])
    if record.charge_targets and set(record.charge_targets) != writers:
        raise ValueError("incomplete charge targets")
    for mapping, value_type in (
        (record.intent_at, str),
        (record.command_ids, str),
        (record.readback, dict),
    ):
        if (
            not isinstance(mapping, dict)
            or set(mapping) - writers
            or any(not isinstance(value, value_type) for value in mapping.values())
        ):
            raise ValueError("invalid session bookkeeping")
    stamps = list(record.intent_at.values())
    if record.restore_started_at is not None:
        stamps.append(record.restore_started_at)
    for stamp in stamps:
        if not isinstance(stamp, str) or datetime.fromisoformat(stamp).tzinfo is None:
            raise ValueError("invalid intent timestamp")
    iso_day(record.solar_day)
    iso_day(record.full_marker_day)
    return record


def validate_learning(raw: Mapping[str, Any]) -> LearningState:
    if not isinstance(raw, dict) or set(raw) - {
        "ratios",
        "correction",
        "probe_day",
        "probe_kwh",
        "learned_day",
    }:
        raise ValueError("invalid learning state")
    result: dict[str, Any] = {
        "ratios": [],
        "correction": 1.0,
        "probe_day": None,
        "probe_kwh": None,
        "learned_day": None,
        **raw,
    }
    if not isinstance(result["ratios"], (list, tuple)) or len(result["ratios"]) > 14:
        raise ValueError("invalid ratios")
    result["ratios"] = [finite(v, 0, 5) for v in result["ratios"]]
    finite(result["correction"], 0, 5)
    iso_day(result["probe_day"])
    iso_day(result["learned_day"])
    if result["probe_kwh"] is not None:
        finite(result["probe_kwh"], 0, 1000)
    if (result["probe_day"] is None) != (result["probe_kwh"] is None):
        raise ValueError("incomplete probe")
    return cast(LearningState, result)


class PersistentSessionStore:
    """Never commit memory before save. Malformed records remain blocked on disk."""

    def __init__(self, store: JournalStore) -> None:
        self._store = store
        self.record: SessionRecord | None = None
        self.learning = validate_learning({})
        self.full_marker_day: str | None = None
        self.blocked = False
        self._saved: dict[str, Any] | None = None

    def envelope(
        self, record: SessionRecord | None = None, **changes: Unpack[JournalChanges]
    ) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "session": asdict(record) if record else None,
            "learning": deepcopy(self.learning),
            "full_marker_day": self.full_marker_day,
            **changes,
        }

    async def async_load(self) -> SessionRecord | None:
        try:
            raw = await self._store.async_load()
            if raw is None:  # No file yet; {} is not treated as safe empty state.
                return None
            if (
                not isinstance(raw, dict)
                or type(raw.get("schema_version")) is not int
                or raw.get("schema_version") != 1
            ):
                raise ValueError("unsupported envelope; explicit import required")
            if set(raw) != {"schema_version", "session", "learning", "full_marker_day"}:
                raise ValueError("incomplete envelope")
            record = validate_session(raw["session"])
            learning = validate_learning(raw["learning"])
            marker = iso_day(raw["full_marker_day"])
        except ValueError, TypeError, KeyError, OSError:
            self.blocked = True
            return None
        self.record, self.learning, self.full_marker_day = record, learning, marker
        self._saved = raw
        return record

    async def _save(self, record: SessionRecord | None, **changes: Unpack[JournalChanges]) -> None:
        if self.blocked:
            raise ValueError("journal recovery blocked")
        if record is not None:
            validate_session(asdict(record))
        envelope = self.envelope(record, **changes)
        # The minute safety check repeats unchanged state; skip the flash write.
        if envelope != self._saved:
            await self._store.async_save(envelope)
            self._saved = deepcopy(envelope)
        self.record = record
        for key, value in changes.items():
            setattr(self, key, deepcopy(value))

    async def async_capture_before_command(
        self,
        session_id: str,
        reserves_before: Mapping[str, float],
        targets: Mapping[str, float],
        *,
        solar_day: str | None = None,
    ) -> SessionRecord:
        if self.record is not None:
            raise ValueError("existing session")
        record = validate_session(
            asdict(
                SessionRecord(
                    session_id,
                    datetime.now(UTC).isoformat(),
                    dict(reserves_before),
                    dict(targets),
                    solar_day=solar_day,
                    charge_targets=dict(targets),
                )
            )
        )
        await self._save(record)
        return record

    async def async_update_phase(
        self, phase: str, pending_targets: Mapping[str, float] | None = None
    ) -> None:
        if self.record is None or phase not in PHASES:
            raise ValueError("invalid phase")
        record = replace(
            self.record,
            phase=phase,
            pending_targets=dict(
                self.record.pending_targets if pending_targets is None else pending_targets
            ),
        )
        if phase == "restore_pending" and record.restore_started_at is None:
            record = replace(record, restore_started_at=datetime.now(UTC).isoformat())
        await self._save(record)

    async def async_intent(self, entity: str, target: float, phase: str) -> None:
        if self.record is None:
            raise ValueError("no session")
        await self._save(
            replace(
                self.record,
                phase=phase,
                pending_targets={**self.record.pending_targets, entity: target},
                intent_at={**self.record.intent_at, entity: datetime.now(UTC).isoformat()},
                intent_targets={**self.record.intent_targets, entity: target},
            )
        )

    async def async_set_charge_targets(self, targets: Mapping[str, float]) -> None:
        if self.record is None:
            raise ValueError("no session")
        await self._save(
            validate_session(asdict(replace(self.record, charge_targets=dict(targets))))
        )

    async def async_set_marker(self, day: str | None) -> None:
        await self._save(self.record, full_marker_day=iso_day(day))

    async def async_set_learning(self, learning: Mapping[str, Any]) -> None:
        await self._save(self.record, learning=validate_learning(learning))

    async def async_clear_after_readback(self) -> None:
        await self._save(None)
