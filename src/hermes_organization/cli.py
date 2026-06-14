from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from hermes_organization.artifacts import RunArtifact
from hermes_organization.config import ConfigurationError, load_organization_config
from hermes_organization.routing import CostLedger, DeterministicRouter, ModelRegistry, ProviderRegistry
from hermes_organization.specs.service import SpecFactoryError, SpecFactoryService
from hermes_organization.specs.state_machine import InvalidTransitionError


app = typer.Typer(name="hermes-org", help="External organization and workflow layer for Hermes Agent.", no_args_is_help=True)
spec_app = typer.Typer(name="spec", help="Specification factory commands.", no_args_is_help=True)
route_app = typer.Typer(name="route", help="Routing commands.", no_args_is_help=True)
costs_app = typer.Typer(name="costs", help="Cost ledger commands.", no_args_is_help=True)
app.add_typer(spec_app, name="spec")
app.add_typer(route_app, name="route")
app.add_typer(costs_app, name="costs")

console = Console()


def _service() -> SpecFactoryService:
    return SpecFactoryService()


def _print_error(message: str) -> None:
    console.print(f"[bold red]Error:[/bold red] {message}")


@app.command()
def doctor() -> None:
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    table = Table(title="Hermes Organization Doctor")
    table.add_column("Area")
    table.add_column("Count")
    table.add_column("Status")
    for name, values in [
        ("Providers", config["providers"].get("providers", {})),
        ("Model classes", config["models"].get("model_classes", {})),
        ("Projects", config["projects"].get("projects", {})),
        ("Workflows", config["workflows"].get("workflows", {})),
        ("Permission profiles", config["permissions"].get("permission_profiles", {})),
        ("Approval classes", config["approvals"].get("approval_classes", {})),
    ]:
        table.add_row(name, str(len(values)), "PASS" if values else "EMPTY")
    console.print(table)


@route_app.command("show")
def route_show(workflow: str = typer.Option(..., "--workflow"), task_type: str = typer.Option(..., "--task-type"), complexity: str = typer.Option(..., "--complexity"), risk: str = typer.Option(..., "--risk"), budget: str = typer.Option(..., "--budget")) -> None:
    decision = DeterministicRouter().route(workflow, task_type, complexity, risk, budget)
    console.print_json(data=decision.to_dict())


@route_app.command("decide")
def route_decide(workflow: str = typer.Option(..., "--workflow"), task_type: str = typer.Option(..., "--task-type"), complexity: str = typer.Option(..., "--complexity"), risk: str = typer.Option(..., "--risk"), budget: str = typer.Option(..., "--budget")) -> None:
    console.print_json(data=DeterministicRouter().route(workflow, task_type, complexity, risk, budget).to_dict())


@route_app.command("explain")
def route_explain(workflow: str = typer.Option(..., "--workflow"), task_type: str = typer.Option(..., "--task-type"), complexity: str = typer.Option(..., "--complexity"), risk: str = typer.Option(..., "--risk"), budget: str = typer.Option(..., "--budget")) -> None:
    console.print_json(data=DeterministicRouter().explain(workflow, task_type, complexity, risk, budget))


@route_app.command("providers")
def route_providers() -> None:
    registry = ProviderRegistry()
    table = Table(title="Providers")
    for column in ["ID", "Enabled", "Status", "Managed by", "Purpose"]:
        table.add_column(column)
    for pid, record in registry.providers.items():
        table.add_row(pid, str(record.enabled), record.status, record.managed_by, ", ".join(record.purpose))
    console.print(table)


@route_app.command("models")
def route_models() -> None:
    registry = ModelRegistry()
    table = Table(title="Models")
    for column in ["Class", "Enabled", "Provider", "Model", "Max tokens", "Task types"]:
        table.add_column(column)
    for mid, record in registry.model_classes.items():
        table.add_row(mid, str(record.enabled), record.provider, record.model, str(record.max_output_tokens), ", ".join(record.allowed_task_types))
    console.print(table)


@route_app.command("registries")
def route_registries() -> None:
    providers = ProviderRegistry().providers
    models = ModelRegistry().model_classes
    table = Table(title="Registries")
    for column in ["Type", "ID", "Enabled", "Provider / Status"]:
        table.add_column(column)
    for pid, record in providers.items():
        table.add_row("provider", pid, str(record.enabled), record.status)
    for mid, record in models.items():
        table.add_row("model", mid, str(record.enabled), f"{record.provider}:{record.model}")
    console.print(table)


@costs_app.command("show")
def costs_show(workflow: str = typer.Option(..., "--workflow"), task_type: str = typer.Option(..., "--task-type"), complexity: str = typer.Option(..., "--complexity"), risk: str = typer.Option(..., "--risk"), budget: str = typer.Option(..., "--budget"), prompt_tokens: int = typer.Option(0, "--prompt-tokens"), completion_tokens: int = typer.Option(0, "--completion-tokens")) -> None:
    decision = DeterministicRouter().route(workflow, task_type, complexity, risk, budget)
    ledger = CostLedger()
    artifact = RunArtifact.create("run-local", decision.to_dict(), ledger.record(decision, prompt_tokens, completion_tokens))
    console.print_json(data=artifact.to_dict())


