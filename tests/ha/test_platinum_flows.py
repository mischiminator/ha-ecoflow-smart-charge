"""Native flow fields, same-flow error recovery and legacy identity preservation."""

import pytest
from homeassistant.helpers import entity_registry as er
from test_config_flow import submit
from test_native import selection

from custom_components.ecoflow_smart_charge.const import DOMAIN
from custom_components.ecoflow_smart_charge.sources import resolve

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


async def test_setup_uses_ha_rename_instead_of_asking_for_a_name(hass):
    chosen = selection(hass, batteries=1)
    chosen.pop("name", None)
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert "name" not in {str(key) for key in form["data_schema"].schema}
    result = await hass.config_entries.flow.async_configure(form["flow_id"], chosen)
    entry = result["result"]
    assert entry.title == "EcoFlow Smart Charge"
    assert entry.unique_id is None  # Ownership is enforced by stable battery device IDs.
    assert "name" not in entry.data
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("source", ["user", "reconfigure"])
@pytest.mark.parametrize("failure", ["battery_count", "missing_entity", "source_state", "unit"])
async def test_native_flow_recovers_on_the_same_flow(hass, source, failure):
    chosen = selection(hass, batteries=1)
    chosen.pop("name", None)
    entry = None
    context = {"source": source}
    if source == "reconfigure":
        entry = (await submit(hass, chosen))["result"]
        await hass.async_block_till_done()
        hass.config_entries.async_update_entry(
            entry, title="My existing controller", data={**entry.data, "name": "Legacy label"}
        )
        await hass.async_block_till_done()
        original = dict(entry.data)
        context["entry_id"] = entry.entry_id
    form = await hass.config_entries.flow.async_init(DOMAIN, context=context)
    assert "name" not in {str(key) for key in form["data_schema"].schema}
    data = resolve(hass, chosen)
    invalid = dict(chosen)
    registry = er.async_get(hass)
    entity_id = data["reserve_entities"][0]
    if failure == "battery_count":
        invalid["battery_devices"] = []
        error = "battery_count_invalid"
    elif failure == "missing_entity":
        registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
        error = "device_entities_missing"
    else:
        hass.states.async_set(
            entity_id,
            "unavailable" if failure == "source_state" else "11",
            {"unit_of_measurement": "W" if failure == "unit" else "%"},
        )
        error = "source_invalid" if failure == "source_state" else "unit_invalid"
    failed = await hass.config_entries.flow.async_configure(form["flow_id"], invalid)
    assert failed["type"] == "form"
    assert failed["errors"] == {"base": error}
    if entry:
        assert dict(entry.data) == original
    if failure == "missing_entity":
        registry.async_update_entity(entity_id, disabled_by=None)
    hass.states.async_set(entity_id, "11", {"unit_of_measurement": "%"})
    result = await hass.config_entries.flow.async_configure(form["flow_id"], chosen)
    if entry:
        assert result["reason"] == "reconfigure_successful"
        assert entry.title == "My existing controller"
        assert entry.data["name"] == "Legacy label"
        assert entry.data["battery_devices"] == original["battery_devices"]
    else:
        assert result["type"] == "create_entry"
        entry = result["result"]
    assert entry.unique_id is None
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
