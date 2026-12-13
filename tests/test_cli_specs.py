from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml
from typer.testing import CliRunner

from hermes_organization import cli as cli_module
from hermes_organization.specs.service import SpecFactoryError, SpecFactoryService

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


def _create_spec(service: SpecFactoryService) -> str:
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"])
    return created.stdout.strip().splitlines()[-1]


def test_cli_transition_prints_confirmation(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    spec_id = _create_spec(service)
    old_status = service._load_metadata(service.storage.project_specs_dir("hermes-organization") / spec_id)["status"]
    result = runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", "researching"])
    assert result.exit_code == 0
    assert result.stdout.strip() == f"{spec_id}: {old_status} -> researching"


def test_cli_approve_and_reject_print_confirmation(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    approved_id = _create_spec(service)
    rejected_id = _create_spec(service)
    for spec_id in (approved_id, rejected_id):
        spec_dir = service.storage.project_specs_dir("hermes-organization") / spec_id
        metadata = service._load_metadata(spec_dir)
        metadata["open_questions"] = []
        (spec_dir / "metadata.yaml").write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")
        for state in ("researching", "under_review", "ready_for_approval"):
            assert runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", state]).exit_code == 0
    approve = runner.invoke(cli_module.app, ["spec", "approve", approved_id, "--approver", "Lucas Burdman"])
    assert approve.exit_code == 0
    assert approve.stdout.strip() == f"{approved_id}: ready_for_approval -> approved"
    reject = runner.invoke(cli_module.app, ["spec", "reject", rejected_id, "--approver", "Lucas Burdman"])
    assert reject.exit_code == 0
    assert reject.stdout.strip() == f"{rejected_id}: ready_for_approval -> rejected"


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


def test_cli_spec_path_unknown_spec_prints_error_without_traceback(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    for args in (["spec", "path", "SPEC-20260613-001-missing"], ["spec", "path", "SPEC-20260613-001-missing", "--project", "demo"]):
        result = runner.invoke(cli_module.app, args)
        assert result.exit_code == 1
        assert "Unknown spec" in result.output
        assert not isinstance(result.exception, FileNotFoundError)


def _make_ready_for_approval(service: SpecFactoryService, spec_id: str) -> None:
    spec_dir = service.storage.project_specs_dir("hermes-organization") / spec_id
    metadata = service.load_spec(spec_dir)
    metadata["open_questions"] = []
    (spec_dir / "metadata.yaml").write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")
    for state in ("researching", "under_review", "ready_for_approval"):
        assert runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", state]).exit_code == 0


def test_cli_actor_alias_for_create_approve_and_reject(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "T", "--request", "R", "--actor", "alice"])
    assert created.exit_code == 0, created.output
    spec_id = created.stdout.strip().splitlines()[-1]
    metadata = service.load_spec(tmp_path / "projects" / "hermes-organization" / "specs" / spec_id)
    assert "alice" in yaml.safe_dump(metadata)
    _make_ready_for_approval(service, spec_id)
    approve = runner.invoke(cli_module.app, ["spec", "approve", spec_id, "--actor", "bob"])
    assert approve.exit_code == 0, approve.output
    assert approve.stdout.strip().endswith("-> approved")
    other = _create_spec(service)
    _make_ready_for_approval(service, other)
    reject = runner.invoke(cli_module.app, ["spec", "reject", other, "--actor", "bob"])
    assert reject.exit_code == 0, reject.output


def test_cli_spec_in_several_projects_is_ambiguous_without_project(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    spec_id = _create_spec(service)
    shutil.copytree(tmp_path / "projects" / "hermes-organization" / "specs" / spec_id, tmp_path / "projects" / "another" / "specs" / spec_id)
    for args in (["spec", "show", spec_id], ["spec", "path", spec_id], ["spec", "validate", spec_id], ["spec", "transition", spec_id, "--to", "researching"]):
        result = runner.invoke(cli_module.app, args)
        assert result.exit_code == 1, args
        assert "--project" in result.output
        assert "another" in result.output and "hermes-organization" in result.output
        assert not isinstance(result.exception, SpecFactoryError)
    ok = runner.invoke(cli_module.app, ["spec", "path", spec_id, "--project", "another"])
    assert ok.exit_code == 0
    assert "another" in ok.stdout


def _spec_dir(tmp_path: Path, spec_id: str, project: str = "hermes-organization") -> Path:
    return tmp_path / "projects" / project / "specs" / spec_id


def test_cli_spec_history_after_create_transition_and_approve(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    spec_id = _create_spec(service)
    created = runner.invoke(cli_module.app, ["spec", "history", spec_id])
    assert created.exit_code == 0, created.output
    assert "draft" in created.stdout and "created" in created.stdout
    _make_ready_for_approval(service, spec_id)
    assert runner.invoke(cli_module.app, ["spec", "approve", spec_id, "--approver", "alice", "--note", "looks good"]).exit_code == 0
    result = runner.invoke(cli_module.app, ["spec", "history", spec_id, "--project", "hermes-organization"])
    assert result.exit_code == 0, result.output
    for text in ("draft", "researching", "under_review", "ready_for_approval", "approved", "alice"):
        assert text in result.stdout
    assert "looks" in result.stdout
    assert result.stdout.index("researching") < result.stdout.index("approved")


def test_cli_spec_history_json_matches_stored_entries(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    spec_id = _create_spec(service)
    assert runner.invoke(cli_module.app, ["spec", "transition", spec_id, "--to", "researching", "--actor", "bob", "--note", "go"]).exit_code == 0
    result = runner.invoke(cli_module.app, ["spec", "history", spec_id, "--json"])
    assert result.exit_code == 0, result.output
    stored = [json.loads(line) for line in (_spec_dir(tmp_path, spec_id) / "state-history.jsonl").read_text(encoding="utf-8").splitlines()]
    assert json.loads(result.stdout) == stored
    assert [e["state"] for e in stored] == ["draft", "researching"]
    assert service.read_history(_spec_dir(tmp_path, spec_id)) == stored


def test_cli_spec_history_without_history_file_is_empty(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    spec_id = _create_spec(service)
    (_spec_dir(tmp_path, spec_id) / "state-history.jsonl").unlink()
    assert runner.invoke(cli_module.app, ["spec", "history", spec_id]).exit_code == 0
    result = runner.invoke(cli_module.app, ["spec", "history", spec_id, "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == []


def test_cli_spec_history_unknown_spec(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    for args in (["spec", "history", "SPEC-20260613-001-missing"], ["spec", "history", "SPEC-20260613-001-missing", "--project", "demo", "--json"]):
        result = runner.invoke(cli_module.app, args)
        assert result.exit_code == 1
        assert "Unknown spec" in result.output
        assert not isinstance(result.exception, FileNotFoundError)


def test_cli_spec_history_ambiguous_without_project(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    spec_id = _create_spec(service)
    shutil.copytree(_spec_dir(tmp_path, spec_id), _spec_dir(tmp_path, spec_id, "another"))
    result = runner.invoke(cli_module.app, ["spec", "history", spec_id])
    assert result.exit_code == 1
    assert "--project" in result.output
    assert "another" in result.output and "hermes-organization" in result.output
    assert not isinstance(result.exception, SpecFactoryError)
    ok = runner.invoke(cli_module.app, ["spec", "history", spec_id, "--project", "another"])
    assert ok.exit_code == 0


def test_cli_spec_history_damaged_line_reports_line_number(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    spec_id = _create_spec(service)
    history = _spec_dir(tmp_path, spec_id) / "state-history.jsonl"
    good = history.read_text(encoding="utf-8").splitlines()[0]
    for bad in ("{not json", '{"state":"draft","note":NaN}', '{"state":"draft","n":Infinity}', '{"n":-Infinity}', "[1, 2]"):
        history.write_text(good + "\n" + bad + "\n", encoding="utf-8")
        for args in (["spec", "history", spec_id], ["spec", "history", spec_id, "--json"]):
            result = runner.invoke(cli_module.app, args)
            assert result.exit_code == 1, (bad, args)
            assert "line 2" in result.output
            assert not isinstance(result.exception, ValueError)
            assert "Traceback" not in result.output


def _create(project: str, title: str) -> str:
    result = runner.invoke(cli_module.app, ["spec", "create", "--project", project, "--title", title, "--request", "Build it"])
    assert result.exit_code == 0, result.output
    return result.stdout.strip().splitlines()[-1]


def _list_json(*args: str) -> list[dict]:
    result = runner.invoke(cli_module.app, ["spec", "list", "--json", *args])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)["specs"]


def _setup_specs(monkeypatch, tmp_path: Path) -> dict[str, str]:
    # The real CLI service is used: it reads HERMES_ORG_ROOT.
    monkeypatch.setenv("HERMES_ORG_ROOT", str(tmp_path))
    ids = {
        "draft": _create("hermes-organization", "Draft one"),
        "researching": _create("hermes-organization", "Researching one"),
        "other": _create("thesis-paper", "Thesis researching"),
    }
    for key in ("researching", "other"):
        result = runner.invoke(cli_module.app, ["spec", "transition", ids[key], "--to", "researching"])
        assert result.exit_code == 0, result.output
    return ids


def test_cli_list_filters_by_single_status(monkeypatch, tmp_path: Path) -> None:
    ids = _setup_specs(monkeypatch, tmp_path)
    rows = _list_json("--status", "draft")
    assert [r["spec_id"] for r in rows] == [ids["draft"]]


def test_cli_list_filters_by_multiple_statuses(monkeypatch, tmp_path: Path) -> None:
    ids = _setup_specs(monkeypatch, tmp_path)
    rows = _list_json("--status", "draft", "--status", "researching")
    assert {r["spec_id"] for r in rows} == set(ids.values())
    assert _list_json("--status", "approved") == []


def test_cli_list_rejects_unknown_status(monkeypatch, tmp_path: Path) -> None:
    _setup_specs(monkeypatch, tmp_path)
    result = runner.invoke(cli_module.app, ["spec", "list", "--status", "bogus"])
    assert result.exit_code == 2
    assert "bogus" in result.output
    assert "ready_for_approval" in result.output


def test_cli_list_status_combined_with_project(monkeypatch, tmp_path: Path) -> None:
    ids = _setup_specs(monkeypatch, tmp_path)
    rows = _list_json("--status", "researching", "--project", "thesis-paper")
    assert [r["spec_id"] for r in rows] == [ids["other"]]


def test_cli_list_is_sorted_and_has_updated_at(monkeypatch, tmp_path: Path) -> None:
    _setup_specs(monkeypatch, tmp_path)
    rows = _list_json()
    keys = [(r["project_id"], r["spec_id"]) for r in rows]
    assert keys == sorted(keys)
    assert len(rows) == 3
    assert all(r["updated_at"] for r in rows)
    table = runner.invoke(cli_module.app, ["spec", "list"])
    assert "Updated" in table.stdout
    assert "Path" in table.stdout


def test_cli_list_shows_damaged_metadata_as_unreadable(monkeypatch, tmp_path: Path) -> None:
    ids = _setup_specs(monkeypatch, tmp_path)
    damaged = tmp_path / "projects" / "hermes-organization" / "specs" / ids["draft"] / "metadata.yaml"
    damaged.write_text("{: not valid yaml [", encoding="utf-8")
    rows = {r["spec_id"]: r for r in _list_json()}
    assert rows[ids["draft"]]["status"] == "unreadable"
    assert rows[ids["researching"]]["status"] == "researching"
    result = runner.invoke(cli_module.app, ["spec", "list"])
    assert result.exit_code == 0
    assert "unreadable" in result.stdout
