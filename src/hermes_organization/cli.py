from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Optional
from uuid import uuid4

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from hermes_organization.artifacts import RunArtifact, RunArtifactStore, RunUnreadableError, UnreadableRun
from hermes_organization.config import CONFIG_DIR, ConfigurationError, load_organization_config
from hermes_organization.routing import CostLedger, DeterministicRouter, ModelRegistry, ProviderRegistry, RegistryError
from hermes_organization.specs.service import SpecFactoryError, SpecFactoryService
from hermes_organization.specs.state_machine import ALLOWED_TRANSITIONS, InvalidTransitionError

app = typer.Typer(name="hermes-org", help="External organization and workflow layer for Hermes Agent.", no_args_is_help=True)
spec_app = typer.Typer(name="spec", help="Specification factory commands.", no_args_is_help=True)
route_app = typer.Typer(name="route", help="Routing commands.", no_args_is_help=True)
costs_app = typer.Typer(name="costs", help="Cost ledger commands.", no_args_is_help=True)
app.add_typer(spec_app, name="spec")
app.add_typer(route_app, name="route")
app.add_typer(costs_app, name="costs")

console = Console()

BUDGET_NOT_EVALUATED = "not_evaluated"

# Request fields the inline flags cannot set; stored so inline and --request runs share one shape.
INLINE_REQUEST_DEFAULTS: dict[str, object] = {"privacy": "internal", "context_size": "small", "required_tools": [], "fallback_allowed": False}


def _service() -> SpecFactoryService:
    root = Path(os.environ.get("HERMES_ORG_ROOT", "."))
    return SpecFactoryService(root_dir=root)


def _run_store() -> RunArtifactStore:
    return RunArtifactStore(_service().storage.root_dir)


def _print_error(message: str) -> None:
    # escape: messages embed user/config text that may contain "[/x]", which Rich would parse as markup.
    console.print(f"[bold red]Error:[/bold red] {escape(message)}")


def _json(data: object) -> None:
    typer.echo(json.dumps(data, indent=2, sort_keys=True))


def _request_payload_from_file(path: Path) -> dict[str, object]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise typer.BadParameter(f"cannot read request file {path}: {exc.strerror or exc}") from exc
    except UnicodeDecodeError as exc:
        raise typer.BadParameter(f"request file {path} is not valid UTF-8") from exc
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError) as exc:
            # ValueError covers JSONDecodeError and the int digit-limit error.
            raise typer.BadParameter(f"request file {path} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise typer.BadParameter("request file must contain an object")
        return data
    try:
        import yaml
    except Exception as exc:  # pragma: no cover
        raise typer.BadParameter("YAML support is unavailable") from exc
    try:
        data = yaml.safe_load(raw)
    except (yaml.YAMLError, ValueError, RecursionError) as exc:
        # ValueError covers invalid dates such as 2026-02-30.
        raise typer.BadParameter(f"request file {path} is not valid YAML: {exc}") from exc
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
    except (ValueError, RecursionError):
        payload = {"request": request}
    if not isinstance(payload, dict):
        raise typer.BadParameter("request must be an object")
    return payload


def _load_run(run_id: str) -> RunArtifact:
    try:
        return _run_store().load(run_id)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Unknown run: {run_id}") from exc
    except RunUnreadableError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc


def _warn_unreadable(unreadable: list[UnreadableRun]) -> None:
    for run in unreadable:
        typer.echo(f"Warning: skipping unreadable run {run.run_id}: {run.reason}", err=True)


def _validate_request_keys(payload: dict[str, object]) -> None:
    required = ["project_id", "workflow_id", "task_type", "complexity", "risk", "privacy", "context_size", "required_tools", "budget_usd", "fallback_allowed"]
    missing = [key for key in required if key not in payload]
    if missing:
        raise typer.BadParameter(f"missing required keys: {', '.join(missing)}")


def _normalize_decision(decision: dict[str, object]) -> dict[str, object]:
    """Relabel the legacy hard-coded ``within_budget`` placeholder as ``not_evaluated``.

    Older run artifacts persisted ``within_budget`` although no budget check ever ran.
    """
    evaluation = decision.get("budget_evaluation")
    if isinstance(evaluation, dict) and evaluation.get("status") == "within_budget":
        return {**decision, "budget_evaluation": {**evaluation, "status": BUDGET_NOT_EVALUATED}}
    return decision


def _route_from_request(payload: dict[str, object]) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    workflow = str(payload["workflow_id"])
    task_type = str(payload["task_type"])
    complexity = str(payload["complexity"])
    risk = str(payload["risk"])
    budget = str(payload["budget_usd"])
    decision = DeterministicRouter().route(workflow, task_type, complexity, risk, budget)
    request = dict(payload)
    cost = CostLedger().record(decision, 0, 0)
    cost["budget_usd"] = payload["budget_usd"]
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
        "budget_evaluation": {"budget_usd": payload["budget_usd"], "status": BUDGET_NOT_EVALUATED},
        "fallback_policy": {"fallback_allowed": payload.get("fallback_allowed", False)},
    }
    return request, decision_dict, cost


