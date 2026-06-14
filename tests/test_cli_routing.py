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
