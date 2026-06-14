from pathlib import Path

from typer.testing import CliRunner

from hermes_organization import cli as cli_module
from hermes_organization.specs.service import SpecFactoryService

runner = CliRunner()


def _service(tmp_path: Path) -> SpecFactoryService:
    return SpecFactoryService(root_dir=tmp_path)


def test_route_and_costs_commands(monkeypatch, tmp_path: Path) -> None:
    service = _service(tmp_path)
    monkeypatch.setattr(cli_module, "_service", lambda: service)
    route_result = runner.invoke(cli_module.app, ["route", "show", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"])
    assert route_result.exit_code == 0
    assert "general_strong" in route_result.stdout
    costs_result = runner.invoke(cli_module.app, ["costs", "show", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium", "--prompt-tokens", "10", "--completion-tokens", "20"])
    assert costs_result.exit_code == 0
    assert "total_tokens" in costs_result.stdout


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
    assert "provider_id" in decide.stdout
    explain = runner.invoke(cli_module.app, ["route", "explain", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"])
    assert explain.exit_code == 0
    assert "explanation" in explain.stdout
    summary = runner.invoke(cli_module.app, ["costs", "summary", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium", "--prompt-tokens", "10", "--completion-tokens", "20"])
    assert summary.exit_code == 0
    assert "estimated_cost" in summary.stdout
