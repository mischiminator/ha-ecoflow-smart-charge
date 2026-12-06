"""Bounded settings only; never physical reserve controls."""

from typing import cast

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import RuntimeEntity
from .runtime import SmartChargeConfigEntry
from .settings import SETTINGS

PARALLEL_UPDATES = 1


class SettingNumber(RuntimeEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, entry: SmartChargeConfigEntry, key: str) -> None:
        super().__init__(
            entry, "minimum_price_advantage" if key == "minimum_price_advantage_percent" else key
        )
        self.setting = key
        self.default, self._attr_native_min_value, self._attr_native_max_value = SETTINGS[key]
        self._attr_native_step = 0.01 if key in ("efficiency", "capacity_kwh") else 0.1
        if key == "minimum_price_advantage_percent":
            self._attr_native_unit_of_measurement = "%"

    @property
    def native_value(self) -> float:
        return cast(float, self.entry.options.get(self.setting, self.default))

    async def async_set_native_value(self, value: float) -> None:
        await self.runtime.async_request(self.runtime.async_set_setting(self.setting, value))


async def async_setup_entry(
    hass: HomeAssistant, entry: SmartChargeConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([SettingNumber(entry, key) for key in SETTINGS])
