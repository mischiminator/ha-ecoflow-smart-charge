"""Entry-scoped, actionable repairs; never modify a recovery journal."""

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .runtime import SmartChargeConfigEntry

ISSUE_KEYS = ("journal_blocked", "shadow_recovery", "source_conflict")


@callback
def async_set_issue(
    hass: HomeAssistant, entry: SmartChargeConfigEntry, key: str, active: bool
) -> None:
    issue_id = f"{entry.entry_id}_{key}"
    if not active:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        is_persistent=True,
        severity=ir.IssueSeverity.WARNING if key == "shadow_recovery" else ir.IssueSeverity.ERROR,
        translation_key=key,
        translation_placeholders={"controller": entry.title},
        data={"entry_id": entry.entry_id},
    )


@callback
def async_update_issues(hass: HomeAssistant, entry: SmartChargeConfigEntry) -> None:
    runtime = entry.runtime_data
    async_set_issue(hass, entry, "journal_blocked", runtime.journal.blocked)
    async_set_issue(
        hass,
        entry,
        "shadow_recovery",
        runtime.journal.record is not None and runtime.mode == "shadow",
    )


@callback
def async_remove_issues(hass: HomeAssistant, entry: SmartChargeConfigEntry) -> None:
    # shortcut: HA 2026.10 lacks entry-linked issues; use native linking when the minimum is raised.
    for key in ISSUE_KEYS:
        ir.async_delete_issue(hass, DOMAIN, f"{entry.entry_id}_{key}")
