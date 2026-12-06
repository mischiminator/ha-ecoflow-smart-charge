"""Ownership survives entity renames; native forms retain safe recovery paths."""

from __future__ import annotations

import pytest
import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_config_flow import submit
from test_native import mapping, selection

from custom_components.ecoflow_smart_charge.config_flow import (
    EcoFlowSmartChargeConfigFlow,
    mapping_schema,
    resolve_selection,
    source_conflict,
    suggestions,
    tibber_homes,
    validate_mapping,
    validate_settings,
)
from custom_components.ecoflow_smart_charge.const import DOMAIN, STORE_VERSION
from custom_components.ecoflow_smart_charge.settings import SETTINGS
from custom_components.ecoflow_smart_charge.storage import PersistentSessionStore

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


@pytest.mark.parametrize("reconfigure", [False, True], ids=["add", "reconfigure"])
async def test_renamed_reserve_does_not_release_battery_ownership(hass, reconfigure):
    chosen = selection(hass, batteries=1)
    created = await submit(hass, chosen)
    owner = created["result"]
    await hass.async_block_till_done()
    old_reserve = owner.data["reserve_entities"][0]
    er.async_get(hass).async_update_entity(old_reserve, new_entity_id="number.renamed_reserve")
    hass.states.async_set("number.renamed_reserve", "11", {"unit_of_measurement": "%"})
    assert owner.data["reserve_entities"] == [old_reserve]

    if reconfigure:
        other = (await submit(hass, selection(hass, prefix="OTHER", batteries=1)))["result"]
        await hass.async_block_till_done()
        original = dict(other.data)
        flow = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "reconfigure", "entry_id": other.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], chosen)
        assert dict(other.data) == original
        assert await hass.config_entries.async_unload(other.entry_id)
    else:
        result = await submit(hass, chosen)
    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"
    assert owner.data["reserve_entities"] == [old_reserve]
    assert await hass.config_entries.async_unload(owner.entry_id)


@pytest.mark.parametrize(
    "existing,chosen,conflict",
    [
        ({"battery_devices": ["battery"]}, {"battery_devices": ["battery"]}, True),
        ({"reserve_entities": ["number.reserve"]}, {"reserve_entities": ["number.reserve"]}, True),
        ({"battery_devices": ["other"]}, {"battery_devices": ["battery"]}, False),
        ({}, {}, False),
    ],
)
async def test_source_conflict_checks_domain_and_excludes_only_requested_entry(
    hass, existing, chosen, conflict
):
    assert source_conflict(hass, chosen) is False
    unrelated = MockConfigEntry(domain="other_integration", data=chosen)
    unrelated.add_to_hass(hass)
    assert source_conflict(hass, chosen) is False
    entry = MockConfigEntry(domain=DOMAIN, data=existing)
    entry.add_to_hass(hass)
    assert source_conflict(hass, chosen) is conflict
    assert source_conflict(hass, chosen, exclude_entry_id=entry.entry_id) is False
    assert source_conflict(hass, chosen, exclude_entry_id="another_entry") is conflict


@pytest.mark.parametrize(
    "key,value,error",
    [
        ("capacity_kwh", True, "invalid_setting"),
        ("capacity_kwh", "1.92", "invalid_setting"),
        ("capacity_kwh", float("nan"), "invalid_setting"),
        ("capacity_kwh", float("inf"), "invalid_setting"),
        ("capacity_kwh", 0, "invalid_setting"),
        ("capacity_kwh", 101, "invalid_setting"),
        ("master", "on", "invalid_master"),
        ("mode", "armed", "invalid_mode"),
        ("settings_mode", [], "invalid_setting"),
        ("charging_policy", "unknown", "invalid_setting"),
        ("unexpected", 1, "unknown_setting"),
    ],
)
def test_settings_reject_invalid_internal_input(key, value, error):
    with pytest.raises(ValueError, match=f"^{error}$"):
        validate_settings({key: value})


def test_settings_accept_inclusive_bounds_and_copy_values():
    for boundary in (1, 2):
        values = {key: spec[boundary] for key, spec in SETTINGS.items()}
        values.update(
            master=False, mode="shadow", settings_mode="simple", charging_policy="balanced"
        )
        assert validate_settings(values) == values
        assert validate_settings(values) is not values


@pytest.mark.parametrize(
    "case,error",
    [
        ("empty_tariff", "source_invalid"),
        ("duplicate_energy", "source_invalid"),
        ("missing_state", "source_invalid"),
        ("unknown", "source_invalid"),
        ("unavailable", "source_invalid"),
        ("energy_unit", "unit_invalid"),
        ("reserve_unit", "unit_invalid"),
        ("reserve_range", "unit_invalid"),
        ("reserve_non_numeric", "source_invalid"),
        ("price_unit", "unit_invalid"),
        ("missing_key", "source_invalid"),
        ("wrong_tariff_type", "source_invalid"),
        ("wrong_mapping_type", "source_invalid"),
    ],
)
async def test_mapping_validation_explains_bad_sources(hass, case, error):
    data = mapping(hass)
    assert validate_mapping(hass, data) is None
    if case == "empty_tariff":
        data["tariff_key"] = "  "
    elif case == "duplicate_energy":
        data["pv_entity"] = data["grid_energy_entity"]
    elif case == "missing_state":
        hass.states.async_remove(data["sun_entity"])
    elif case in ("unknown", "unavailable"):
        hass.states.async_set(data["sun_entity"], case)
    elif case == "energy_unit":
        hass.states.async_set(data["forecast_today_entity"], "1", {"unit_of_measurement": "W"})
    elif case.startswith("reserve_"):
        value, unit = {
            "reserve_unit": ("11", "kWh"),
            "reserve_range": ("101", "%"),
            "reserve_non_numeric": ("invalid", "%"),
        }[case]
        hass.states.async_set(data["reserve_entities"][0], value, {"unit_of_measurement": unit})
    elif case == "price_unit":
        hass.states.async_set(data["price_entity"], "0.1", {"unit_of_measurement": "USD/kWh"})
    elif case == "missing_key":
        del data["sun_entity"]
    elif case == "wrong_tariff_type":
        data["tariff_key"] = 42
    else:
        data["soc_entities"] = None
    assert validate_mapping(hass, data) == error


