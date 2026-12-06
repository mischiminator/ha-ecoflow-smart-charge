"""Recalculation uses the same runtime gatekeeper as timers and services."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .entity import RuntimeEntity
from .runtime import SmartChargeConfigEntry

PARALLEL_UPDATES = 1


class RecalculateButton(RuntimeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_press(self):
        await self.runtime.async_request(self.runtime.async_recalculate())


async def async_setup_entry(hass, entry: SmartChargeConfigEntry, async_add_entities):
    async_add_entities([RecalculateButton(entry, "recalculate")])
