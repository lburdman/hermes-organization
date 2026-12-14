from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hermes_organization import cli as cli_module
from hermes_organization.config import CONFIG_DIR
from hermes_organization.routing import ModelRegistry, ProviderRegistry

runner = CliRunner()

REQUEST = """project_id: hermes-organization
workflow_id: system_diagnostic
task_type: classification
complexity: low
risk: low
privacy: internal
context_size: small
required_tools: []
budget_usd: 0.25
fallback_allowed: false
"""


@pytest.fixture(autouse=True)
def org_root(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_ORG_ROOT", str(tmp_path))
    return tmp_path


def _create_spec() -> str:
    created = runner.invoke(cli_module.app, ["spec", "create", "--project", "hermes-organization", "--title", "Model router", "--request", "Build router"])
    assert created.exit_code == 0, created.stdout
    return created.stdout.strip().splitlines()[-1]


def _spec_dir(org_root: Path, spec_id: str) -> Path:
    return org_root / "projects" / "hermes-organization" / "specs" / spec_id


def test_route_show_json_matches_default(org_root: Path) -> None:
    request_file = org_root / "request.yaml"
    request_file.write_text(REQUEST, encoding="utf-8")
    decide = runner.invoke(cli_module.app, ["route", "decide", "--request-file", str(request_file), "--json"])
    run_id = json.loads(decide.stdout)["run_id"]
    default = runner.invoke(cli_module.app, ["route", "show", run_id])
    flagged = runner.invoke(cli_module.app, ["route", "show", run_id, "--json"])
    assert default.exit_code == 0 and flagged.exit_code == 0
    assert flagged.stdout == default.stdout
    payload = json.loads(flagged.stdout)
    assert {"run_id", "route", "created_at"} <= set(payload)
    assert payload["run_id"] == run_id


def test_route_show_unknown_run_errors_with_and_without_json() -> None:
    for args in (["route", "show", "run-nope"], ["route", "show", "run-nope", "--json"]):
        result = runner.invoke(cli_module.app, args)
        assert result.exit_code == 1
        assert "Error:" in result.stdout


def test_route_registries_json() -> None:
    result = runner.invoke(cli_module.app, ["route", "registries", "--json"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert set(payload) == {"providers", "models"}
    assert {p["provider_id"] for p in payload["providers"]} == set(ProviderRegistry().providers)
    assert {m["model_class"] for m in payload["models"]} == set(ModelRegistry().model_classes)
    assert {"provider_id", "enabled", "status"} <= set(payload["providers"][0])
    assert {"model_class", "enabled", "provider", "model"} <= set(payload["models"][0])


def test_route_registries_default_is_still_a_table() -> None:
    result = runner.invoke(cli_module.app, ["route", "registries"])
    assert result.exit_code == 0
    assert "Registries" in result.stdout
    assert "Provider / Status" in result.stdout
    assert "openai" in result.stdout
    assert not result.stdout.lstrip().startswith("{")


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_route_registries_config_error_is_reported(monkeypatch, extra: list[str]) -> None:
    def boom() -> None:
        raise cli_module.ConfigurationError("Configuration file not found: x")

    monkeypatch.setattr(cli_module, "ProviderRegistry", boom)
    result = runner.invoke(cli_module.app, ["route", "registries", *extra])
    assert result.exit_code == 1
    assert "Error:" in result.stdout
    assert "Traceback" not in result.stdout


def test_spec_list_json_and_default(org_root: Path) -> None:
    spec_id = _create_spec()
    flagged = runner.invoke(cli_module.app, ["spec", "list", "--json"])
    assert flagged.exit_code == 0, flagged.stdout
    rows = json.loads(flagged.stdout)["specs"]
    assert len(rows) == 1
    assert set(rows[0]) == {"spec_id", "project_id", "title", "status", "path"}
    assert rows[0]["spec_id"] == spec_id
    assert rows[0]["title"] == "Model router"
    assert rows[0]["path"] == str(_spec_dir(org_root, spec_id).resolve())
    default = runner.invoke(cli_module.app, ["spec", "list"])
    assert default.exit_code == 0
    assert "Specifications" in default.stdout
    assert "Spec ID" in default.stdout
    assert "Model router" in default.stdout
    assert not default.stdout.lstrip().startswith("{")


def test_spec_list_empty(org_root: Path) -> None:
    result = runner.invoke(cli_module.app, ["spec", "list", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == {"specs": []}
    default = runner.invoke(cli_module.app, ["spec", "list"])
    assert default.exit_code == 0
    assert "Specifications" in default.stdout


@pytest.mark.parametrize("extra", [[], ["--json"]])
@pytest.mark.parametrize("breakage", ["missing", "empty"])
def test_spec_list_unreadable_spec_is_reported(org_root: Path, extra: list[str], breakage: str) -> None:
    spec_id = _create_spec()
    metadata = _spec_dir(org_root, spec_id) / "metadata.yaml"
    if breakage == "missing":
        metadata.unlink()
    else:
        metadata.write_text("", encoding="utf-8")
    result = runner.invoke(cli_module.app, ["spec", "list", *extra])
    assert result.exit_code == 1
    assert "Error:" in result.stdout
    assert "Traceback" not in result.stdout


def test_spec_show_json_and_default(org_root: Path) -> None:
    spec_id = _create_spec()
    flagged = runner.invoke(cli_module.app, ["spec", "show", spec_id, "--json"])
    assert flagged.exit_code == 0, flagged.stdout
    payload = json.loads(flagged.stdout)
    assert set(payload) == {"spec_id", "project_id", "title", "status", "path", "created", "updated", "requirements", "open_questions", "validation"}
    assert payload["spec_id"] == spec_id
    assert payload["project_id"] == "hermes-organization"
    assert isinstance(payload["requirements"], int)
    assert isinstance(payload["open_questions"], int)
    assert payload["validation"] in {"valid", "invalid"}
    default = runner.invoke(cli_module.app, ["spec", "show", spec_id])
    assert default.exit_code == 0
    assert f"Specification {spec_id}" in default.stdout
    assert "open questions" in default.stdout
    assert not default.stdout.lstrip().startswith("{")


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_spec_show_unknown_spec_errors(extra: list[str]) -> None:
    result = runner.invoke(cli_module.app, ["spec", "show", "SPEC-nope", *extra])
    assert result.exit_code == 1
    assert "Error:" in result.stdout


def test_spec_validate_json_is_noop_flag(org_root: Path) -> None:
    spec_id = _create_spec()
    default = runner.invoke(cli_module.app, ["spec", "validate", spec_id])
    flagged = runner.invoke(cli_module.app, ["spec", "validate", spec_id, "--json"])
    assert default.exit_code == flagged.exit_code
    assert "valid" in json.loads(flagged.stdout)
    assert json.loads(flagged.stdout)["valid"] == json.loads(default.stdout)["valid"]


@pytest.mark.parametrize("extra", [[], ["--json"]])
def test_spec_validate_invalid_exits_1(org_root: Path, extra: list[str]) -> None:
    spec_id = _create_spec()
    spec_dir = _spec_dir(org_root, spec_id)
    for path in spec_dir.iterdir():
        if path.is_file() and path.name != "metadata.yaml":
            path.unlink()
    result = runner.invoke(cli_module.app, ["spec", "validate", spec_id, *extra])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["valid"] is False


def test_doctor_prints_resolved_root(org_root: Path) -> None:
    result = runner.invoke(cli_module.app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert f"Root: {org_root.resolve()}" in result.stdout
    assert "Hermes Organization Doctor" in result.stdout
    # Config is truthfully reported as packaged, not read from the root.
    assert "Config: packaged" in result.stdout
    assert str(CONFIG_DIR) in result.stdout


def test_doctor_root_defaults_to_cwd(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("HERMES_ORG_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli_module.app, ["doctor"])
    assert result.exit_code == 0
    assert f"Root: {tmp_path.resolve()}" in result.stdout


INLINE = ["route", "decide", "--workflow", "system_diagnostic", "--task-type", "classification", "--complexity", "low", "--risk", "low", "--budget", "low"]


def test_route_decide_project_attribution_in_costs_summary() -> None:
    attributed = runner.invoke(cli_module.app, [*INLINE, "--project", "hermes-organization", "--json"])
    assert attributed.exit_code == 0, attributed.stdout
    run_id = json.loads(attributed.stdout)["run_id"]
    other = runner.invoke(cli_module.app, [*INLINE, "--project", "other-project", "--json"])
    assert other.exit_code == 0, other.stdout
    unattributed = runner.invoke(cli_module.app, [*INLINE, "--json"])
    assert unattributed.exit_code == 0, unattributed.stdout

    summary = runner.invoke(cli_module.app, ["costs", "summary", "--project", "hermes-organization", "--json"])
    assert summary.exit_code == 0, summary.stdout
    data = json.loads(summary.stdout)
    assert data["summary"]["total_persisted_runs"] == 1
    assert data["summary"]["project_breakdown"] == {"hermes-organization": 1}
    assert data["runs"][0]["run_id"] == run_id
    assert data["runs"][0]["request"]["project_id"] == "hermes-organization"
    assert data["runs"][0]["routing_decision"]["request"]["project_id"] == "hermes-organization"


def test_route_decide_without_project_has_no_project_id() -> None:
    result = runner.invoke(cli_module.app, [*INLINE, "--json"])
    run_id = json.loads(result.stdout)["run_id"]
    shown = runner.invoke(cli_module.app, ["route", "explain", run_id, "--json"])
    assert "project_id" not in json.loads(shown.stdout)["request"]
