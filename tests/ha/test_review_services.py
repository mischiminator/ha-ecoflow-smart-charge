"""Domain actions enforce user permissions without blocking internal automation."""

from unittest.mock import AsyncMock

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
    UnknownUser,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_native import mapping

from custom_components.ecoflow_smart_charge.const import DOMAIN


@pytest.fixture
async def controller(hass, enable_custom_integrations):
    entry = MockConfigEntry(domain=DOMAIN, data=mapping(hass))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.async_recalculate = AsyncMock()
    yield entry
    await hass.config_entries.async_unload(entry.entry_id)


async def test_read_only_user_cannot_recalculate(hass, controller, hass_read_only_user):
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "recalculate",
            {"config_entry_id": controller.entry_id},
            context=Context(user_id=hass_read_only_user.id),
            blocking=True,
        )
    controller.runtime_data.async_recalculate.assert_not_awaited()


async def test_unknown_user_cannot_recalculate(hass, controller):
    with pytest.raises(UnknownUser):
        await hass.services.async_call(
            DOMAIN,
            "recalculate",
            {"config_entry_id": controller.entry_id},
            context=Context(user_id="missing-user"),
            blocking=True,
        )
    controller.runtime_data.async_recalculate.assert_not_awaited()


async def test_admin_can_recalculate(hass, controller, hass_admin_user):
    await hass.services.async_call(
        DOMAIN,
        "recalculate",
        {"config_entry_id": controller.entry_id},
        context=Context(user_id=hass_admin_user.id),
        blocking=True,
    )
    controller.runtime_data.async_recalculate.assert_awaited_once()


async def test_internal_automation_can_recalculate(hass, controller):
    await hass.services.async_call(
        DOMAIN, "recalculate", {"config_entry_id": controller.entry_id}, blocking=True
    )
    controller.runtime_data.async_recalculate.assert_awaited_once()


async def test_standard_button_switch_off_and_shadow_actions_work(hass, controller):
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    for domain, action, key, extra in (
        ("button", "press", "recalculate", {}),
        ("switch", "turn_off", "master", {}),
        ("select", "select_option", "mode", {"option": "shadow"}),
    ):
        entity = registry.async_get_entity_id(domain, DOMAIN, f"{controller.entry_id}_{key}")
        await hass.services.async_call(
            domain, action, {"entity_id": entity, **extra}, blocking=True
        )
    controller.runtime_data.async_recalculate.assert_awaited_once()
    assert controller.options["master"] is False and controller.options["mode"] == "shadow"


@pytest.mark.parametrize("error", [ValueError, OSError, RuntimeError])
async def test_controller_errors_are_translated(hass, controller, error):
    controller.runtime_data.async_recalculate.side_effect = error("private source details")
    expected = ServiceValidationError if error is ValueError else HomeAssistantError
    with pytest.raises(expected) as raised:
        await hass.services.async_call(
            DOMAIN, "recalculate", {"config_entry_id": controller.entry_id}, blocking=True
        )
    assert raised.value.translation_domain == DOMAIN
    assert type(raised.value) is expected
    if error is ValueError:
        assert raised.value.translation_key == "controller_request_rejected"
        assert raised.value.translation_placeholders == {"error_type": error.__name__}
    else:
        assert raised.value.translation_key == "controller_action_failed"
    assert "private source details" not in str(raised.value)


@pytest.mark.parametrize("target", ["missing", "wrong-domain", "unloaded"])
async def test_unavailable_targets_have_translated_errors(hass, controller, target):
    target_id = target
    if target != "missing":
        other = MockConfigEntry(domain="other" if target == "wrong-domain" else DOMAIN)
        other.add_to_hass(hass)
        target_id = other.entry_id
    with pytest.raises(ServiceValidationError) as raised:
        await hass.services.async_call(
            DOMAIN, "recalculate", {"config_entry_id": target_id}, blocking=True
        )
    assert raised.value.translation_domain == DOMAIN
    assert raised.value.translation_key == "controller_unavailable"
    controller.runtime_data.async_recalculate.assert_not_awaited()
