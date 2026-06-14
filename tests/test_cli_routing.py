from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from hermes_organization import cli as cli_module
from hermes_organization.specs.service import SpecFactoryService

runner = CliRunner()


def _service(tmp_path: Path) -> SpecFactoryService:
    return SpecFactoryService(root_dir=tmp_path)


def _run_cli(args: list[str], tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{Path(__file__).resolve().parents[1] / 'src'}:{env.get('PYTHONPATH', '')}"
    env["HOME"] = str(tmp_path)
    env["HERMES_ORG_ROOT"] = str(tmp_path)
    return subprocess.run([sys.executable, "-m", "hermes_organization.cli", *args], cwd=Path(__file__).resolve().parents[1], env=env, text=True, capture_output=True)


def test_route_and_costs_commands(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    route_result = runner.invoke(cli_module.app, ["route", "show", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"])
    assert route_result.exit_code == 0
    assert "general_strong" in route_result.stdout
    costs_result = runner.invoke(cli_module.app, ["costs", "show", "run-unknown"])
    assert costs_result.exit_code != 0


def test_route_decide_persists_and_lookups_with_subprocess(tmp_path: Path) -> None:
    request_file = tmp_path / "request.yaml"
    request_file.write_text(
        """project_id: hermes-organization
workflow_id: system_diagnostic
task_type: classification
complexity: low
risk: low
privacy: internal
context_size: small
required_tools: []
budget_usd: 0.25
fallback_allowed: false
""",
        encoding="utf-8",
    )
    decide = _run_cli(["route", "decide", "--request-file", str(request_file), "--json"], tmp_path)
    assert decide.returncode == 0, decide.stderr
    payload = json.loads(decide.stdout)
    run_id = payload["run_id"]
    assert payload["provider_called"] is False
    assert payload["execution_status"] == "not_started"
    explain = _run_cli(["route", "explain", run_id, "--json"], tmp_path)
    assert explain.returncode == 0, explain.stderr
    explain_payload = json.loads(explain.stdout)
    assert explain_payload["run_id"] == run_id
    costs = _run_cli(["costs", "show", run_id, "--json"], tmp_path)
    assert costs.returncode == 0, costs.stderr
    assert json.loads(costs.stdout)["actual_cost_usd"] is None
    summary = _run_cli(["costs", "summary", "--json"], tmp_path)
    assert summary.returncode == 0, summary.stderr
    assert json.loads(summary.stdout)["summary"]["total_persisted_runs"] >= 1


def test_route_discovery_and_cost_summary(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    providers = runner.invoke(cli_module.app, ["route", "providers"])
    assert providers.exit_code == 0
    assert "openai" in providers.stdout
    models = runner.invoke(cli_module.app, ["route", "models"])
    assert models.exit_code == 0
    assert "Models" in models.stdout
    decide = runner.invoke(cli_module.app, ["route", "decide", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"])
    assert decide.exit_code == 0
    assert "run_id" in decide.stdout
    explain = runner.invoke(cli_module.app, ["route", "explain", "run-local", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"])
    assert explain.exit_code != 0
    summary = runner.invoke(cli_module.app, ["costs", "summary"])
    assert summary.exit_code == 0
    assert '"summary"' in summary.stdout
