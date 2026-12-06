"""Setup must not refresh an entry into an already owned physical reserve."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_native import mapping, selection

from custom_components.ecoflow_smart_charge.config_flow import resolve_selection
from custom_components.ecoflow_smart_charge.const import DOMAIN


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("legacy", [False, True])
async def test_setup_refuses_preexisting_overlapping_controller(hass, legacy):
    if legacy:
        data = mapping(hass)
    else:
        data, error = resolve_selection(hass, selection(hass, batteries=1))
        assert error is None
    owner = MockConfigEntry(domain=DOMAIN, data=data)
    owner.add_to_hass(hass)
    assert await hass.config_entries.async_setup(owner.entry_id)
    await hass.async_block_till_done()
    second = MockConfigEntry(domain=DOMAIN, data=data)
    second.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(second.entry_id)
    assert second.state is ConfigEntryState.SETUP_ERROR
    assert getattr(second, "runtime_data", None) is None
    assert await hass.config_entries.async_unload(owner.entry_id)
