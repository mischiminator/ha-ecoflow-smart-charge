"""Lifecycle error paths remain passive and clean up their event subscriptions."""

from unittest.mock import AsyncMock

import pytest
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from test_native import mapping, selection

from custom_components.ecoflow_smart_charge import async_setup
from custom_components.ecoflow_smart_charge.config_flow import resolve_selection
from custom_components.ecoflow_smart_charge.const import DOMAIN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


async def test_registering_domain_action_twice_remains_idempotent(hass):
    assert await async_setup(hass, {})
    assert await async_setup(hass, {})
    assert set(hass.services.async_services_for_domain(DOMAIN)) == {"recalculate"}


async def test_missing_source_during_setup_keeps_controller_passive(hass):
    data, error = resolve_selection(hass, selection(hass, batteries=1))
    assert error is None
    registry = er.async_get(hass)
    registry.async_update_entity(
        data["reserve_entities"][0], disabled_by=er.RegistryEntryDisabler.USER
    )
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.runtime_data.mode == "shadow" and entry.runtime_data.journal.record is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_learning_failure_is_reported_but_closed_or_blocked_runtime_is_skipped(hass, freezer):
    freezer.move_to("2026-01-04T20:04:59+00:00")
    entry = MockConfigEntry(domain=DOMAIN, data=mapping(hass))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    runtime = entry.runtime_data
    runtime.reader.learn = AsyncMock(side_effect=ValueError("synthetic invalid statistics"))
    freezer.tick(1)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    runtime.reader.learn.assert_awaited_once()
    assert runtime.last_error == "learning_source_invalid"
    runtime.closed = True
    freezer.tick(3600)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    runtime.reader.learn.assert_awaited_once()
    runtime.closed = False
    runtime.journal.blocked = True
    freezer.tick(3600)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    runtime.reader.learn.assert_awaited_once()
    runtime.journal.blocked = False
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("missing", [None, "unknown", "unavailable"])
@pytest.mark.parametrize("battery", [0, 1, 2])
@pytest.mark.parametrize("mode", ["shadow", "active"])
async def test_battery_recovery_refreshes_without_waiting_for_minute_tick(
    hass, freezer, missing, battery, mode
):
    freezer.move_to("2026-01-04T20:04:10+00:00")
    data = mapping(hass)
    entity = data["soc_entities"][battery]
    if missing is None:
        hass.states.async_remove(entity)
    else:
        hass.states.async_set(entity, missing, {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    entry = MockConfigEntry(domain=DOMAIN, data=data, options={"mode": mode})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime = entry.runtime_data

    async def evaluate():
        valid = all(
            (state := hass.states.get(e)) is not None
            and state.state not in ("unknown", "unavailable")
            for e in data["soc_entities"]
        )
        return {"valid": valid, "allowed": False, "master": False}

    runtime._evaluate = AsyncMock(side_effect=evaluate)
    runtime._write = AsyncMock()
    await runtime.async_recalculate()
    assert not runtime.last_snapshot["valid"]
    hass.states.async_set(entity, "50", {"unit_of_measurement": "%"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert runtime.last_snapshot["valid"]

    runtime._evaluate.reset_mock()
    for value in ("51", "52", "53"):
        hass.states.async_set(entity, value, {"unit_of_measurement": "%"})
        await hass.async_block_till_done(wait_background_tasks=True)
    hass.states.async_set(entity, "53", {"unit_of_measurement": "%", "friendly_name": "Battery"})
    await hass.async_block_till_done(wait_background_tasks=True)
    runtime._evaluate.assert_not_awaited()

    hass.states.async_set(entity, "unavailable")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not runtime.last_snapshot["valid"]
    runtime._evaluate.reset_mock()
    hass.states.async_set(entity, "unknown")
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.states.async_remove(entity)
    await hass.async_block_till_done(wait_background_tasks=True)
    runtime._evaluate.assert_not_awaited()
    hass.states.async_set(entity, "53", {"unit_of_measurement": "%"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert runtime.last_snapshot["valid"]
    assert await hass.config_entries.async_unload(entry.entry_id)
    runtime._evaluate.reset_mock()
    hass.states.async_set(entity, "unavailable")
    await hass.async_block_till_done(wait_background_tasks=True)
    runtime._evaluate.assert_not_awaited()
    runtime._write.assert_not_awaited()


async def test_own_pv_sensor_skips_missing_source_without_fabricating_energy(hass):
    chosen = selection(hass, batteries=1, pv=None)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}, data=chosen
    )
    entry = flow["result"]
    await hass.async_block_till_done()
    hass.states.async_set(entry.data["pv_power_entities"][0], "unavailable")
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entity = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_pv_energy")
    assert hass.states.get(entity).state == "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)
