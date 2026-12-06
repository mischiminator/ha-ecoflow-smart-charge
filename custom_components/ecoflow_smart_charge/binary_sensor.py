"""Fail-closed runtime indicators."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import RuntimeEntity
from .runtime import SmartChargeConfigEntry

PARALLEL_UPDATES = 0

KEYS = (
    "shadow_active",
    "recovery_pending",
    "session_active",
    "sources_valid",
    "permission",
)


class GateSensor(RuntimeEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool:
        gate = self.runtime.last_snapshot or {}
        if self.key == "session_active":
            return (
                self.runtime.journal.record is not None
                and self.runtime.journal.record.phase
                in ("charging", "charge_pending", "intent_persisted")
            )
        if self.key == "shadow_active":
            return self.runtime.mode == "shadow"
        if self.key == "recovery_pending":
            return self.runtime.journal.record is not None or self.runtime.journal.blocked
        if self.key == "sources_valid":
            return bool(gate.get("valid"))
        return bool(gate.get("allowed") and gate.get("valid") and gate.get("master"))


async def async_setup_entry(
    hass: HomeAssistant, entry: SmartChargeConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([GateSensor(entry, key) for key in KEYS])
