from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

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


def _spec_with_history(service: SpecFactoryService, lines: list[str] | None, status: str | None = None) -> tuple[str, Path]:
    spec = service.create_spec("hermes-organization", "History check", "Check history")
    spec_dir = service.storage.project_specs_dir("hermes-organization") / spec.spec_id
    if status is not None:
        metadata = yaml.safe_load((spec_dir / "metadata.yaml").read_text(encoding="utf-8"))
        metadata["status"] = status
        (spec_dir / "metadata.yaml").write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")
    history = spec_dir / "state-history.jsonl"
    if lines is None:
        history.unlink()
    else:
        history.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return spec.spec_id, spec_dir


def _entry(state: str) -> str:
    return json.dumps({"state": state, "at": "2026-01-01T00:00:00+00:00", "actor": "human", "note": ""})


def _history_check(result) -> dict:
    return next(check for check in result.checks if check["name"] == "history")


def _validate(service: SpecFactoryService, spec_id: str, spec_dir: Path):
    return service.validate_spec(spec_id, project_id="hermes-organization", spec_dir=spec_dir)


def test_history_valid(service: SpecFactoryService) -> None:
    spec_id, spec_dir = _spec_with_history(service, [_entry("draft"), _entry("researching")], status="researching")
    result = _validate(service, spec_id, spec_dir)
    assert result.errors == []
    assert result.warnings == []
    assert _history_check(result) == {"name": "history", "passed": True}


def test_history_impossible_transition(service: SpecFactoryService) -> None:
    spec_id, spec_dir = _spec_with_history(service, [_entry("draft"), _entry("approved")], status="approved")
    result = _validate(service, spec_id, spec_dir)
    assert any("line 2" in e.message and "draft -> approved" in e.message for e in result.errors)
    assert _history_check(result)["passed"] is False
    assert result.valid is False


def test_history_damaged_lines(service: SpecFactoryService) -> None:
    lines = [_entry("draft"), "{not json", '{"at": "x"}', "[1]", "[" * 100000, _entry("researching")]
    spec_id, spec_dir = _spec_with_history(service, lines, status="researching")
    result = _validate(service, spec_id, spec_dir)
    messages = [e.message for e in result.errors]
    assert any("line 2" in m and "not valid JSON" in m for m in messages)
    assert any("line 3" in m and "'state'" in m for m in messages)
    assert any("line 4" in m and "not a JSON object" in m for m in messages)
    assert any("line 5" in m and "not valid JSON" in m for m in messages)
    assert len(messages) == 4  # line 6 is still checked and fine
    assert _history_check(result)["passed"] is False


def test_history_last_state_differs_from_metadata(service: SpecFactoryService) -> None:
    spec_id, spec_dir = _spec_with_history(service, [_entry("draft"), _entry("researching")], status="draft")
    result = _validate(service, spec_id, spec_dir)
    assert len(result.errors) == 1
    assert "researching" in result.errors[0].message and "draft" in result.errors[0].message
    assert _history_check(result)["passed"] is False


def test_history_empty_file(service: SpecFactoryService) -> None:
    spec_id, spec_dir = _spec_with_history(service, [])
    result = _validate(service, spec_id, spec_dir)
    assert [e.message for e in result.errors] == ["State history is empty"]
    assert _history_check(result)["passed"] is False


def test_history_missing_file_is_warning(service: SpecFactoryService) -> None:
    spec_id, spec_dir = _spec_with_history(service, None)
    result = _validate(service, spec_id, spec_dir)
    assert result.errors == []
    assert result.valid is True
    assert len(result.warnings) == 1 and "missing" in result.warnings[0].message
    assert _history_check(result) == {"name": "history", "passed": True}


def test_history_unreadable_file_is_error(service: SpecFactoryService) -> None:
    spec_id, spec_dir = _spec_with_history(service, None)
    (spec_dir / "state-history.jsonl").mkdir()
    result = _validate(service, spec_id, spec_dir)
    assert len(result.errors) == 1 and "cannot be read" in result.errors[0].message
    assert _history_check(result)["passed"] is False