@pytest.mark.parametrize("devices", [[], ["same", "same"], [str(i) for i in range(11)]])
async def test_selection_rejects_empty_duplicate_or_excess_batteries(hass, devices):
    assert resolve_selection(hass, {"battery_devices": devices}) == (None, "battery_count_invalid")


async def test_selection_missing_required_pick_reports_form_error(hass):
    assert resolve_selection(hass, {"battery_devices": ["missing"]}) == (
        None,
        "device_entities_missing",
    )


async def test_tibber_homes_sorted_and_editable_when_suggestion_service_fails(hass):
    assert await tibber_homes(hass) == []

    async def get_prices(call):
        return {"prices": {"Z home": {}, "A home": {}}}

    hass.services.async_register(
        "tibber", "get_prices", get_prices, supports_response=SupportsResponse.ONLY
    )
    assert await tibber_homes(hass) == ["A home", "Z home"]
    chosen = selection(hass, batteries=1)
    assert mapping_schema(["A home"])(chosen)["tariff_key"] == "Synthetic"
    with pytest.raises(vol.Invalid):
        mapping_schema()(dict(chosen, battery_devices="not_a_list"))


async def test_suggestions_do_not_select_too_many_batteries_or_ambiguous_providers(hass):
    selection(hass, batteries=11)
    selection(hass, prefix="OTHER", batteries=1)
    homes, suggested = await suggestions(hass)
    assert homes == []
    assert "battery_devices" not in suggested
    assert "meter_device" not in suggested
    assert "forecast_entry" not in suggested
    assert "prices_entry" not in suggested
    assert "tariff_key" not in suggested


@pytest.mark.parametrize("journal_state", ["empty", "pending", "blocked"])
async def test_unloaded_reconfigure_reads_persisted_recovery_before_showing_form(
    hass, journal_state
):
    chosen = selection(hass, batteries=1)
    data, error = resolve_selection(hass, chosen)
    assert error is None
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    store = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
    if journal_state == "blocked":
        await store.async_save({"corrupt": "keep this recovery evidence"})
    elif journal_state == "pending":
        journal = PersistentSessionStore(store)
        reserve = data["reserve_entities"][0]
        await journal.async_capture_before_command("pending", {reserve: 11}, {reserve: 60})
    before = await store.async_load()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    if journal_state == "empty":
        assert result["type"] == "form"
        assert result["step_id"] == "reconfigure"
    else:
        assert result["type"] == "abort"
        assert result["reason"] == "recovery_pending"
    assert await store.async_load() == before
    assert dict(entry.data) == data


async def test_reconfigure_recovers_after_invalid_input_and_clears_optional_pv(hass):
    chosen = selection(hass, batteries=1)
    entry = (await submit(hass, chosen))["result"]
    await hass.async_block_till_done()
    original = dict(entry.data)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
    )
    invalid = {**chosen, "battery_devices": []}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], invalid)
    assert result["errors"] == {"base": "battery_count_invalid"}
    assert dict(entry.data) == original
    updated = {key: value for key, value in chosen.items() if key != "pv_entity"}
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**updated, "name": "Renamed controller"}
    )
    assert result["type"] == "abort"
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert "pv_entity" not in entry.data
    assert entry.data["name"] == "Renamed controller"
    assert entry.data["battery_devices"] == chosen["battery_devices"]
    assert entry.runtime_data.reader.data["pv_entity"]
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("mode", ["simple", "advanced"])
async def test_options_defensive_validation_and_recovery_preserve_saved_settings(hass, mode):
    entry = MockConfigEntry(domain=DOMAIN, options={"minimum_net_saving_ct": 8.5})
    entry.add_to_hass(hass)
    flow = EcoFlowSmartChargeConfigFlow.async_get_options_flow(entry)
    flow.hass = hass
    flow.handler = entry.entry_id
    # Direct step calls also exercise validation that HA's selector schema normally rejects first.
    result = await flow.async_step_init({"settings_mode": mode, "master": True})
    assert result["errors"] == {"base": "invalid_setting"}
    result = await flow.async_step_init({"settings_mode": mode})
    assert result["step_id"] == "settings"
    fields = {str(key) for key in result["data_schema"].schema}
    if mode == "simple":
        assert fields == {"master", "mode", "charging_policy"}
    else:
        assert fields == {"master", "mode", *SETTINGS}
    result = await flow.async_step_settings({"unexpected": True})
    assert result["errors"] == {"base": "unknown_setting"}
    result = await flow.async_step_settings({"master": "on"})
    assert result["errors"] == {"base": "invalid_master"}
    result = await flow.async_step_settings({"mode": "active", "master": True})
    assert result["type"] == "create_entry"
    assert result["data"] == {
        "minimum_net_saving_ct": 8.5,
        "settings_mode": mode,
        "mode": "active",
        "master": True,
    }
    assert dict(entry.options) == {"minimum_net_saving_ct": 8.5}
