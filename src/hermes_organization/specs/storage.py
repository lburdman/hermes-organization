from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from hermes_organization.config import ConfigurationError, CONFIG_DIR, load_yaml


@dataclass(slots=True)
class OrganizationContext:
    root_dir: Path
    projects_dir: Path
    config: dict[str, dict[str, Any]]


class SpecStorageError(RuntimeError):
    pass


class SpecStorage:
    def __init__(self, root_dir: Path | None = None):
        self.root_dir = Path(root_dir) if root_dir else CONFIG_DIR.parent
        self.projects_dir = self.root_dir / "projects"

    def load_context(self) -> OrganizationContext:
        config = {
            "projects": load_yaml(CONFIG_DIR / "projects.yaml"),
            "workflows": load_yaml(CONFIG_DIR / "workflows.yaml"),
        }
        return OrganizationContext(self.root_dir, self.projects_dir, config)

    def project_specs_dir(self, project_id: str) -> Path:
        return self.projects_dir / project_id / "specs"

    def ensure_project_registered(self, project_id: str, config: dict[str, dict[str, Any]]) -> dict[str, Any]:
        projects = config["projects"].get("projects", {})
        if project_id not in projects:
            raise ConfigurationError(f"Unknown project: {project_id}")
        return projects[project_id]

    def read_yaml(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            raise SpecStorageError(f"Missing file: {path}")
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
        if not isinstance(data, dict):
            raise SpecStorageError(f"Expected mapping in {path}")
        return data
