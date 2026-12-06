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
