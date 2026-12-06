"""Persistent master permission, initially off; no hardware bypass."""

from typing import Any, cast

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import RuntimeEntity
from .runtime import SmartChargeConfigEntry

PARALLEL_UPDATES = 1


class MasterSwitch(RuntimeEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        return cast(bool, self.entry.options.get("master", False))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.runtime.async_request(self.runtime.async_set_setting("master", True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.runtime.async_request(self.runtime.async_set_setting("master", False))


async def async_setup_entry(
    hass: HomeAssistant, entry: SmartChargeConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([MasterSwitch(entry, "master")])
