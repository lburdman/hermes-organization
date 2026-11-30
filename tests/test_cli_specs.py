from __future__ import annotations

import shutil
from pathlib import Path

import yaml
from typer.testing import CliRunner

from hermes_organization import cli as cli_module
from hermes_organization.specs.service import SpecFactoryService

runner = CliRunner()


def _service(tmp_path: Path) -> SpecFactoryService:
    return SpecFactoryService(root_dir=tmp_path)


def test_cli_create_inline_request(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    result = runner.invoke(
        cli_module.app,
        ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"],
    )
    assert result.exit_code == 0
    assert "SPEC-" in result.stdout


def test_cli_create_request_file(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    request_file = tmp_path / "request.md"
    request_file.write_text("Build router from file", encoding="utf-8")
    result = runner.invoke(
        cli_module.app,
        ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request-file", str(request_file)],
    )
    assert result.exit_code == 0


def test_cli_create_rejects_missing_request(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    result = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router"])
    assert result.exit_code != 0


def test_cli_rejects_both_request_options(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    request_file = tmp_path / "request.md"
    request_file.write_text("Request", encoding="utf-8")
    result = runner.invoke(
        cli_module.app,
        ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "x", "--request-file", str(request_file)],
    )
    assert result.exit_code != 0


def test_cli_list_show_validate_and_transition(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"])
    spec_id = created.stdout.strip().splitlines()[-1]
    list_result = runner.invoke(cli_module.app, ["spec", "list", "--project", "hermes-organization"])
    assert "Model router" in list_result.stdout
    show_result = runner.invoke(cli_module.app, ["spec", "show", spec_id])
    assert "validation" in show_result.stdout
    validate_result = runner.invoke(cli_module.app, ["spec", "validate", spec_id])
    assert validate_result.exit_code == 0
    transition_result = runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", "researching"])
    assert transition_result.exit_code == 0


def test_cli_rejects_invalid_transition(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"])
    spec_id = created.stdout.strip().splitlines()[-1]
    result = runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", "approved"])
    assert result.exit_code != 0


def test_cli_approve_requires_ready_state(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"])
    spec_id = created.stdout.strip().splitlines()[-1]
    result = runner.invoke(cli_module.app, ["spec", "approve", spec_id, "--approver", "Lucas Burdman"])
    assert result.exit_code != 0


def test_cli_reject_unknown_project(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    result = runner.invoke(cli_module.app, ["spec", "create", "--project", "unknown", "--title", "x", "--request", "y"])
    assert result.exit_code != 0


def test_cli_reject_unknown_spec(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    result = runner.invoke(cli_module.app, ["spec", "show", "SPEC-20260613-001-missing"])
    assert result.exit_code != 0


def _create_spec(monkeypatch, tmp_path: Path) -> tuple[SpecFactoryService, str]:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"])
    return service, created.stdout.strip().splitlines()[-1]


def _advance(spec_id: str, states: list[str]) -> None:
    for state in states:
        result = runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", state])
        assert result.exit_code == 0, result.output


def _ready_for_approval(monkeypatch, tmp_path: Path) -> str:
    service, spec_id = _create_spec(monkeypatch, tmp_path)
    _advance(spec_id, ["researching", "under_review"])
    spec_dir = cli_module._find_spec_dir(service, spec_id, None)
    metadata = service.load_spec_metadata(spec_dir)
    metadata["open_questions"] = []
    (spec_dir / "metadata.yaml").write_text(yaml.safe_dump(metadata), encoding="utf-8")
    _advance(spec_id, ["ready_for_approval"])
    return spec_id


def test_cli_spec_path_unknown_spec(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cli_module, "_service", lambda: _service(tmp_path))
    result = runner.invoke(cli_module.app, ["spec", "path", "SPEC-20260613-001-missing"])
    assert result.exit_code == 1
    assert not isinstance(result.exception, FileNotFoundError)
    assert "Unknown spec: SPEC-20260613-001-missing" in result.output


def test_cli_spec_path_known_spec(monkeypatch, tmp_path: Path) -> None:
    _, spec_id = _create_spec(monkeypatch, tmp_path)
    result = runner.invoke(cli_module.app, ["spec", "path", spec_id])
    assert result.exit_code == 0
    assert spec_id in result.stdout


def test_cli_ambiguous_spec_requires_project(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _create_spec(monkeypatch, tmp_path)
    source = service.storage.projects_dir / "hermes-organization" / "specs" / spec_id
    shutil.copytree(source, service.storage.projects_dir / "other-project" / "specs" / spec_id)
    for command in ("show", "path"):
        result = runner.invoke(cli_module.app, ["spec", command, spec_id])
        assert result.exit_code == 1
        assert "--project" in result.output
        assert "hermes-organization" in result.output and "other-project" in result.output
        ok = runner.invoke(cli_module.app, ["spec", command, spec_id, "--project", "hermes-organization"])
        assert ok.exit_code == 0


def test_cli_unqualified_lookup_ignores_same_named_file(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _create_spec(monkeypatch, tmp_path)
    specs_dir = service.storage.projects_dir / "other-project" / "specs"
    specs_dir.mkdir(parents=True)
    (specs_dir / spec_id).write_text("not a spec", encoding="utf-8")
    result = runner.invoke(cli_module.app, ["spec", "path", spec_id])
    assert result.exit_code == 0
    assert "hermes-organization" in result.stdout


def test_cli_unqualified_lookup_file_only_is_unknown(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    specs_dir = service.storage.projects_dir / "other-project" / "specs"
    specs_dir.mkdir(parents=True)
    (specs_dir / "SPEC-X").write_text("not a spec", encoding="utf-8")
    result = runner.invoke(cli_module.app, ["spec", "path", "SPEC-X"])
    assert result.exit_code == 1
    assert "Unknown spec: SPEC-X" in result.output


def test_cli_transition_prints_confirmation(monkeypatch, tmp_path: Path) -> None:
    _, spec_id = _create_spec(monkeypatch, tmp_path)
    result = runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", "researching"])
    assert result.exit_code == 0
    assert f"{spec_id}: draft -> researching" in result.stdout


def test_cli_approve_prints_confirmation(monkeypatch, tmp_path: Path) -> None:
    spec_id = _ready_for_approval(monkeypatch, tmp_path)
    result = runner.invoke(cli_module.app, ["spec", "approve", spec_id, "--approver", "Lucas"])
    assert result.exit_code == 0
    assert f"{spec_id}: ready_for_approval -> approved" in result.stdout


def test_cli_reject_prints_confirmation(monkeypatch, tmp_path: Path) -> None:
    spec_id = _ready_for_approval(monkeypatch, tmp_path)
    result = runner.invoke(cli_module.app, ["spec", "reject", spec_id, "--approver", "Lucas"])
    assert result.exit_code == 0
    assert f"{spec_id}: ready_for_approval -> rejected" in result.stdout


def test_load_spec_metadata_is_public(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _create_spec(monkeypatch, tmp_path)
    spec_dir = cli_module._find_spec_dir(service, spec_id, None)
    assert service.load_spec_metadata(spec_dir)["spec_id"] == spec_id