@app.command()
def doctor(json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    root = _service().storage.root_dir.resolve()
    try:
        config = load_organization_config()
    except ConfigurationError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    areas = [
        ("Providers", config["providers"].get("providers", {})),
        ("Model classes", config["models"].get("model_classes", {})),
        ("Projects", config["projects"].get("projects", {})),
        ("Workflows", config["workflows"].get("workflows", {})),
        ("Permission profiles", config["permissions"].get("permission_profiles", {})),
        ("Approval classes", config["approvals"].get("approval_classes", {})),
    ]
    if json_output:
        _json({"root": str(root), "config_dir": str(CONFIG_DIR), "checks": [{"area": name, "count": len(values), "status": "PASS" if values else "EMPTY"} for name, values in areas]})
        return
    table = Table(title="Hermes Organization Doctor")
    table.add_column("Area")
    table.add_column("Count")
    table.add_column("Status")
    for name, values in areas:
        table.add_row(name, str(len(values)), "PASS" if values else "EMPTY")
    console.print(table)
    # markup=False: paths may contain "[...]" which Rich would swallow as markup.
    console.print(f"root: {root} (HERMES_ORG_ROOT; runs and specs live here)", markup=False, soft_wrap=True)
    console.print(f"config_dir: {CONFIG_DIR} (packaged configuration, not read from root)", markup=False, soft_wrap=True)


@route_app.command("show")
def route_show(run_id: str, json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    try:
        artifact = _load_run(run_id)
    except FileNotFoundError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    data = {"run_id": run_id, "route": _normalize_decision(artifact.routing_decision), "created_at": artifact.created_at}
    if json_output:
        _json(data)
    else:
        console.print_json(data=data)


@route_app.command("list")
def route_list(
    project: Optional[str] = typer.Option(None, "--project"),
    provider: Optional[str] = typer.Option(None, "--provider"),
    workflow: Optional[str] = typer.Option(None, "--workflow"),
    limit: Optional[int] = typer.Option(None, "--limit", min=1, help="Show at most N runs (newest first)."),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
) -> None:
    # Same filter semantics as costs summary.
    listing = _run_store().list()
    if not json_output:
        _warn_unreadable(listing.unreadable)
    artifacts = [a for a in listing.runs if (not project or a.request.get("project_id") == project) and (not provider or a.routing_decision.get("provider_id") == provider) and (not workflow or a.routing_decision.get("workflow_id") == workflow)]
    # Newest first; run_id breaks ties (and runs without created_at sort as the oldest).
    artifacts.sort(key=lambda a: (a.created_at, a.run_id), reverse=True)
    if limit is not None:
        artifacts = artifacts[:limit]
    rows = [{"run_id": a.run_id, "created_at": a.created_at, "workflow": a.routing_decision.get("workflow_id"), "project": a.request.get("project_id"), "provider": a.routing_decision.get("provider_id"), "model_class": a.routing_decision.get("model_class")} for a in artifacts]
    if json_output:
        _json(rows)
        return
    table = Table(title="Runs")
    for column in ["Run ID", "Created at", "Workflow", "Project", "Provider", "Model class"]:
        table.add_column(column)
    for row in rows:
        # escape: run values come from persisted artifacts and may contain "[/x]", which Rich would parse as markup.
        table.add_row(*(escape("" if row[key] is None else str(row[key])) for key in ("run_id", "created_at", "workflow", "project", "provider", "model_class")))
    console.print(table)


@route_app.command("decide")
def route_decide(
    workflow: Optional[str] = typer.Option(None, "--workflow"),
    task_type: Optional[str] = typer.Option(None, "--task-type"),
    complexity: Optional[str] = typer.Option(None, "--complexity"),
    risk: Optional[str] = typer.Option(None, "--risk"),
    budget: Optional[str] = typer.Option(None, "--budget"),
    request: Optional[str] = typer.Option(None, "--request"),
    request_file: Optional[Path] = typer.Option(None, "--request-file"),
    project: Optional[str] = typer.Option(None, "--project", help="Project to attribute an inline decision to (costs summary --project)."),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON."),
) -> None:
    has_request = request is not None or request_file is not None
    if has_request:
        payload = _load_request(request, request_file)
        _validate_request_keys(payload)
    else:
        if None in {workflow, task_type, complexity, risk, budget}:
            raise typer.BadParameter("either request file/request or inline arguments are required")
        payload = {"workflow_id": workflow, "task_type": task_type, "complexity": complexity, "risk": risk, "budget_usd": budget, **deepcopy(INLINE_REQUEST_DEFAULTS)}
        if project:
            payload["project_id"] = project
    try:
        request_obj, decision_dict, cost = _route_from_request(payload)
    except (ConfigurationError, RegistryError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    except ValueError as exc:
        # e.g. str() of an integer beyond the interpreter digit limit.
        raise typer.BadParameter(f"invalid request value: {exc}") from exc
    run_id = f"run-{uuid4().hex[:12]}"
    artifact = RunArtifact.create(run_id, request_obj, decision_dict, cost, events=[{"type": "routing_decision_created"}])
    _run_store().save(artifact)
    output = {"run_id": run_id, "provider_id": decision_dict["provider_id"], "model_class": decision_dict["model_class"], "model_name": decision_dict["model_name"], "routing_status": "decided", "execution_status": "not_started", "provider_called": False, "estimated_cost_usd": None, "actual_cost_usd": None, "routing_reasons": [decision_dict.get("reason", "")], "artifact_path": str(_run_store().path_for(run_id))}
    if json_output:
        _json(output)
    else:
        console.print(f"run_id: {run_id}", markup=False)
        console.print(f"provider: {decision_dict['provider_id']}", markup=False)
        console.print(f"model_class: {decision_dict['model_class']}", markup=False)
        console.print(f"model_name: {decision_dict['model_name']}", markup=False)
        # markup=False: paths may contain "[...]" which Rich would swallow as markup.
        console.print(f"routing_status: {output['routing_status']}", markup=False, soft_wrap=True)
        console.print(f"execution_status: {output['execution_status']}", markup=False, soft_wrap=True)
        console.print("provider_called: False (no provider was called)", markup=False, soft_wrap=True)
        console.print(f"artifact_path: {output['artifact_path']}", markup=False, soft_wrap=True)


@route_app.command("explain")
def route_explain(run_id: str, json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    try:
        artifact = _load_run(run_id)
    except FileNotFoundError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    decision = _normalize_decision(artifact.routing_decision)
    data = {
        "run_id": run_id,
        "request": artifact.request,
        "selected_route": decision,
        "rejected_candidates": decision.get("rejected_candidates", []),
        "budget_evaluation": decision.get("budget_evaluation", {}),
        "fallback_policy": decision.get("fallback_policy", {}),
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
        # escape: provider values come from the registry/config and may contain "[/x]", which Rich would parse as markup.
        table.add_row(*(escape(str(value)) for value in (row["provider_id"], row["enabled"], row["configured"], row["eligibility"], row["ineligibility_reason"] or "", row["credential_source"], ", ".join(row["capabilities"]))))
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
        # escape: model values come from the registry/config and may contain "[/x]", which Rich would parse as markup.
        table.add_row(*(escape(str(value)) for value in (row["model_class"], row["enabled"], row["provider"], row["model"], row["max_output_tokens"], ", ".join(row["allowed_task_types"]))))
    console.print(table)


@route_app.command("registries")
def route_registries(json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    providers = ProviderRegistry().providers
    models = ModelRegistry().model_classes
    if json_output:
        _json(
            {
                "providers": [{"provider_id": pid, "enabled": record.enabled, "status": record.status} for pid, record in providers.items()],
                "models": [{"model_class": mid, "enabled": record.enabled, "provider": record.provider, "model": record.model} for mid, record in models.items()],
            }
        )
        return
    table = Table(title="Registries")
    for column in ["Type", "ID", "Enabled", "Provider / Status"]:
        table.add_column(column)
    for pid, record in providers.items():
        table.add_row("provider", escape(pid), str(record.enabled), escape(record.status))
    for mid, record in models.items():
        table.add_row("model", escape(mid), str(record.enabled), escape(f"{record.provider}:{record.model}"))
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
    listing = _run_store().list()
    artifacts = listing.runs
    unreadable_runs = [{"run_id": run.run_id, "reason": run.reason} for run in listing.unreadable]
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
        "unreadable_runs": unreadable_runs,
    }
    for artifact in filtered:
        pid = str(artifact.routing_decision.get("provider_id"))
        mclass = str(artifact.routing_decision.get("model_class"))
        proj = str(artifact.request.get("project_id"))
        wf = str(artifact.routing_decision.get("workflow_id"))
        for key, value in [("provider_breakdown", pid), ("model_class_breakdown", mclass), ("project_breakdown", proj), ("workflow_breakdown", wf)]:
            summary[key][value] = summary[key].get(value, 0) + 1
    data = {"summary": summary, "unreadable_runs": unreadable_runs, "runs": [{**a.to_dict(), "routing_decision": _normalize_decision(a.routing_decision)} for a in filtered]}
    if json_output:
        _json(data)
    else:
        _warn_unreadable(listing.unreadable)
        console.print_json(data=data)


@spec_app.command("create")
def spec_create(project: str = typer.Option(..., "--project"), title: str = typer.Option(..., "--title"), request: Optional[str] = typer.Option(None, "--request"), request_file: Optional[Path] = typer.Option(None, "--request-file"), created_by: str = typer.Option("human", "--created-by", "--actor")) -> None:
    if (request is None and request_file is None) or (request is not None and request_file is not None):
        raise typer.BadParameter("exactly one of --request or --request-file is required")
    if request_file is not None:
        request = request_file.read_text(encoding="utf-8")
    try:
        spec = _service().create_spec(project, title, request or "", created_by=created_by)
    except (ConfigurationError, SpecFactoryError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    console.print(spec.spec_id, markup=False)


@spec_app.command("list")
def spec_list(project: Optional[str] = typer.Option(None, "--project"), status: Optional[list[str]] = typer.Option(None, "--status", help="Only specs in this state; repeatable."), json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    wanted = set(status or [])
    unknown = sorted(wanted - set(ALLOWED_TRANSITIONS))
    if unknown:
        raise typer.BadParameter(f"unknown status {', '.join(repr(s) for s in unknown)}; valid states: {', '.join(ALLOWED_TRANSITIONS)}", param_hint="--status")
    service = _service()
    root = service.storage.projects_dir
    rows: list[dict[str, str]] = []
    for project_dir in sorted(root.iterdir() if root.exists() else []):
        if not project_dir.is_dir() or (project and project_dir.name != project):
            continue
        specs_dir = project_dir / "specs"
        if not specs_dir.exists():
            continue
        for spec_dir in specs_dir.iterdir():
            if not spec_dir.is_dir():
                continue
            try:
                metadata = service.load_spec(spec_dir)
                row = {"spec_id": str(metadata["spec_id"]), "project_id": str(metadata["project_id"]), "title": str(metadata["title"]), "status": str(metadata["status"]), "updated_at": str(metadata["updated_at"]), "path": str(spec_dir.resolve())}
            except Exception:
                row = {"spec_id": spec_dir.name, "project_id": project_dir.name, "title": "", "status": "unreadable", "updated_at": "", "path": str(spec_dir.resolve())}
            if wanted and row["status"] not in wanted:
                continue
            rows.append(row)
    rows.sort(key=lambda r: (r["project_id"], r["spec_id"]))
    if json_output:
        _json({"specs": rows})
        return
    table = Table(title="Specifications")
    for column in ["Spec ID", "Project", "Title", "Status", "Updated", "Path"]:
        table.add_column(column)
    for row in rows:
        table.add_row(*(escape(str(row[key])) for key in ("spec_id", "project_id", "title", "status", "updated_at", "path")))
    # Piped output has no terminal width to respect: keep every cell on one line.
    out = console
    if not console.is_terminal:
        out = Console(width=max(console.width, console.measure(table, options=console.options.update(width=100_000)).maximum))
    out.print(table)


@spec_app.command("show")
def spec_show(spec_id: str, project: Optional[str] = typer.Option(None, "--project"), json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service.load_spec(spec_dir)
        validation = service.validate_spec(spec_id, project_id=metadata["project_id"], spec_dir=spec_dir)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    fields = [("project", metadata["project_id"]), ("title", metadata["title"]), ("status", metadata["status"]), ("path", str(spec_dir.resolve())), ("created", metadata["created_at"]), ("updated", metadata["updated_at"]), ("requirements", str(len(metadata.get("requirements", [])))), ("open questions", str(len(metadata.get("open_questions", [])))), ("validation", "valid" if validation.valid else "invalid")]
    if json_output:
        _json({"spec_id": spec_id, **dict(fields)})
        return
    table = Table(title=escape(f"Specification {spec_id}"))
    for column in ["Field", "Value"]:
        table.add_column(column)
    for field, value in fields:
        table.add_row(field, escape(value))
    console.print(table)


@spec_app.command("validate")
def spec_validate(spec_id: str, project: Optional[str] = typer.Option(None, "--project"), json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service.load_spec(spec_dir)
        result = service.validate_spec(spec_id, project_id=metadata["project_id"], spec_dir=spec_dir)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    if json_output:
        _json(result.to_dict())
    else:
        console.print_json(data=result.to_dict())
    if not result.valid:
        raise typer.Exit(code=1)


@spec_app.command("transition")
def spec_transition(spec_id: str, to: str = typer.Option(..., "--to"), project: Optional[str] = typer.Option(None, "--project"), actor: str = typer.Option("human", "--actor"), note: str = typer.Option("", "--note")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service.load_spec(spec_dir)
        old_status = metadata["status"]
        service.transition_spec(spec_id, metadata["project_id"], to, actor=actor, note=note)
    except InvalidTransitionError as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(f"{spec_id}: {old_status} -> {to}")


@spec_app.command("approve")
def spec_approve(spec_id: str, approver: str = typer.Option(..., "--approver", "--actor"), note: str = typer.Option("", "--note"), project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service.load_spec(spec_dir)
        if metadata["status"] != "ready_for_approval":
            raise SpecFactoryError("Approval is only allowed from ready_for_approval")
        service.transition_spec(spec_id, metadata["project_id"], "approved", actor=approver, note=note)
    except (ConfigurationError, SpecFactoryError, InvalidTransitionError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(f"{spec_id}: {metadata['status']} -> approved")


@spec_app.command("reject")
def spec_reject(spec_id: str, approver: str = typer.Option(..., "--approver", "--actor"), note: str = typer.Option("", "--note"), project: Optional[str] = typer.Option(None, "--project")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        metadata = service.load_spec(spec_dir)
        if metadata["status"] not in {"ready_for_approval", "under_review", "changes_requested"}:
            raise SpecFactoryError("Reject can only be applied to an active spec")
        service.transition_spec(spec_id, metadata["project_id"], "rejected", actor=approver, note=note)
    except (ConfigurationError, SpecFactoryError, InvalidTransitionError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(f"{spec_id}: {metadata['status']} -> rejected")


@spec_app.command("history")
def spec_history(spec_id: str, project: Optional[str] = typer.Option(None, "--project"), json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
        entries = service.read_history(spec_dir)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    if json_output:
        _json(entries)
        return
    table = Table(title=escape(f"History of {spec_id}"))
    for column in ["Date", "State", "Actor", "Note"]:
        table.add_column(column)
    for entry in entries:
        table.add_row(*(escape(str(entry.get(key, ""))) for key in ("at", "state", "actor", "note")))
    console.print(table)


@spec_app.command("path")
def spec_path(spec_id: str, project: Optional[str] = typer.Option(None, "--project"), json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON.")) -> None:
    service = _service()
    try:
        spec_dir = _find_spec_dir(service, spec_id, project)
    except (ConfigurationError, SpecFactoryError, FileNotFoundError) as exc:
        _print_error(str(exc))
        raise typer.Exit(code=1) from exc
    if json_output:
        _json({"spec_id": spec_id, "path": str(spec_dir.resolve())})
        return
    typer.echo(str(spec_dir.resolve()))


def _find_spec_dir(service: SpecFactoryService, spec_id: str, project: Optional[str]) -> Path:
    if project:
        spec_dir = service.storage.project_specs_dir(project) / spec_id
        if not spec_dir.exists():
            raise FileNotFoundError(f"Unknown spec: {spec_id}")
        return spec_dir
    matches = sorted(c for c in (p / "specs" / spec_id for p in service.storage.projects_dir.glob("*")) if c.exists())
    if not matches:
        raise FileNotFoundError(f"Unknown spec: {spec_id}")
    if len(matches) > 1:
        names = ", ".join(m.parent.parent.name for m in matches)
        raise SpecFactoryError(f"Spec {spec_id} exists in several projects ({names}); pass --project to choose one")
    return matches[0]


if __name__ == "__main__":
    app()
