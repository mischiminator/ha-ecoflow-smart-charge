"""Actionable recovery repairs are entry-scoped and never discard safety state."""

import pytest
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_native import mapping

from custom_components.ecoflow_smart_charge.const import DOMAIN, STORE_VERSION

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


async def test_blocked_journal_creates_translated_nonfixable_repair(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="Test controller", data=mapping(hass))
    entry.add_to_hass(hass)
    store = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
    await store.async_save({"corrupt": "keep this evidence"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"{entry.entry_id}_journal_blocked")
    assert issue is not None and not issue.is_fixable and issue.is_persistent
    assert issue.translation_key == "journal_blocked"
    assert await store.async_load() == {"corrupt": "keep this evidence"}
    assert not await hass.config_entries.async_unload(entry.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue.issue_id) is not None
    entry.runtime_data.journal.blocked = False
    entry.runtime_data.notify()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue.issue_id) is None
    assert await entry.runtime_data.async_close()


async def test_pending_shadow_recovery_is_actionable_and_clears_when_active(hass):
    entry = MockConfigEntry(domain=DOMAIN, data=mapping(hass))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    runtime = entry.runtime_data
    originals = dict.fromkeys(entry.data["reserve_entities"], 11)
    await runtime.journal.async_capture_before_command(
        "test", originals, dict.fromkeys(originals, 60)
    )
    runtime.notify()
    issue_id = f"{entry.entry_id}_shadow_recovery"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    runtime.mode = "active"
    runtime.notify()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    assert runtime.journal.record is not None
    await runtime.journal.async_clear_after_readback()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_issues_survive_unload_but_are_removed_with_own_entry(hass):
    from custom_components.ecoflow_smart_charge.issues import async_set_issue

    entry = MockConfigEntry(domain=DOMAIN, data=mapping(hass))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    async_set_issue(hass, entry, "source_conflict", True)
    other = MockConfigEntry(domain=DOMAIN)
    other.add_to_hass(hass)
    async_set_issue(hass, other, "journal_blocked", True)
    issue_id = f"{entry.entry_id}_source_conflict"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    await hass.config_entries.async_remove(entry.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, f"{other.entry_id}_journal_blocked") is not None
    )
