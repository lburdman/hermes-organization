from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional
from uuid import uuid4

import typer
import yaml
from rich.console import Console
from rich.table import Table

from hermes_organization.artifacts import RunArtifact, RunArtifactStore
from hermes_organization.config import CONFIG_DIR, POLICIES_DIR, ConfigurationError, load_organization_config
from hermes_organization.routing import CostLedger, DeterministicRouter, ModelRegistry, ProviderRegistry, RegistryError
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


def _root() -> Path:
    return Path(os.environ.get("HERMES_ORG_ROOT", "."))


def _service() -> SpecFactoryService:
    return SpecFactoryService(root_dir=_root())


def _run_store() -> RunArtifactStore:
    return RunArtifactStore(_service().storage.root_dir)


def _print_error(message: str) -> None:
    console.print(f"[bold red]Error:[/bold red] {message}")


def _json(data: object) -> None:
    typer.echo(json.dumps(data, indent=2, sort_keys=True))


def _request_payload_from_file(path: Path) -> dict[str, object]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise typer.BadParameter(f"cannot read request file {path}: {exc}") from exc
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise typer.BadParameter(f"request file {path} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise typer.BadParameter(f"request file {path} must contain an object")
        return data
    try:
        import yaml
    except Exception as exc:  # pragma: no cover
        raise typer.BadParameter("YAML support is unavailable") from exc
    data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise typer.BadParameter("request file must contain an object")
    return data


def _load_request(request: Optional[str], request_file: Optional[Path]) -> dict[str, object]:
    if request_file is not None:
        return _request_payload_from_file(request_file)
    if request is None:
        raise typer.BadParameter("request is required")
    try:
        payload = json.loads(request)
    except json.JSONDecodeError:
        payload = {"request": request}
    if not isinstance(payload, dict):
        raise typer.BadParameter("request must be an object")
    return payload


def _load_run(run_id: str) -> RunArtifact:
    try:
        return _run_store().load(run_id)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Unknown run: {run_id}") from exc


def _route_or_exit(workflow: str, task_type: str, complexity: str, risk: str, budget: str):
    try:
        return DeterministicRouter().route(workflow, task_type, complexity, risk, budget)
    except (ConfigurationError, RegistryError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc


def _route_from_request(payload: dict[str, object]) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    required = ["project_id", "workflow_id", "task_type", "complexity", "risk", "privacy", "context_size", "required_tools", "budget_usd", "fallback_allowed"]
    missing = [key for key in required if key not in payload]
    if missing:
        raise typer.BadParameter(f"missing required keys: {', '.join(missing)}")
    workflow = str(payload["workflow_id"])
    task_type = str(payload["task_type"])
    complexity = str(payload["complexity"])
    risk = str(payload["risk"])
    budget = str(payload["budget_usd"])
    decision = _route_or_exit(workflow, task_type, complexity, risk, budget)
    request = dict(payload)
    cost = CostLedger().record(decision, 0, 0)
    cost["estimated_cost_usd"] = None
    cost["actual_cost_usd"] = None
    cost["provider_called"] = False
    cost["execution_status"] = "not_started"
    decision_dict = {
        **decision.to_dict(),
        "routing_status": "decided",
        "execution_status": "not_started",
        "provider_called": False,
        "estimated_cost_usd": None,
        "actual_cost_usd": None,
        "request": request,
        "rejected_candidates": [],
        "budget_evaluation": {"budget_usd": payload["budget_usd"], "status": "within_budget"},
        "fallback_policy": {"fallback_allowed": payload.get("fallback_allowed", False)},
    }
    return request, decision_dict, cost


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
    console.print(f"Root: {_root().resolve()}", soft_wrap=True)
    # Config loading ignores HERMES_ORG_ROOT: it always reads the packaged config/policies dirs.
    console.print(f"Config: packaged {CONFIG_DIR} and {POLICIES_DIR} (not read from Root)", soft_wrap=True)


@route_app.command("show")
def route_show(run_id: str, json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    try:
        artifact = _load_run(run_id)
    except FileNotFoundError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    # Output is always JSON; --json is accepted so scripts can pass it uniformly.
    console.print_json(data={"run_id": run_id, "route": artifact.routing_decision, "created_at": artifact.created_at})


@route_app.command("decide")
def route_decide(
    workflow: Optional[str] = typer.Option(None, "--workflow"),
    task_type: Optional[str] = typer.Option(None, "--task-type"),
    complexity: Optional[str] = typer.Option(None, "--complexity"),
    risk: Optional[str] = typer.Option(None, "--risk"),
    budget: Optional[str] = typer.Option(None, "--budget"),
    project: Optional[str] = typer.Option(None, "--project", help="Project id to attribute the run to (matched by costs summary --project)."),
    request: Optional[str] = typer.Option(None, "--request"),
    request_file: Optional[Path] = typer.Option(None, "--request-file"),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
) -> None:
    has_request = request is not None or request_file is not None
    if has_request:
        payload = _load_request(request, request_file)
        if project is not None and "project_id" in payload and payload["project_id"] != project:
            raise typer.BadParameter(f"--project {project!r} does not match project_id {payload['project_id']!r} in the request")
        request_obj, decision_dict, cost = _route_from_request(payload)
    else:
        if None in {workflow, task_type, complexity, risk, budget}:
            raise typer.BadParameter("either request file/request or inline arguments are required")
        request_obj = {"workflow_id": workflow, "task_type": task_type, "complexity": complexity, "risk": risk, "budget_usd": budget}
        if project is not None:
            request_obj["project_id"] = project
        decision = _route_or_exit(workflow or "", task_type or "", complexity or "", risk or "", budget or "")
        decision_dict = {
            **decision.to_dict(),
            "routing_status": "decided",
            "execution_status": "not_started",
            "provider_called": False,
            "estimated_cost_usd": None,
            "actual_cost_usd": None,
            "request": request_obj,
            "rejected_candidates": [],
            "budget_evaluation": {"budget_usd": budget, "status": "within_budget"},
            "fallback_policy": {"fallback_allowed": False},
        }
        cost = {
            "estimated_cost_usd": None,
            "actual_cost_usd": None,
            "provider_called": False,
            "execution_status": "not_started",
            "budget_usd": budget,
        }
    run_id = f"run-{uuid4().hex[:12]}"
    artifact = RunArtifact.create(run_id, request_obj, decision_dict, cost, events=[{"type": "routing_decision_created"}])
    _run_store().save(artifact)
    output = {"run_id": run_id, "provider_id": decision_dict["provider_id"], "model_class": decision_dict["model_class"], "model_name": decision_dict["model_name"], "routing_status": "decided", "execution_status": "not_started", "provider_called": False, "estimated_cost_usd": None, "actual_cost_usd": None, "routing_reasons": [decision_dict.get("reason", "")], "artifact_path": str(_run_store().path_for(run_id))}
    if json_output:
        _json(output)
    else:
        console.print(f"run_id: {run_id}")
        console.print(f"provider: {decision_dict['provider_id']}")
        console.print(f"model_class: {decision_dict['model_class']}")
        console.print(f"model_name: {decision_dict['model_name']}")
        console.print(f"routing_status: {output['routing_status']}")
        console.print(f"execution_status: {output['execution_status']}")
        console.print("provider_called: false (no provider was called)")
        console.print(f"artifact_path: {output['artifact_path']}", soft_wrap=True)


@route_app.command("explain")
def route_explain(run_id: str, json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    try:
        artifact = _load_run(run_id)
    except FileNotFoundError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    data = {
        "run_id": run_id,
        "request": artifact.request,
        "selected_route": artifact.routing_decision,
        "rejected_candidates": artifact.routing_decision.get("rejected_candidates", []),
        "budget_evaluation": artifact.routing_decision.get("budget_evaluation", {}),
        "fallback_policy": artifact.routing_decision.get("fallback_policy", {}),
        "execution_status": artifact.costs.get("execution_status"),
        "provider_called": artifact.costs.get("provider_called"),
        "estimated_cost_usd": artifact.costs.get("estimated_cost_usd"),
        "actual_cost_usd": artifact.costs.get("actual_cost_usd"),
    }
    if json_output:
        _json(data)
    else:
        console.print_json(data=data)


@route_app.command("providers")
def route_providers(json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    registry = ProviderRegistry()
    rows = []
    for pid, record in registry.providers.items():
        rows.append({"provider_id": pid, "enabled": record.enabled, "configured": record.status != "not_configured", "eligibility": "eligible" if record.enabled and record.status == "active" else "ineligible", "ineligibility_reason": None if record.enabled and record.status == "active" else record.status, "credential_source": record.managed_by, "capabilities": list(record.purpose)})
    if json_output:
        _json({"providers": rows})
        return
    table = Table(title="Providers")
    for column in ["ID", "Enabled", "Configured", "Eligibility", "Reason", "Credential source", "Capabilities"]:
        table.add_column(column)
    for row in rows:
        table.add_row(row["provider_id"], str(row["enabled"]), str(row["configured"]), row["eligibility"], str(row["ineligibility_reason"] or ""), row["credential_source"], ", ".join(row["capabilities"]))
    console.print(table)


@route_app.command("models")
def route_models(json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    registry = ModelRegistry()
    rows = []
    for model_class, record in registry.model_classes.items():
        rows.append({"model_class": model_class, "provider": record.provider, "model": record.model, "inherited_from_hermes": record.model == "inherit_from_hermes", "enabled": record.enabled, "allowed_task_types": list(record.allowed_task_types), "supported_risk_levels": ["low", "medium", "high"], "supported_privacy_levels": ["public", "internal", "confidential"], "max_output_tokens": record.max_output_tokens, "fallback_classes": [], "eligibility": "eligible" if record.enabled else "ineligible"})
    if json_output:
        _json({"models": rows})
        return
    table = Table(title="Models")
    for column in ["Class", "Enabled", "Provider", "Model", "Max tokens", "Task types"]:
        table.add_column(column)
    for row in rows:
        table.add_row(row["model_class"], str(row["enabled"]), row["provider"], row["model"], str(row["max_output_tokens"]), ", ".join(row["allowed_task_types"]))
    console.print(table)


@route_app.command("registries")
def route_registries(json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    try:
        providers = ProviderRegistry().providers
        models = ModelRegistry().model_classes
    except (ConfigurationError, RegistryError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    if json_output:
        console.print_json(
            data={
                "providers": [{"provider_id": pid, "enabled": r.enabled, "status": r.status} for pid, r in providers.items()],
                "models": [{"model_class": mid, "enabled": r.enabled, "provider": r.provider, "model": r.model} for mid, r in models.items()],
            }
        )
        return
    table = Table(title="Registries")
    for column in ["Type", "ID", "Enabled", "Provider / Status"]:
        table.add_column(column)
    for pid, record in providers.items():
        table.add_row("provider", pid, str(record.enabled), record.status)
    for mid, record in models.items():
        table.add_row("model", mid, str(record.enabled), f"{record.provider}:{record.model}")
    console.print(table)


@costs_app.command("show")
def costs_show(run_id: str, json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    try:
        artifact = _load_run(run_id)
    except FileNotFoundError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    data = {"run_id": run_id, "cost": artifact.costs, "execution_status": artifact.costs.get("execution_status"), "provider_called": artifact.costs.get("provider_called"), "estimated_cost_usd": artifact.costs.get("estimated_cost_usd"), "actual_cost_usd": artifact.costs.get("actual_cost_usd")}
    if json_output:
        _json(data)
    else:
        console.print_json(data=data)


@costs_app.command("summary")
def costs_summary(
    project: Optional[str] = typer.Option(None, "--project"),
    provider: Optional[str] = typer.Option(None, "--provider"),
    workflow: Optional[str] = typer.Option(None, "--workflow"),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
) -> None:
    artifacts = _run_store().list()
    filtered = [a for a in artifacts if (not project or a.request.get("project_id") == project) and (not provider or a.routing_decision.get("provider_id") == provider) and (not workflow or a.routing_decision.get("workflow_id") == workflow)]
    summary = {
        "total_persisted_runs": len(filtered),
        "routing_decisions": len(filtered),
        "executions_started": sum(1 for a in filtered if a.costs.get("execution_status") != "not_started"),
        "executions_completed": sum(1 for a in filtered if a.costs.get("execution_status") == "completed"),
        "provider_calls_made": sum(1 for a in filtered if a.costs.get("provider_called")),
        "runs_with_estimated_costs": sum(1 for a in filtered if a.costs.get("estimated_cost_usd") is not None),
        "runs_with_unknown_costs": sum(1 for a in filtered if a.costs.get("estimated_cost_usd") is None),
        "estimated_total_usd": None if any(a.costs.get("estimated_cost_usd") is None for a in filtered) else sum(float(a.costs.get("estimated_cost_usd", 0) or 0) for a in filtered),
        "actual_total_usd": None if any(a.costs.get("actual_cost_usd") is None for a in filtered) else sum(float(a.costs.get("actual_cost_usd", 0) or 0) for a in filtered),
        "provider_breakdown": {},
        "model_class_breakdown": {},
        "project_breakdown": {},
        "workflow_breakdown": {},
        "first_timestamp": min((a.created_at for a in filtered), default=None),
        "last_timestamp": max((a.created_at for a in filtered), default=None),
    }
    for artifact in filtered:
        pid = str(artifact.routing_decision.get("provider_id"))
        mclass = str(artifact.routing_decision.get("model_class"))
        proj = str(artifact.request.get("project_id"))
        wf = str(artifact.routing_decision.get("workflow_id"))
        for key, value in [("provider_breakdown", pid), ("model_class_breakdown", mclass), ("project_breakdown", proj), ("workflow_breakdown", wf)]:
            summary[key][value] = summary[key].get(value, 0) + 1
    data = {"summary": summary, "runs": [a.to_dict() for a in filtered]}
    if json_output:
        _json(data)
    else:
        console.print_json(data=data)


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
def spec_list(project: Optional[str] = typer.Option(None, "--project"), json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    service = _service()
    root = service.storage.projects_dir
    rows: list[dict[str, str]] = []
    try:
        if root.exists():
            for project_dir in sorted(root.iterdir()):
                if not project_dir.is_dir() or (project and project_dir.name != project):
                    continue
                specs_dir = project_dir / "specs"
                if not specs_dir.exists():
                    continue
                for spec_dir in sorted([p for p in specs_dir.iterdir() if p.is_dir()]):
                    try:
                        metadata = service._load_metadata(spec_dir)
                        rows.append({"spec_id": metadata["spec_id"], "project_id": metadata["project_id"], "title": metadata["title"], "status": metadata["status"], "path": str(spec_dir.resolve())})
                    except (KeyError, TypeError, yaml.YAMLError) as exc:
                        raise SpecFactoryError(f"Invalid metadata for spec in {spec_dir}: {exc!r}") from exc
    except (ConfigurationError, SpecFactoryError, OSError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    if json_output:
        console.print_json(data={"specs": rows})
        return
    table = Table(title="Specifications")
    for column in ["Spec ID", "Project", "Title", "Status", "Path"]:
        table.add_column(column)
    for row in rows:
        table.add_row(row["spec_id"], row["project_id"], row["title"], row["status"], row["path"])
    console.print(table)


@spec_app.command("show")
def spec_show(spec_id: str, project: Optional[str] = typer.Option(None, "--project"), json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        validation = service.validate_spec(spec_id, project_id=metadata["project_id"], spec_dir=spec_dir)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    if json_output:
        console.print_json(
            data={
                "spec_id": spec_id,
                "project_id": metadata["project_id"],
                "title": metadata["title"],
                "status": metadata["status"],
                "path": str(spec_dir.resolve()),
                "created": metadata["created_at"],
                "updated": metadata["updated_at"],
                "requirements": len(metadata.get("requirements", [])),
                "open_questions": len(metadata.get("open_questions", [])),
                "validation": "valid" if validation.valid else "invalid",
            }
        )
        return
    table = Table(title=f"Specification {spec_id}")
    for column in ["Field", "Value"]:
        table.add_column(column)
    for field, value in [("project", metadata["project_id"]), ("title", metadata["title"]), ("status", metadata["status"]), ("path", str(spec_dir.resolve())), ("created", metadata["created_at"]), ("updated", metadata["updated_at"]), ("requirements", str(len(metadata.get("requirements", [])))), ("open questions", str(len(metadata.get("open_questions", [])))), ("validation", "valid" if validation.valid else "invalid")]:
        table.add_row(field, value)
    console.print(table)


@spec_app.command("validate")
def spec_validate(
    spec_id: str,
    project: Optional[str] = typer.Option(None, "--project"),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON (output is always JSON)."),
) -> None:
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
        updated = service.transition_spec(spec_id, metadata["project_id"], to, actor=actor, note=note)
    except InvalidTransitionError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    console.print(f"{spec_id}: {metadata['status']} -> {updated.status}", soft_wrap=True)


@spec_app.command("approve")
def spec_approve(spec_id: str, approver: Optional[str] = typer.Option(None, "--approver", "--actor"), note: str = typer.Option("", "--note"), project: Optional[str] = typer.Option(None, "--project")) -> None:
    if not approver:
        raise typer.BadParameter("Missing option '--approver' / '--actor'.", param_hint="--approver")
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        if metadata["status"] != "ready_for_approval":
            raise SpecFactoryError("Approval is only allowed from ready_for_approval")
        updated = service.transition_spec(spec_id, metadata["project_id"], "approved", actor=approver, note=note)
    except (ConfigurationError, SpecFactoryError, InvalidTransitionError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    console.print(f"{spec_id}: {metadata['status']} -> {updated.status}", soft_wrap=True)


@spec_app.command("reject")
def spec_reject(spec_id: str, approver: Optional[str] = typer.Option(None, "--approver", "--actor"), note: str = typer.Option("", "--note"), project: Optional[str] = typer.Option(None, "--project")) -> None:
    if not approver:
        raise typer.BadParameter("Missing option '--approver' / '--actor'.", param_hint="--approver")
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service._load_metadata(spec_dir)
        if metadata["status"] not in {"ready_for_approval", "under_review", "changes_requested"}:
            raise SpecFactoryError("Reject can only be applied to an active spec")
        updated = service.transition_spec(spec_id, metadata["project_id"], "rejected", actor=approver, note=note)
    except (ConfigurationError, SpecFactoryError, InvalidTransitionError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    console.print(f"{spec_id}: {metadata['status']} -> {updated.status}", soft_wrap=True)


@spec_app.command("path")
def spec_path(spec_id: str, project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(str(spec_dir.resolve()))


def _find_spec_dir(service: SpecFactoryService, spec_id: str, project: Optional[str]) -> Path:
    if project:
        spec_dir = service.storage.project_specs_dir(project) / spec_id
        if not spec_dir.exists():
            raise FileNotFoundError(f"Unknown spec: {spec_id}")
        return spec_dir
    candidates = [
        project_dir / "specs" / spec_id
        for project_dir in sorted(service.storage.projects_dir.glob("*"))
        if (project_dir / "specs" / spec_id).exists()
    ]
    if not candidates:
        raise FileNotFoundError(f"Unknown spec: {spec_id}")
    if len(candidates) > 1:
        project_ids = ", ".join(candidate.parent.parent.name for candidate in candidates)
        raise AmbiguousSpecError(f"Spec {spec_id} exists in multiple projects ({project_ids}); pass --project to choose one")
    return candidates[0]


class AmbiguousSpecError(SpecFactoryError):
    """Raised when a spec id matches more than one project and --project was not given."""


if __name__ == "__main__":
    app()