@costs_app.command("summary")
def costs_summary(workflow: str = typer.Option(..., "--workflow"), task_type: str = typer.Option(..., "--task-type"), complexity: str = typer.Option(..., "--complexity"), risk: str = typer.Option(..., "--risk"), budget: str = typer.Option(..., "--budget"), prompt_tokens: int = typer.Option(0, "--prompt-tokens"), completion_tokens: int = typer.Option(0, "--completion-tokens")) -> None:
    decision = DeterministicRouter().route(workflow, task_type, complexity, risk, budget)
    ledger = CostLedger()
    record = ledger.record(decision, prompt_tokens, completion_tokens)
    table = Table(title="Cost Summary")
    for column in ["Field", "Value"]:
        table.add_column(column)
    for field, value in [
        ("workflow", decision.workflow_id),
        ("model_class", decision.model_class),
        ("provider", decision.provider_id),
        ("budget_tier", decision.budget_tier),
        ("prompt_tokens", str(record["prompt_tokens"])),
        ("completion_tokens", str(record["completion_tokens"])),
        ("total_tokens", str(record["total_tokens"])),
        ("unit_cost", str(record["unit_cost"])),
        ("estimated_cost", str(record["cost"])),
    ]:
        table.add_row(field, value)
    console.print(table)


@spec_app.command("create")
def spec_create(project: str = typer.Option(..., "--project"), title: str = typer.Option(..., "--title"), request: Optional[str] = typer.Option(None, "--request"), request_file: Optional[Path] = typer.Option(None, "--request-file"), created_by: str = typer.Option("human", "--created-by")) -> None:
    if (request is None and request_file is None) or (request is not None and request_file is not None):
        raise typer.BadParameter("exactly one of --request or --request-file is required")
    if request_file is not None:
        request = request_file.read_text(encoding="utf-8")
    try:
        spec = _service().create_spec(project, title, request or "", created_by=created_by)
    except (ConfigurationError, SpecFactoryError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    console.print(spec.spec_id)


@spec_app.command("list")
def spec_list(project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    root = service.storage.projects_dir
    table = Table(title="Specifications")
    for column in ["Spec ID", "Project", "Title", "Status", "Path"]:
        table.add_column(column)
    if not root.exists():
        console.print(table)
        return
    for project_dir in sorted(root.iterdir()):
        if not project_dir.is_dir() or (project and project_dir.name != project):
            continue
        specs_dir = project_dir / "specs"
        if not specs_dir.exists():
            continue
        for spec_dir in sorted([p for p in specs_dir.iterdir() if p.is_dir()]):
            metadata = service._load_metadata(spec_dir)
            table.add_row(metadata["spec_id"], metadata["project_id"], metadata["title"], metadata["status"], str(spec_dir.resolve()))
    console.print(table)


@spec_app.command("show")
def spec_show(spec_id: str, project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        validation = service.validate_spec(spec_id, project_id=metadata["project_id"], spec_dir=spec_dir)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    table = Table(title=f"Specification {spec_id}")
    for column in ["Field", "Value"]:
        table.add_column(column)
    for field, value in [("project", metadata["project_id"]), ("title", metadata["title"]), ("status", metadata["status"]), ("path", str(spec_dir.resolve())), ("created", metadata["created_at"]), ("updated", metadata["updated_at"]), ("requirements", str(len(metadata.get("requirements", [])))), ("open questions", str(len(metadata.get("open_questions", [])))), ("validation", "valid" if validation.valid else "invalid")]:
        table.add_row(field, value)
    console.print(table)


@spec_app.command("validate")
def spec_validate(spec_id: str, project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        result = service.validate_spec(spec_id, project_id=metadata["project_id"], spec_dir=spec_dir)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    console.print_json(data=result.to_dict())
    if not result.valid:
        raise typer.Exit(code=1)


@spec_app.command("transition")
def spec_transition(spec_id: str, to: str = typer.Option(..., "--to"), project: Optional[str] = typer.Option(None, "--project"), actor: str = typer.Option("human", "--actor"), note: str = typer.Option("", "--note")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        service.transition_spec(spec_id, metadata["project_id"], to, actor=actor, note=note)
    except InvalidTransitionError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc


@spec_app.command("approve")
def spec_approve(spec_id: str, approver: str = typer.Option(..., "--approver"), note: str = typer.Option("", "--note"), project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        if metadata["status"] != "ready_for_approval":
            raise SpecFactoryError("Approval is only allowed from ready_for_approval")
        service.transition_spec(spec_id, metadata["project_id"], "approved", actor=approver, note=note)
    except (ConfigurationError, SpecFactoryError, InvalidTransitionError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc


@spec_app.command("reject")
def spec_reject(spec_id: str, approver: str = typer.Option(..., "--approver"), note: str = typer.Option("", "--note"), project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        if metadata["status"] not in {"ready_for_approval", "under_review", "changes_requested"}:
            raise SpecFactoryError("Reject can only be applied to an active spec")
        service.transition_spec(spec_id, metadata["project_id"], "rejected", actor=approver, note=note)
    except (ConfigurationError, SpecFactoryError, InvalidTransitionError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc


@spec_app.command("path")
def spec_path(spec_id: str, project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    typer.echo(str(_find_spec_dir(service, spec_id, project).resolve()))


def _find_spec_dir(service: SpecFactoryService, spec_id: str, project: Optional[str]) -> Path:
    if project:
        spec_dir = service.storage.project_specs_dir(project) / spec_id
        if not spec_dir.exists():
            raise FileNotFoundError(f"Unknown spec: {spec_id}")
        return spec_dir
    for project_dir in service.storage.projects_dir.glob("*"):
        candidate = project_dir / "specs" / spec_id
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Unknown spec: {spec_id}")


if __name__ == "__main__":
    app()
