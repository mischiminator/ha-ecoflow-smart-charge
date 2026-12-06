"""Reconfiguration reloads source data through the registered update listener."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_native import selection

from custom_components.ecoflow_smart_charge.config_flow import resolve_selection
from custom_components.ecoflow_smart_charge.const import DOMAIN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


@pytest.mark.parametrize("loaded", [True, False])
async def test_reconfigure_reloads_loaded_and_unloaded_entries_without_deprecated_helper(
    hass, loaded, caplog
):
    chosen = selection(hass, batteries=1)
    data, error = resolve_selection(hass, chosen)
    assert error is None
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    original_runtime = None
    if loaded:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        original_runtime = entry.runtime_data
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    changed = {key: value for key, value in chosen.items() if key != "pv_entity"}
    result = await hass.config_entries.flow.async_configure(form["flow_id"], changed)
    assert result["type"] == "abort" and result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.runtime_data is not original_runtime
    assert "pv_entity" not in entry.data
    assert entry.runtime_data.reader.data["pv_entity"]
    assert "has an update listener and should use it for scheduling a reload" not in caplog.text
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_source_data_updates_reload_but_option_updates_apply_in_place(hass):
    data, error = resolve_selection(hass, selection(hass, batteries=1))
    assert error is None
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    original = entry.runtime_data
    hass.config_entries.async_update_entry(entry, options={"charging_policy": "protect_battery"})
    await hass.async_block_till_done()
    assert entry.runtime_data is original
    hass.config_entries.async_update_entry(entry, data={**entry.data, "name": "Updated"})
    await hass.async_block_till_done()
    assert entry.runtime_data is not original and original.closed
    assert await hass.config_entries.async_unload(entry.entry_id)
