"""Every native form field and exposed controller error has translated guidance."""

import json
from pathlib import Path

import pytest

from custom_components.ecoflow_smart_charge.config_flow import FIELDS

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("locale", ["strings.json", "translations/en.json", "translations/de.json"])
def test_every_config_and_options_field_has_description_and_service_errors(locale):
    component = ROOT / "custom_components/ecoflow_smart_charge"
    strings = json.loads((component / locale).read_text())
    for category in ("config", "options"):
        for step in strings[category]["step"].values():
            assert set(step["data_description"]) == set(step["data"])
            assert all(value.strip() for value in step["data_description"].values())
    assert set(strings["config"]["step"]["user"]["data_description"]) == set(FIELDS)
    assert strings["exceptions"]["controller_unavailable"]["message"]
    assert strings["exceptions"]["source_conflict"]["message"]
    assert "{error_type}" in strings["exceptions"]["controller_request_rejected"]["message"]


def test_removal_guidance_explains_restore_before_uninstall():
    readme = (ROOT / "README.md").read_text()
    section = readme.split("## Safe removal\n", 1)[1].split("\n## ", 1)[0]
    for required in ("Active", "Recovery pending", "journal", "Marketplace", "HACS", "Restart"):
        assert required in section
    assert "do not remove, disable, force-unload or uninstall" in section
