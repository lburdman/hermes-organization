from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from hermes_organization.config import (
    ConfigurationError,
    load_organization_config,
)


app = typer.Typer(
    name="hermes-org",
    help="External organization and workflow layer for Hermes Agent.",
    no_args_is_help=True,
)

console = Console()


@app.command()
def doctor() -> None:
    """Validate configuration and display the organization state."""
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        console.print(f"[bold red]Configuration error:[/bold red] {exc}")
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

    rows: list[tuple[str, dict[str, Any]]] = [
        ("Providers", providers),
        ("Model classes", models),
        ("Projects", projects),
        ("Workflows", workflows),
        ("Permission profiles", permissions),
        ("Approval classes", approvals),
    ]

    for name, values in rows:
        status = "PASS" if values else "EMPTY"
        table.add_row(name, str(len(values)), status)

    console.print(table)
    console.print(
        "[bold green]Configuration loaded successfully.[/bold green]"
    )


@app.command("list-projects")
def list_projects() -> None:
    """List registered projects."""
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        console.print(f"[bold red]Configuration error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    projects = config["projects"].get("projects", {})

    table = Table(title="Registered Projects")
    table.add_column("ID")
    table.add_column("Name")
    table.add_column("Type")
    table.add_column("Status")
    table.add_column("Default team")

    for project_id, project in projects.items():
        table.add_row(
            project_id,
            str(project.get("name", "")),
            str(project.get("type", "")),
            str(project.get("status", "")),
            str(project.get("default_team", "")),
        )

    console.print(table)


@app.command("list-workflows")
def list_workflows() -> None:
    """List registered workflows."""
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        console.print(f"[bold red]Configuration error:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc

    workflows = config["workflows"].get("workflows", {})

    table = Table(title="Registered Workflows")
    table.add_column("ID")
    table.add_column("Version")
    table.add_column("Status")
    table.add_column("Enabled")
    table.add_column("Model class")

    for workflow_id, workflow in workflows.items():
        table.add_row(
            workflow_id,
            str(workflow.get("version", "")),
            str(workflow.get("status", "")),
            str(workflow.get("enabled", False)),
            str(workflow.get("model_class", "")),
        )

    console.print(table)


if __name__ == "__main__":
    app()
