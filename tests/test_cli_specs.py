from __future__ import annotations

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


def test_cli_spec_path_unknown_spec_exits_cleanly(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    result = runner.invoke(cli_module.app, ["spec", "path", "SPEC-does-not-exist"])
    assert result.exit_code == 1
    assert "Traceback" not in result.output
    assert isinstance(result.exception, SystemExit)
    assert "Error:" in result.output
    assert "Unknown spec: SPEC-does-not-exist" in result.output
    show = runner.invoke(cli_module.app, ["spec", "show", "SPEC-does-not-exist"])
    assert show.output == result.output


def test_cli_spec_path_unknown_spec_with_project_exits_cleanly(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    result = runner.invoke(cli_module.app, ["spec", "path", "SPEC-nope", "--project", "hermes-organization"])
    assert result.exit_code == 1
    assert "Traceback" not in result.output
    assert "Error:" in result.output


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


def _new_spec(monkeypatch, tmp_path: Path) -> tuple[SpecFactoryService, str]:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"])
    return service, created.stdout.strip().splitlines()[-1]


def _advance_to_ready(service: SpecFactoryService, spec_id: str) -> None:
    metadata_path = service.storage.project_specs_dir("hermes-organization") / spec_id / "metadata.yaml"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["open_questions"] = []
    metadata_path.write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")
    for state in ["researching", "under_review", "ready_for_approval"]:
        service.transition_spec(spec_id, "hermes-organization", state, actor="human")


def test_cli_transition_prints_confirmation(monkeypatch, tmp_path: Path) -> None:
    _, spec_id = _new_spec(monkeypatch, tmp_path)
    result = runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", "researching"])
    assert result.exit_code == 0
    assert f"{spec_id}: draft -> researching" in result.stdout.replace("\n", "")


def test_cli_approve_prints_confirmation(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _new_spec(monkeypatch, tmp_path)
    _advance_to_ready(service, spec_id)
    result = runner.invoke(cli_module.app, ["spec", "approve", spec_id, "--approver", "Lucas Burdman"])
    assert result.exit_code == 0
    assert f"{spec_id}: ready_for_approval -> approved" in result.stdout.replace("\n", "")


def test_cli_reject_prints_confirmation(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _new_spec(monkeypatch, tmp_path)
    _advance_to_ready(service, spec_id)
    result = runner.invoke(cli_module.app, ["spec", "reject", spec_id, "--approver", "Lucas Burdman"])
    assert result.exit_code == 0
    assert f"{spec_id}: ready_for_approval -> rejected" in result.stdout.replace("\n", "")


def test_cli_failed_transition_prints_no_confirmation(monkeypatch, tmp_path: Path) -> None:
    _, spec_id = _new_spec(monkeypatch, tmp_path)
    result = runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", "approved"])
    assert result.exit_code == 1
    assert f"{spec_id}:" not in result.output
    assert "Error:" in result.output


def _duplicate_spec(service: SpecFactoryService, spec_id: str, other_project: str) -> None:
    import shutil

    source = service.storage.project_specs_dir("hermes-organization") / spec_id
    target = service.storage.projects_dir / other_project / "specs" / spec_id
    shutil.copytree(source, target)
    metadata_path = target / "metadata.yaml"
    metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    metadata["project_id"] = other_project
    metadata_path.write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")


def _ambiguous_spec(monkeypatch, tmp_path: Path) -> tuple[SpecFactoryService, str]:
    service, spec_id = _new_spec(monkeypatch, tmp_path)
    _advance_to_ready(service, spec_id)
    _duplicate_spec(service, spec_id, "other-project")
    return service, spec_id


def test_cli_ambiguous_spec_id_fails_cleanly(monkeypatch, tmp_path: Path) -> None:
    _, spec_id = _ambiguous_spec(monkeypatch, tmp_path)
    for args in (
        ["spec", "approve", spec_id, "--approver", "Lucas"],
        ["spec", "reject", spec_id, "--approver", "Lucas"],
        ["spec", "show", spec_id],
        ["spec", "validate", spec_id],
        ["spec", "path", spec_id],
        ["spec", "transition", spec_id, "--to", "approved"],
    ):
        result = runner.invoke(cli_module.app, args)
        assert result.exit_code == 1, args
        assert "Traceback" not in result.output
        assert isinstance(result.exception, SystemExit)
        output = result.output.replace("\n", " ")
        assert "Error:" in output
        assert "hermes-organization" in output
        assert "other-project" in output
        assert "--project" in output


def test_cli_ambiguous_spec_id_resolves_with_project(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _ambiguous_spec(monkeypatch, tmp_path)
    path = runner.invoke(cli_module.app, ["spec", "path", spec_id, "--project", "other-project"])
    assert path.exit_code == 0
    assert Path(path.stdout.strip()).parent.parent.name == "other-project"
    approve = runner.invoke(cli_module.app, ["spec", "approve", spec_id, "--approver", "Lucas", "--project", "other-project"])
    assert approve.exit_code == 0
    assert f"{spec_id}: ready_for_approval -> approved" in approve.stdout.replace("\n", "")
    untouched = yaml.safe_load((service.storage.project_specs_dir("hermes-organization") / spec_id / "metadata.yaml").read_text(encoding="utf-8"))
    assert untouched["status"] == "ready_for_approval"


def test_cli_single_match_and_unknown_unchanged(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _new_spec(monkeypatch, tmp_path)
    (service.storage.projects_dir / "empty-project" / "specs").mkdir(parents=True)
    assert runner.invoke(cli_module.app, ["spec", "path", spec_id]).exit_code == 0
    unknown = runner.invoke(cli_module.app, ["spec", "path", "SPEC-nope"])
    assert unknown.exit_code == 1
    assert "Unknown spec: SPEC-nope" in unknown.output


def test_cli_approve_accepts_actor_alias(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _new_spec(monkeypatch, tmp_path)
    _advance_to_ready(service, spec_id)
    result = runner.invoke(cli_module.app, ["spec", "approve", spec_id, "--actor", "Lucas"])
    assert result.exit_code == 0
    assert f"{spec_id}: ready_for_approval -> approved" in result.stdout.replace("\n", "")


def test_cli_reject_accepts_actor_alias(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _new_spec(monkeypatch, tmp_path)
    _advance_to_ready(service, spec_id)
    result = runner.invoke(cli_module.app, ["spec", "reject", spec_id, "--actor", "Lucas"])
    assert result.exit_code == 0
    assert f"{spec_id}: ready_for_approval -> rejected" in result.stdout.replace("\n", "")


def test_cli_approve_and_reject_require_actor_or_approver(monkeypatch, tmp_path: Path) -> None:
    service, spec_id = _new_spec(monkeypatch, tmp_path)
    _advance_to_ready(service, spec_id)
    for command in ("approve", "reject"):
        result = runner.invoke(cli_module.app, ["spec", command, spec_id])
        assert result.exit_code == 2
