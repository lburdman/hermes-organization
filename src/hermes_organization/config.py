from pathlib import Path
from typing import Any

import yaml


ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT_DIR / "config"
POLICIES_DIR = ROOT_DIR / "policies"


class ConfigurationError(RuntimeError):
    """Raised when an organization configuration file is invalid."""


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigurationError(f"Configuration file not found: {path}")

    try:
        with path.open("r", encoding="utf-8") as file:
            data = yaml.safe_load(file)
    except yaml.YAMLError as exc:
        raise ConfigurationError(f"Invalid YAML in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigurationError(f"Expected a YAML mapping in {path}")

    return data


def load_organization_config() -> dict[str, dict[str, Any]]:
    files = {
        "providers": CONFIG_DIR / "providers.yaml",
        "models": CONFIG_DIR / "models.yaml",
        "projects": CONFIG_DIR / "projects.yaml",
        "workflows": CONFIG_DIR / "workflows.yaml",
        "permissions": POLICIES_DIR / "permissions.yaml",
        "approvals": POLICIES_DIR / "approvals.yaml",
    }

    return {name: load_yaml(path) for name, path in files.items()}
