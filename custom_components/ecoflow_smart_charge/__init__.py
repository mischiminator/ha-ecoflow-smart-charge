"""Integration lifecycle and the explicitly targeted recalculate service."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Event, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, PLATFORMS, STORE_VERSION

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from probatio import Schema as HASchema

    from .runtime import SmartChargeConfigEntry


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    from homeassistant.exceptions import ServiceValidationError

    async def handle(call: ServiceCall) -> None:
        entry = hass.config_entries.async_get_entry(call.data["config_entry_id"])
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
            or getattr(entry, "runtime_data", None) is None
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="controller_unavailable"
            )
        entry = cast("SmartChargeConfigEntry", entry)
        await entry.runtime_data.async_request(entry.runtime_data.async_recalculate())

    await _register_card(hass)
    if not hass.services.has_service(DOMAIN, "recalculate"):
        async_register_admin_service(
            hass,
            DOMAIN,
            "recalculate",
            handle,
            schema=cast("HASchema", vol.Schema({vol.Required("config_entry_id"): str})),
        )
    return True


async def _register_card(hass: HomeAssistant) -> None:
    """Serve the bundled dashboard card and load it on every frontend page."""
    if hass.http is None or "frontend" not in hass.config.components:
        return
    import hashlib
    from pathlib import Path

    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http.server import StaticPathConfig

    from .const import CARD_URL

    path = Path(__file__).parent / "frontend" / "ecoflow-smart-charge-card.js"
    content = await hass.async_add_executor_job(path.read_bytes)
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), False)])
    # The content hash busts browser caches after every update.
    add_extra_js_url(hass, f"{CARD_URL}?v={hashlib.sha256(content).hexdigest()[:12]}")


async def async_setup_entry(hass: HomeAssistant, entry: SmartChargeConfigEntry) -> bool:
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_HOMEASSISTANT_STOP
    from homeassistant.core import callback
    from homeassistant.exceptions import ConfigEntryError
    from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
    from homeassistant.helpers.storage import Store
    from homeassistant.loader import async_get_loaded_integration

    from .config_flow import source_conflict
    from .issues import async_set_issue, async_update_issues
    from .reader import SourceReader
    from .runtime import Runtime
    from .storage import PersistentSessionStore

    journal = PersistentSessionStore(Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}"))
    await journal.async_load()
    data: Mapping[str, Any] = entry.data
    if "battery_devices" in entry.data and journal.record is None and not journal.blocked:
        # Follow entity renames; a pending session keeps the mapping it saved reserves for.
        from .sources import SourceMissing, resolve

        try:
            resolved = resolve(hass, entry.data)
        except KeyError, SourceMissing:
            resolved = {}
        if resolved and any(entry.data.get(k) != v for k, v in resolved.items()):
            data = {**entry.data, **resolved}
    conflict = source_conflict(hass, data, exclude_entry_id=entry.entry_id)
    async_set_issue(hass, entry, "source_conflict", conflict)
    if conflict:
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key="source_conflict")
    if data != entry.data:
        hass.config_entries.async_update_entry(entry, data=data)
    reader = SourceReader(hass, entry, journal)

    async def read(entity: str) -> tuple[str | float | None, datetime | None]:
        state = hass.states.get(entity)
        return (state.state, state.last_reported) if state else (None, None)

    def leader() -> str | None:
        from homeassistant.util import dt as dt_util

        from .reader import leader_reserve

        return leader_reserve(hass, entry.data, dt_util.utcnow())

    async def write(entity: str, value: float) -> None:
        await hass.services.async_call(
            "number", "set_value", {"entity_id": entity, "value": value}, blocking=True
        )

    runtime = Runtime(
        entry.options.get("mode", "shadow"),
        journal,
        read,
        write,
        evaluate=reader.refresh,
        writers=tuple(entry.data.get("reserve_entities", [])),
        leader=leader,
    )
    runtime.reader = reader
    version = async_get_loaded_integration(hass, DOMAIN).version
    runtime.version = str(version) if version is not None else None
    runtime.applied_options = dict(entry.options)
    runtime.entry = entry
    runtime.hass = hass
    entry.runtime_data = runtime
    runtime.cancels.append(runtime.subscribe(lambda: async_update_issues(hass, entry)))
    async_update_issues(hass, entry)

    @callback
    def schedule(_event: Event[Any] | datetime | None = None) -> None:
        if not runtime.closed:
            entry.async_create_background_task(hass, runtime.async_recalculate(), "ecoflow refresh")

    @callback
    def battery_availability_changed(event: Event[Any]) -> None:
        old, new = event.data.get("old_state"), event.data.get("new_state")
        was_missing = old is None or old.state in ("unknown", "unavailable")
        is_missing = new is None or new.state in ("unknown", "unavailable")
        # React to reconnects/loss immediately, not to every routine SOC report.
        if was_missing != is_missing:
            schedule(event)

    async def learn(_now: Event[Any] | datetime | None = None) -> None:
        if runtime.closed or journal.blocked:
            return
        async with runtime._lock:
            try:
                await reader.learn()
            except ValueError, KeyError, HomeAssistantError, RuntimeError, TypeError:
                runtime.last_error = "learning_source_invalid"
            runtime.notify()

    async def stop(_event: Event[Any]) -> None:
        await runtime.async_close(final=True)

    from homeassistant.exceptions import HomeAssistantError

    # Quarter-hour planner at :05 and minute safety at :00. Source state changes
    # use HA's event tracker and all requests serialize at the runtime lock.
    runtime.cancels.extend(
        [
            async_track_time_change(hass, schedule, minute=[0, 15, 30, 45], second=5),
            async_track_time_change(hass, schedule, second=0),
            async_track_time_change(hass, learn, minute=5, second=0),
            async_track_time_change(hass, learn, hour=0, minute=10, second=0),
            async_track_state_change_event(hass, reader.trigger_ids(), schedule),
            async_track_state_change_event(
                hass, entry.data.get("soc_entities", []), battery_availability_changed
            ),
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop),
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, learn),
        ]
    )

    configured_data = dict(entry.data)

    async def updated(_hass: HomeAssistant, _updated_entry: SmartChargeConfigEntry) -> None:
        if _updated_entry.data != configured_data:
            _hass.config_entries.async_schedule_reload(_updated_entry.entry_id)
        else:
            await runtime.async_apply_options()

    entry.async_on_unload(entry.add_update_listener(updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Setup itself stays entirely passive. Timers/events/explicit service perform
    # refresh after HA sources and Recorder are ready.
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SmartChargeConfigEntry) -> bool:
    runtime = entry.runtime_data
    safe = await runtime.async_close()
    if not safe:
        # Persisted pending safety state must not disappear behind a successful UI unload.
        runtime.status = "recovery_blocked" if runtime.journal.blocked else "recovery_pending"
        runtime.notify()
        return False
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: SmartChargeConfigEntry) -> None:
    from .issues import async_remove_issues

    async_remove_issues(hass, entry)
