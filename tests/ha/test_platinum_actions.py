"""User actions report failures without weakening the background safety runtime."""

from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_manager_lifecycle import active_controller as active_controller  # noqa: PLC0414 - pytest fixture
from test_native import mapping

from custom_components.ecoflow_smart_charge.const import DOMAIN


@pytest.fixture
async def controller(hass, enable_custom_integrations):
    entry = MockConfigEntry(domain=DOMAIN, data=mapping(hass))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    yield entry
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    "error", [ValueError, TypeError, OSError, RuntimeError, HomeAssistantError]
)
async def test_user_action_errors_have_correct_translated_exception_class(controller, error):
    runtime = controller.runtime_data
    operation = AsyncMock(side_effect=error("private backend detail"))
    expected = ServiceValidationError if error in (ValueError, TypeError) else HomeAssistantError
    with pytest.raises(expected) as raised:
        await runtime.async_request(operation())
    assert type(raised.value) is expected
    assert raised.value.translation_domain == DOMAIN
    assert raised.value.translation_key
    assert "private backend detail" not in str(raised.value)


@pytest.mark.parametrize("failure", ["device_command_failed", "invalid_command_targets"])
async def test_user_action_reports_runtime_transport_failure(controller, failure):
    runtime = controller.runtime_data

    async def failed_command():
        runtime.last_error = failure

    with pytest.raises(HomeAssistantError) as raised:
        await runtime.async_request(failed_command())
    assert raised.value.translation_key == failure


@pytest.mark.parametrize("setting", [False, True])
async def test_successful_request_does_not_replay_stale_failure(controller, setting):
    runtime = controller.runtime_data
    runtime.last_error = "device_command_failed"
    operation = (
        runtime.async_set_setting("efficiency", 0.85) if setting else runtime.async_recalculate()
    )
    await runtime.async_request(operation)
    assert runtime.last_error is None


async def test_entity_control_maps_invalid_setting_instead_of_leaking_value_error(hass, controller):
    from custom_components.ecoflow_smart_charge.number import SettingNumber

    number = SettingNumber(controller, "efficiency")
    with pytest.raises(ServiceValidationError):
        await number.async_set_native_value(float("nan"))


async def test_real_transport_failure_reaches_button_but_keeps_recovery_journal(
    hass, freezer, active_controller
):
    from homeassistant.helpers import entity_registry as er

    entry, _ = active_controller
    runtime = entry.runtime_data
    originals = dict(runtime.journal.record.reserves_before)
    runtime._write = AsyncMock(side_effect=HomeAssistantError("synthetic transport failure"))
    freezer.tick(31)
    button = er.async_get(hass).async_get_entity_id(
        "button", DOMAIN, f"{entry.entry_id}_recalculate"
    )
    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert raised.value.translation_key == "device_command_failed"
    assert runtime.journal.record.reserves_before == originals
    # Background ticks retain retry/recovery state without throwing user-action errors.
    freezer.tick(31)
    await runtime.async_recalculate()
    assert runtime.last_error == "device_command_failed"
    assert runtime.journal.record.reserves_before == originals


@pytest.mark.parametrize("control", ["permission", "shadow"])
async def test_failed_stop_reports_error_and_persists_safe_choice(
    hass, freezer, active_controller, control
):
    from homeassistant.helpers import entity_registry as er

    entry, _ = active_controller
    runtime = entry.runtime_data
    originals = dict(runtime.journal.record.reserves_before)
    runtime._write = AsyncMock(side_effect=OSError("synthetic transport failure"))
    freezer.tick(31)
    if control == "permission":
        platform, service, key = "switch", "turn_off", "master"
        data = {}
    else:
        platform, service, key = "select", "select_option", "mode"
        data = {"option": "shadow"}
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    with pytest.raises(HomeAssistantError) as raised:
        await hass.services.async_call(
            platform, service, {"entity_id": entity_id, **data}, blocking=True
        )
    assert raised.value.translation_key == "device_command_failed"
    assert runtime.journal.record.reserves_before == originals
    assert runtime.journal.record.phase == "restore_pending"
    if control == "permission":
        assert entry.options["master"] is False
    else:
        assert entry.options["mode"] == runtime.mode == "shadow"
