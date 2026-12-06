"""Keep the complete integration in the strict local and CI gate."""

import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_strict_typing_covers_every_integration_module():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["mypy"]
    assert config["strict"] is True
    assert config["files"] == ["custom_components/ecoflow_smart_charge"]
    assert not config.get("exclude")
    assert not config.get("exclude_gitignore", False)
    assert config.get("follow_imports", "normal") == "normal"
    assert not config.get("overrides")
    assert not config.get("ignore_missing_imports", False)
    assert not config.get("ignore_errors", False)
    assert not config.get("disable_error_code")
    workflow = yaml.safe_load((ROOT / ".github/workflows/validate.yml").read_text())
    assert any(
        step.get("run") == "python -m mypy --strict" for step in workflow["jobs"]["tests"]["steps"]
    )
