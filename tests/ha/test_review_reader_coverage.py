"""Synthetic HA boundary regressions for damaged and unavailable source data."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from test_source_pipeline import data_states

from custom_components.ecoflow_smart_charge.const import DOMAIN
from custom_components.ecoflow_smart_charge.reader import (
    SourceReader,
    join_statistics,
    leader_reserve,
    parse_prices,
    read_daily_pv,
)
from custom_components.ecoflow_smart_charge.sources import SourceMissing, _entry_entity
from custom_components.ecoflow_smart_charge.storage import PersistentSessionStore


@pytest.mark.parametrize("value", ["not-a-number", "NaN", "0", "unavailable"])
async def test_invalid_leader_load_cannot_select_a_writer(hass, freezer, value):
    freezer.move_to("2026-06-02T12:00:00+00:00")
    now = datetime.now(UTC)
    hass.states.async_set("sensor.load", value)
    assert (
        leader_reserve(
            hass,
            {"sys_load_entities": ["sensor.load"], "reserve_entities": ["number.reserve"]},
            now,
        )
        is None
    )


async def test_naive_tariff_timestamp_is_rejected():
    with pytest.raises(ValueError, match="naive_price"):
        parse_prices(
            {"prices": {"home": [{"start_time": "2026-06-02T12:00:00", "price": 0.1}]}}, "home"
        )


@pytest.mark.parametrize(
    "bad", [{}, {"start": "bad", "change": 1}, {"start": 0, "change": float("inf")}]
)
def test_invalid_statistics_row_is_not_zero_filled(bad):
    keys = ["sensor.grid", "sensor.pv", "sensor.charge", "sensor.discharge"]
    raw = {key: [{"start": 0, "change": 1}] for key in keys}
    raw[keys[0]] = [bad]
    assert join_statistics(raw, keys, UTC) == []


async def test_daily_pv_excludes_duplicate_invalid_and_out_of_period_rows(hass):
    start = datetime(2026, 6, 2, tzinfo=UTC)
    stamp = start.timestamp()
    rows = [
        {"start": stamp - 3600, "change": 8},
        {"start": stamp + 86400, "change": 8},
        {"start": stamp, "change": 1},
        {"start": stamp, "change": 2},
        {"start": stamp + 3600, "change": 3},
        {"start": stamp + 7200, "change": -1},
        {"start": "bad", "change": 1},
        {},
    ]
    with patch(
        "custom_components.ecoflow_smart_charge.reader.hourly_changes",
        return_value={"sensor.pv": rows},
    ):
        assert await read_daily_pv(hass, "sensor.pv", start, start + timedelta(days=1)) == (3, 1)


async def test_reader_rejects_wrong_units_and_converts_wh(hass):
    reader = SourceReader(hass, MockConfigEntry(domain=DOMAIN), PersistentSessionStore(None))
    now = datetime.now(UTC)
    hass.states.async_set("sensor.energy", "2500", {"unit_of_measurement": "Wh"})
    assert reader.numeric("sensor.energy", now, None, units={"kWh", "Wh"}) == 2.5
    with pytest.raises(ValueError, match="source_unit_invalid"):
        reader.numeric("sensor.energy", now, None, units={"%"})


@pytest.mark.parametrize(
    "entity,state",
    [
        ("binary_sensor.window", "unknown"),
        ("sun.test", "unknown"),
        ("binary_sensor.window", None),
        ("sun.test", None),
    ],
)
async def test_unknown_window_or_sun_blocks_charge(hass, freezer, entity, state):
    freezer.move_to("2026-06-02T12:00:00+00:00")
    now = datetime.now(UTC)
    data = data_states(hass, now)
    if state is None:
        hass.states.async_remove(entity)
    else:
        hass.states.async_set(entity, state)
    reader = SourceReader(
        hass, MockConfigEntry(domain=DOMAIN, data=data), PersistentSessionStore(None)
    )
    reader.history_day = now.date()
    reader.prices_fetched = now
    with patch("custom_components.ecoflow_smart_charge.reader.dt_util.now", return_value=now):
        gate = await reader.refresh()
    assert gate["detail"] == "ValueError: unknown_window_or_sun"
    assert not gate["valid"] and not gate["allowed"]
    assert reader.input is None and reader.last_plan is None


async def test_cent_price_and_session_originals_are_used_without_reserve_readback(hass, freezer):
    freezer.move_to("2026-06-02T12:00:00+00:00")
    now = datetime.now(UTC)
    data = data_states(hass, now)
    hass.states.async_set("sensor.price", "10", {"unit_of_measurement": "ct/kWh"})
    journal = PersistentSessionStore(AsyncMock())
    await journal.async_capture_before_command(
        "review",
        dict.fromkeys(data["reserve_entities"], 13),
        dict.fromkeys(data["reserve_entities"], 100),
    )
    for entity in data["reserve_entities"]:
        hass.states.async_remove(entity)
    reader = SourceReader(hass, MockConfigEntry(domain=DOMAIN, data=data), journal)
    reader.history_day = now.date()
    reader.prices_fetched = now
    with patch("custom_components.ecoflow_smart_charge.reader.dt_util.now", return_value=now):
        gate = await reader.refresh()
    assert "detail" not in gate
    assert reader.input.current_price_ct == 10
    assert [b.reserve for b in reader.input.batteries] == [13] * 3
    assert gate["targets"] == {}
    assert not gate["valid"]


@pytest.mark.parametrize("disabled", [False, True])
async def test_provider_missing_or_disabled_entity_is_not_a_valid_source(hass, disabled):
    registry = er.async_get(hass)
    if disabled:
        registry.async_get_or_create(
            "sensor",
            "forecast_solar",
            "forecast_energy_production_today",
            disabled_by=er.RegistryEntryDisabler.USER,
        )
    with pytest.raises(SourceMissing, match="energy_production_today"):
        _entry_entity(registry, "forecast_solar", "forecast", "sensor", "energy_production_today")
