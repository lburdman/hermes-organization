from __future__ import annotations

from pathlib import Path

import pytest

from hermes_organization.specs.identifiers import build_spec_id, normalize_slug, is_valid_acceptance_id, is_valid_requirement_id, is_valid_spec_id
from hermes_organization.specs.service import SpecFactoryService
from hermes_organization.specs.state_machine import InvalidTransitionError, SpecStateMachine


@pytest.fixture()
def service(tmp_path: Path) -> SpecFactoryService:
    return SpecFactoryService(root_dir=tmp_path)


def test_slug_generation() -> None:
    assert normalize_slug("Model routing by task complexity, risk and cost") == "model-routing-by-task-complexity-risk-and-cost"


def test_spec_id_generation() -> None:
    assert build_spec_id(__import__("datetime").date(2026, 6, 13), 1, "Model router") == "SPEC-20260613-001-model-router"


def test_id_validation_helpers() -> None:
    assert is_valid_spec_id("SPEC-20260613-001-model-router")
    assert is_valid_requirement_id("REQ-001")
    assert is_valid_acceptance_id("AC-001")


def test_create_spec_and_validate(service: SpecFactoryService) -> None:
    spec = service.create_spec("hermes-organization", "Model router", "Create a router")
    spec_dir = service.storage.project_specs_dir("hermes-organization") / spec.spec_id
    assert (spec_dir / "metadata.yaml").exists()
    assert (spec_dir / "validation.json").exists()
    result = service.validate_spec(spec.spec_id, project_id="hermes-organization", spec_dir=spec_dir)
    assert result.valid is True


def test_project_validation_rejects_unknown_project(service: SpecFactoryService) -> None:
    with pytest.raises(Exception):
        service.create_spec("unknown", "Title", "Request")


def test_state_machine_transitions() -> None:
    sm = SpecStateMachine()
    assert sm.validate_transition("draft", "researching").to_state == "researching"
    with pytest.raises(InvalidTransitionError):
        sm.validate_transition("draft", "approved")
