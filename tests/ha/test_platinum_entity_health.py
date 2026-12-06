"""Unavailable sources never look live; local safety controls remain usable."""

import logging
from datetime import date
from types import SimpleNamespace

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import EntityCategory
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_manager_lifecycle import active_controller as active_controller  # noqa: PLC0414 - pytest fixture

from custom_components.ecoflow_smart_charge.const import DOMAIN
from custom_components.ecoflow_smart_charge.sensor import PlanSensor, PVEnergySensor
from custom_components.ecoflow_smart_charge.switch import MasterSwitch


def entry_with_no_plan():
    entry = MockConfigEntry(
        domain=DOMAIN, title="Controller", data={"pv_power_entities": ["sensor.pv"]}
    )
    entry.runtime_data = SimpleNamespace(
        reader=SimpleNamespace(input=None),
        journal=SimpleNamespace(full_marker_day=None, learning={"correction": 1}),
        mode="shadow",
        version="1.1.1",
    )
    return entry


def test_plans_are_unavailable_without_sources_but_status_and_controls_remain_available():
    entry = entry_with_no_plan()
    plan = PlanSensor(entry, "grid_kwh")
    assert not plan.available
    assert PlanSensor(entry, "corrected_forecast_kwh").native_value is None
    entry.runtime_data.reader.input = object()
    assert plan.available
    entry.runtime_data.reader.input = None
    assert PlanSensor(entry, "status").available
    assert PlanSensor(entry, "reason").available
    assert MasterSwitch(entry, "master").available


def test_pv_energy_is_unavailable_when_any_power_source_is_missing():
    sensor = PVEnergySensor(entry_with_no_plan())
    assert not sensor.available
    sensor.watts = 0
    assert sensor.available
    sensor.watts = None
    assert not sensor.available


def test_entity_metadata_distinguishes_configuration_and_diagnostics():
    from custom_components.ecoflow_smart_charge.button import RecalculateButton
    from custom_components.ecoflow_smart_charge.number import SettingNumber
    from custom_components.ecoflow_smart_charge.select import ModeSelect, SettingsSelect

    entry = entry_with_no_plan()
    assert MasterSwitch(entry, "master").entity_category is EntityCategory.CONFIG
    assert SettingNumber(entry, "efficiency").entity_category is EntityCategory.CONFIG
    assert ModeSelect(entry, "mode").entity_category is EntityCategory.CONFIG
    assert (
        SettingsSelect(entry, "settings_mode", ["simple", "advanced"]).entity_category
        is EntityCategory.CONFIG
    )
    assert RecalculateButton(entry, "recalculate").entity_category is EntityCategory.DIAGNOSTIC
    assert PlanSensor(entry, "grid_kwh").device_class is SensorDeviceClass.ENERGY
    assert PlanSensor(entry, "full_marker_day").entity_registry_enabled_default is False
    assert PlanSensor(entry, "avoided_price_ct").entity_registry_enabled_default is False
    assert PlanSensor(entry, "pv_correction").entity_registry_enabled_default is True
    assert MasterSwitch(entry, "master").device_info["manufacturer"]
    assert MasterSwitch(entry, "master").device_info["model"]


def test_solar_day_entities_use_native_dates():
    entry = entry_with_no_plan()
    entry.runtime_data.journal.full_marker_day = "2026-01-04"
    entry.runtime_data.reader.last_plan = SimpleNamespace(solar_day="2026-01-05")
    marker = PlanSensor(entry, "full_marker_day")
    solar = PlanSensor(entry, "solar_day")
    assert marker.device_class is solar.device_class is SensorDeviceClass.DATE
    assert marker.native_value == date(2026, 1, 4)
    assert solar.native_value == date(2026, 1, 5)


async def test_source_loss_and_recovery_are_logged_once(hass, active_controller, caplog):
    entry, _ = active_controller
    reader = entry.runtime_data.reader
    price = hass.states.get(entry.data["price_entity"])
    caplog.set_level(logging.INFO, logger="custom_components.ecoflow_smart_charge.reader")
    caplog.clear()
    hass.states.async_set(price.entity_id, "unavailable", dict(price.attributes))
    await hass.async_block_till_done()
    await entry.runtime_data.async_recalculate()
    await entry.runtime_data.async_recalculate()
    assert reader.error
    hass.states.async_set(price.entity_id, price.state, dict(price.attributes))
    await hass.async_block_till_done()
    await entry.runtime_data.async_recalculate()
    await entry.runtime_data.async_recalculate()
    assert reader.error is None
    records = [
        r for r in caplog.records if r.name == "custom_components.ecoflow_smart_charge.reader"
    ]
    assert sum("Cannot plan" in r.message for r in records) == 1
    assert sum("recovered" in r.message.lower() for r in records) == 1
    assert all(r.levelno == logging.INFO for r in records)
