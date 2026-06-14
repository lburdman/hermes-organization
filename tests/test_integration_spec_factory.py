from __future__ import annotations

from pathlib import Path

from hermes_organization.specs.service import SpecFactoryService


def test_complete_spec_workspace(tmp_path: Path) -> None:
    service = SpecFactoryService(root_dir=tmp_path)
    spec = service.create_spec("hermes-organization", "Model router", "Create a router")
    spec_dir = service.storage.project_specs_dir("hermes-organization") / spec.spec_id
    required = [
        "metadata.yaml",
        "brief.md",
        "research.md",
        "spec.md",
        "decisions.md",
        "acceptance.md",
        "plan.md",
        "tasks.md",
        "validation.json",
    ]
    for name in required:
        assert (spec_dir / name).exists()
    assert service.validate_spec(spec.spec_id, project_id="hermes-organization", spec_dir=spec_dir).valid is True
