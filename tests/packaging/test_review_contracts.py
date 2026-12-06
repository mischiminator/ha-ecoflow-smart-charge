"""Integration metadata declares runtime typing and platform concurrency explicitly."""

import importlib

import pytest
from homeassistant.config_entries import ConfigEntry


@pytest.mark.parametrize(
    "platform,parallel",
    [
        ("sensor", 0),
        ("binary_sensor", 0),
        ("number", 1),
        ("button", 1),
        ("select", 1),
        ("switch", 1),
    ],
)
def test_platform_parallelism_is_explicit(platform, parallel):
    module = importlib.import_module(f"custom_components.ecoflow_smart_charge.{platform}")
    assert module.PARALLEL_UPDATES == parallel


def test_runtime_config_entry_alias_identifies_runtime_type():
    from custom_components.ecoflow_smart_charge.runtime import Runtime, SmartChargeConfigEntry

    assert SmartChargeConfigEntry.__value__ == ConfigEntry[Runtime]
