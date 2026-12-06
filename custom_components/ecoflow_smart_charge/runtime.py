"""Single serialized executor: durable intent, independent readback."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, TypedDict, cast
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .const import DOMAIN
from .storage import PersistentSessionStore, SessionRecord, finite

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .reader import SourceReader


class Gate(TypedDict, total=False):
    valid: bool
    allowed: bool
    master: bool
    full: bool
    reason: str
    detail: str
    self_powered: bool
    solar_day: str
    advantage: float | None
    net_saving: float
    targets: dict[str, float]
    profile_valid: bool


# Forecasts move every quarter hour; smaller target changes are not worth a command.
RETARGET_POINTS = 2.0
# EcoFlow syncs a master's reserve to its slaves within seconds and reports only changes.
UNCHANGED_GRACE = 120

type SmartChargeConfigEntry = ConfigEntry[Runtime]


class Runtime:
    """No entity/service/timer may bypass this entry-local lock and executor."""

    hass: HomeAssistant
    entry: SmartChargeConfigEntry
    reader: SourceReader

    def __init__(
        self,
        mode: str,
        journal: PersistentSessionStore,
        read_reserve: Callable[[str], Awaitable[tuple[str | float | None, datetime | None]]],
        write_reserve: Callable[[str, float], Awaitable[None]],
        *,
        evaluate: Callable[[], Awaitable[Gate]] | None = None,
        writers: Iterable[str] = (),
        leader: Callable[[], str | None] | None = None,
    ) -> None:
        # Shadow is a test mode: plan only, never send hardware commands.
        self.mode = mode if mode in ("shadow", "active") else "shadow"
        self.journal = journal
        self._read, self._write, self._evaluate = read_reserve, write_reserve, evaluate
        self.writers = tuple(writers)
        # Returns the master's reserve entity, or None when no single master is known.
        self._leader = leader
        self._lock = asyncio.Lock()
        self.status = "recovery_blocked" if journal.blocked else self._idle_status()
        self.last_snapshot: Gate | None = None
        self.closed = False
        # Set by a failed unload: the timers may only finish the restore, never start anew.
        self.draining = False
        self.cancels: list[Callable[[], None]] = []
        self.listeners: set[Callable[[], None]] = set()
        self.last_error: str | None = None
        self.applied_options: dict[str, Any] = {}
        self.version: str | None = None

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        self.listeners.add(callback)
        return lambda: self.listeners.discard(callback)

    def notify(self) -> None:
        for callback in tuple(self.listeners):
            callback()

    def _idle_status(self) -> str:
        if self.journal.record:
            return "recovery_pending"
        return "shadow" if self.mode == "shadow" else "idle"

    async def _gate(self) -> Gate:
        if self.closed or self.journal.blocked or self._evaluate is None:
            return {"valid": False, "allowed": False, "master": False}
        gate = await self._evaluate()
        self.last_snapshot = gate
        return gate

    def _mapping_valid(self) -> bool:
        # Count and uniqueness are fixed by the config flow; a session must match the mapping.
        return bool(self.writers) and (
            self.journal.record is None
            or set(self.journal.record.reserves_before) == set(self.writers)
        )

    async def _reported(self, entity: str, desired: float, *, unchanged_ok: bool = False) -> bool:
        try:
            value, stamp = await self._read(entity)
            stamp = cast(datetime, stamp)
            value = finite(float(cast(str | float, value)), 3)
            now = datetime.now(UTC)
            record = cast(SessionRecord, self.journal.record)
            thresholds = [record.created_at, record.intent_at.get(entity, record.created_at)]
            if record.restore_started_at:
                thresholds.append(record.restore_started_at)
            created = max(datetime.fromisoformat(t) for t in thresholds)
            if stamp.tzinfo is None or abs(value - desired) > 0.001:
                return False
            # Any report after the intent proves the value; EcoFlow never repeats unchanged ones.
            if stamp > now or stamp <= created:
                # A restore value the device has shown since before the session, without any
                # report since, was never changed by it (EcoFlow reports only changes).
                session = datetime.fromisoformat(record.created_at)
                started = record.restore_started_at
                if not (
                    unchanged_ok
                    and stamp < session
                    and started
                    and (now - datetime.fromisoformat(started)).total_seconds() >= UNCHANGED_GRACE
                ):
                    return False
            return True
        except TypeError, ValueError, AttributeError, KeyError:
            return False

    async def _execute(self, targets: dict[str, float], *, restore: bool) -> bool:
        if self.mode != "active" or not self._mapping_valid():
            self.status = self._idle_status()
            return False
        try:
            if not isinstance(targets, dict) or set(targets) != set(self.writers):
                raise ValueError("targets do not match configured writers")
            for entity, value in targets.items():
                finite(value, cast(SessionRecord, self.journal.record).reserves_before[entity])
        except ValueError:
            self.last_error = "invalid_command_targets"
            return False
        phase = "restore_pending" if restore else "charge_pending"
        if restore and cast(SessionRecord, self.journal.record).phase != "restore_pending":
            await self.journal.async_update_phase("restore_pending", targets)
        leader = self._leader() if self._leader else None
        leader = leader if leader in targets else None
        # The batteries sync one reserve: the master is commanded, its slaves confirm it.
        confirm = [e for e in targets if e != leader] or list(targets)
        pending = {}
        for entity in confirm:
            if not await self._reported(entity, targets[entity], unchanged_ok=restore):
                pending[entity] = targets[entity]
        if not pending:
            if restore:
                await self.journal.async_clear_after_readback()
                self.status = "restored"
            else:
                await self.journal.async_update_phase("charging", {})
                self.status = "charging"
            return True
        await self.journal.async_update_phase(phase, pending)
        self.status = phase
        commands = {leader: targets[leader]} if leader else pending
        for entity, target in commands.items():
            record = cast(SessionRecord, self.journal.record)
            intent = record.intent_at.get(entity)
            if intent is not None:
                stamp = datetime.fromisoformat(intent)
                # Charge intents must never delay the first safety restoration.
                same_phase = record.intent_targets.get(entity) == target
                if same_phase and (datetime.now(UTC) - stamp).total_seconds() < 30:
                    continue
            if not restore and not await self._charge_allowed():
                self.status = "charge_blocked"
                break
            await self.journal.async_intent(entity, target, phase)
            # Save yields to HA: recheck all charge gates again.
            if not restore and not await self._charge_allowed():
                break
            try:
                async with asyncio.timeout(10):
                    await self._write(entity, target)
            except HomeAssistantError, ValueError, TypeError, TimeoutError, OSError:
                self.last_error = "device_command_failed"
        # Even an ACK with synchronous state update is only confirmed on next observation.
        return False

    def _charge_targets(self) -> dict[str, float]:
        record = cast(SessionRecord, self.journal.record)
        return dict(record.charge_targets) or {e: 100.0 for e in record.reserves_before}

    async def _continue_charge(self, gate: Gate) -> bool:
        """Follow the latest plan's shared target; reserves never drop below the originals."""
        current = self._charge_targets()
        originals = cast(SessionRecord, self.journal.record).reserves_before
        try:
            planned = gate["targets"]
            wanted = {e: max(finite(planned[e], 3), originals[e]) for e in originals}
        except KeyError, TypeError, ValueError:
            wanted = current
        if any(abs(wanted[e] - current[e]) >= RETARGET_POINTS for e in originals):
            await self.journal.async_set_charge_targets(wanted)
            current = wanted
        return await self._execute(current, restore=False)

    async def _charge_allowed(self) -> bool:
        gate = await self._gate()
        return all(gate.get(k) for k in ("valid", "allowed", "master"))

    async def _start(self, reserves_before: dict[str, float] | None) -> bool:
        gate = await self._gate()
        if self.draining or self.mode != "active" or not self._mapping_valid():
            return False
        if self.journal.record is not None:
            self.status = "recovery_pending"
            return False
        if not all(gate.get(k) for k in ("valid", "allowed", "master")):
            return False
        if reserves_before is None:
            reserves_before = {
                e: finite(float(cast(str | float, (await self._read(e))[0])), 3)
                for e in self.writers
            }
        if set(reserves_before) != set(self.writers):
            return False
        try:
            originals = {e: finite(v, 3) for e, v in reserves_before.items()}
            planned = gate.get("targets") or dict.fromkeys(originals, 100.0)
            # Never lower a reserve below the user's own setting while charging.
            targets = {e: max(finite(planned[e], 3), originals[e]) for e in originals}
        except KeyError, TypeError, ValueError:
            return False
        if all(targets[e] <= originals[e] for e in originals):
            return False
        await self.journal.async_capture_before_command(
            uuid4().hex, originals, targets, solar_day=gate.get("solar_day")
        )
        return await self._execute(targets, restore=False)

    async def _restore(self) -> bool:
        record = self.journal.record
        if self.journal.blocked:
            self.status = "recovery_blocked"
            return False
        if record is None:
            return True
        if self.mode == "shadow":
            self.status = "recovery_pending"
            return False
        gate = await self._gate()
        if gate.get("full") and record.solar_day:
            await self.journal.async_set_marker(record.solar_day)
        return await self._execute(dict(record.reserves_before), restore=True)

    async def async_request(self, operation: Awaitable[None]) -> None:
        """Report user-action errors; background retries keep their existing contract."""
        try:
            await operation
        except (ValueError, TypeError) as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="controller_request_rejected",
                translation_placeholders={"error_type": type(err).__name__},
            ) from err
        except (OSError, RuntimeError, HomeAssistantError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="controller_action_failed",
            ) from err
        if self.last_error in ("device_command_failed", "invalid_command_targets"):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=self.last_error)

    async def async_recalculate(self) -> None:
        async with self._lock:
            if self.last_error in ("device_command_failed", "invalid_command_targets"):
                self.last_error = None
            gate = await self._gate()
            self.status = self._idle_status()
            if self.mode == "active":
                record = self.journal.record
                if record and (
                    self.draining
                    or record.phase == "restore_pending"
                    or gate.get("full")
                    or not all(gate.get(k) for k in ("valid", "allowed", "master"))
                ):
                    await self._restore()
                elif record:
                    await self._continue_charge(gate)
                else:
                    await self._start(None)
            self.notify()

    async def async_set_setting(self, key: str, value: str | float | bool) -> None:
        from .settings import merge_settings

        merge_settings(self.entry.options, {key: value})
        async with self._lock:
            if self.last_error in ("device_command_failed", "invalid_command_targets"):
                self.last_error = None
            await self._async_apply_current_options()
            try:
                while True:
                    before = dict(self.entry.options)
                    options = merge_settings(before, {key: value})
                    await self._async_apply_options(options, {key: value})
                    if self.entry.options == before:
                        break
                    # Native flows persist outside our lock, even while restore
                    # awaits transport. Apply their transitions before rebasing
                    # the entity delta; never persist the pre-await snapshot.
                    await self._async_apply_current_options()
            finally:
                # Keep stop persistence on restore failure/cancellation. There
                # is no yield between reading live options and saving the delta.
                # On failure, applied_options still describes only the attempted
                # transition; pending native edits are left for their listener.
                self.hass.config_entries.async_update_entry(
                    self.entry, options=merge_settings(self.entry.options, {key: value})
                )
                self.notify()

    async def async_apply_options(self) -> None:
        """Apply native options without unloading a live controller or its journal."""
        async with self._lock:
            await self._async_apply_current_options()

    async def _async_apply_current_options(self) -> None:
        # Read after acquiring the lock: queued listeners must not replay stale
        # options over newer writes. Entity writes must apply pending native
        # control transitions before marking their merged options as applied.
        while (options := dict(self.entry.options)) != self.applied_options:
            changes = {
                key: options.get(key)
                for key in self.applied_options.keys() | options.keys()
                if self.applied_options.get(key) != options.get(key)
            }
            await self._async_apply_options(options, changes)
            # A native save does not acquire this lock. Restoration may have
            # yielded to another save; settle every live transition before
            # releasing the lock, not just the snapshot that started this call.

    async def _async_apply_options(
        self, options: Mapping[str, Any], changes: Mapping[str, Any]
    ) -> None:
        """Shared settings transition, called only under the runtime lock."""
        try:
            stopping = ("master" in changes and not changes["master"]) or (
                changes.get("mode") == "shadow"
            )
            if stopping and self.mode == "active" and self.journal.record:
                # Preserve the existing stop contract: issue restoration while
                # active; shadow retains pending readback but never writes.
                await self._restore()
        finally:
            if "mode" in changes:
                self.mode = options.get("mode", "shadow")
                self.status = self._idle_status()
            self.applied_options = dict(options)
            self.notify()

    async def async_close(self, *, final: bool = False) -> bool:
        async with self._lock:
            try:
                if self.mode == "active" and self.journal.record:
                    await self._restore()
            finally:
                safe = not self.journal.blocked and self.journal.record is None
                self.closed = safe
                self.draining = not safe
                # After a failed unload the timers confirm or repeat the restore; at HA stop
                # the journal carries it over the restart instead.
                if safe or final:
                    for cancel in self.cancels:
                        cancel()
                    self.cancels.clear()
                if not safe:
                    self.status = "recovery_blocked" if self.journal.blocked else "recovery_pending"
                self.notify()
            return safe
