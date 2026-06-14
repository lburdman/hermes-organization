from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from hermes_organization.config import ConfigurationError, load_organization_config
from hermes_organization.specs.service import SpecFactoryError, SpecFactoryService
from hermes_organization.specs.state_machine import InvalidTransitionError


app = typer.Typer(
    name="hermes-org",
    help="External organization and workflow layer for Hermes Agent.",
    no_args_is_help=True,
)

spec_app = typer.Typer(name="spec", help="Specification factory commands.", no_args_is_help=True)
app.add_typer(spec_app, name="spec")

console = Console()


def _service() -> SpecFactoryService:
    return SpecFactoryService()


def _print_error(message: str) -> None:
    console.print(f"[bold red]Error:[/bold red] {message}")


@app.command()
def doctor() -> None:
    """Validate configuration and display the organization state."""
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc

    table = Table(title="Hermes Organization Doctor")
    table.add_column("Area")
    table.add_column("Count")
    table.add_column("Status")

    providers = config["providers"].get("providers", {})
    models = config["models"].get("model_classes", {})
    projects = config["projects"].get("projects", {})
    workflows = config["workflows"].get("workflows", {})
    permissions = config["permissions"].get("permission_profiles", {})
    approvals = config["approvals"].get("approval_classes", {})

    for name, values in [
        ("Providers", providers),
        ("Model classes", models),
        ("Projects", projects),
        ("Workflows", workflows),
        ("Permission profiles", permissions),
        ("Approval classes", approvals),
    ]:
        table.add_row(name, str(len(values)), "PASS" if values else "EMPTY")

    console.print(table)
    console.print("[bold green]Configuration loaded successfully.[/bold green]")


@app.command("list-projects")
def list_projects() -> None:
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    projects = config["projects"].get("projects", {})
    table = Table(title="Registered Projects")
    for column in ["ID", "Name", "Type", "Status", "Default team"]:
        table.add_column(column)
    for project_id, project in projects.items():
        table.add_row(project_id, str(project.get("name", "")), str(project.get("type", "")), str(project.get("status", "")), str(project.get("default_team", "")))
    console.print(table)


@app.command("list-workflows")
def list_workflows() -> None:
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    workflows = config["workflows"].get("workflows", {})
    table = Table(title="Registered Workflows")
    for column in ["ID", "Version", "Status", "Enabled", "Model class"]:
        table.add_column(column)
    for workflow_id, workflow in workflows.items():
        table.add_row(workflow_id, str(workflow.get("version", "")), str(workflow.get("status", "")), str(workflow.get("enabled", False)), str(workflow.get("model_class", "")))
    console.print(table)


@spec_app.command("create")
def spec_create(
    project: str = typer.Option(..., "--project"),
    title: str = typer.Option(..., "--title"),
    request: Optional[str] = typer.Option(None, "--request"),
    request_file: Optional[Path] = typer.Option(None, "--request-file"),
    created_by: str = typer.Option("human", "--created-by"),
) -> None:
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
    table.add_row("project", metadata["project_id"])
    table.add_row("title", metadata["title"])
    table.add_row("status", metadata["status"])
    table.add_row("path", str(spec_dir.resolve()))
    table.add_row("created", metadata["created_at"])
    table.add_row("updated", metadata["updated_at"])
    table.add_row("requirements", str(len(metadata.get("requirements", []))))
    table.add_row("open questions", str(len(metadata.get("open_questions", []))))
    table.add_row("validation", "valid" if validation.valid else "invalid")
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
    spec_dir = _find_spec_dir(service, spec_id, project)
    typer.echo(str(spec_dir.resolve()))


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
