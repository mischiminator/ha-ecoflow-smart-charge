"""Review regressions for pure planner boundaries and policy resolution."""

from dataclasses import replace
from datetime import date, timedelta

import pytest
from test_planner import valid_input

from custom_components.ecoflow_smart_charge.planner.core import (
    PricePoint,
    build_hourly_profile,
    decide,
)
from custom_components.ecoflow_smart_charge.planner.learning import PVLearningState, capture_probe
from custom_components.ecoflow_smart_charge.settings import effective_settings, merge_settings


def test_incomplete_profile_and_absent_prices_block_planning():
    value = valid_input()
    assert (
        decide(replace(value, profile=replace(value.profile, valid=False))).reason
        == "profile_invalid"
    )
    assert decide(replace(value, prices=())).reason == "price_gap"


@pytest.mark.parametrize("row", [{}, {"start": valid_input().now, "charges": None}])
def test_malformed_history_is_ignored_without_inventing_consumption(row):
    profile = build_hourly_profile([row])
    assert not profile.valid
    assert profile.samples_by_hour == (0,) * 24
    assert profile.house_by_hour == (0.0,) * 24


def test_priced_horizon_can_end_before_battery_coverage_is_complete():
    value = valid_input()
    result = decide(
        replace(
            value,
            prices=value.prices[:2],
            batteries=tuple(replace(b, reserve=50) for b in value.batteries),
        )
    )
    assert result.reason != "price_gap"
    assert 0 < result.coverage_fraction < 1
    assert result.coverage_kwh < result.target_ac_kwh


def test_complete_forecast_horizon_does_not_invent_additional_consumption():
    value = valid_input()
    result = decide(
        replace(
            value,
            profile=replace(value.profile, house_by_hour=(0.001,) * 24),
            batteries=tuple(replace(b, reserve=50) for b in value.batteries),
            prices=tuple(
                PricePoint(value.now + timedelta(minutes=15 * i), 10 if i == 0 else 30)
                for i in range(196)
            ),
        )
    )
    assert result.coverage_kwh == pytest.approx(195 * 0.001 / 4)
    assert 0 < result.coverage_fraction < 1
    assert result.reason == "net_saving_too_low"


def test_probe_cannot_reopen_an_already_learned_day_without_prior_probe():
    day = date(2026, 6, 2)
    state = PVLearningState((1, 1, 1), 1, None, None, day)
    assert capture_probe(state, day=day, forecast_kwh=4) is state
    assert capture_probe(state, day=date(2026, 6, 1), forecast_kwh=4) is state
    assert capture_probe(state, day=date(2026, 6, 3), forecast_kwh=4).probe_kwh == 4


@pytest.mark.parametrize("field", ["minimum_net_saving_ct", "minimum_price_advantage_percent"])
def test_simple_policy_rejects_simultaneous_numeric_threshold_write(field):
    options = {"settings_mode": "simple", "charging_policy": "balanced"}
    with pytest.raises(ValueError, match="invalid_setting"):
        merge_settings(options, {"settings_mode": "simple", field: 4})
    assert options == {"settings_mode": "simple", "charging_policy": "balanced"}
    updated = merge_settings(options, {field: 4})
    assert effective_settings(updated)[field] == 4
    assert updated["settings_mode"] == "advanced"
