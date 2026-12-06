"""Controller mode: shadow plans only, active controls the reserves."""

from collections.abc import Iterable
from typing import Literal, cast

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .config_flow import MODES
from .entity import RuntimeEntity
from .runtime import SmartChargeConfigEntry
from .settings import CHARGING_POLICIES, SETTINGS_MODES, effective_settings

PARALLEL_UPDATES = 1


class ModeSelect(RuntimeEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options: list[str] = list(MODES)  # noqa: RUF012 - HA types this as an instance attribute

    @property
    def current_option(self) -> str:
        return self.runtime.mode

    async def async_select_option(self, option: str) -> None:
        await self.runtime.async_request(self.runtime.async_set_setting("mode", option))
        if option == "active":
            await self.runtime.async_request(self.runtime.async_recalculate())


class SettingsSelect(RuntimeEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        entry: SmartChargeConfigEntry,
        key: Literal["settings_mode", "charging_policy"],
        choices: Iterable[str],
    ) -> None:
        super().__init__(entry, key)
        self._attr_options = list(choices)

    @property
    def current_option(self) -> str:
        return effective_settings(self.entry.options)[
            cast(Literal["settings_mode", "charging_policy"], self.key)
        ]

    async def async_select_option(self, option: str) -> None:
        await self.runtime.async_request(self.runtime.async_set_setting(self.key, option))


async def async_setup_entry(
    hass: HomeAssistant, entry: SmartChargeConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        [
            ModeSelect(entry, "mode"),
            SettingsSelect(entry, "settings_mode", SETTINGS_MODES),
            SettingsSelect(entry, "charging_policy", CHARGING_POLICIES),
        ]
    )
