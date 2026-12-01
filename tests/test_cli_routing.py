from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from hermes_organization.specs.service import SpecFactoryService


def _service(tmp_path: Path) -> SpecFactoryService:
    return SpecFactoryService(root_dir=tmp_path)


def _run_cli(args: list[str], tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{Path(__file__).resolve().parents[1] / 'src'}:{env.get('PYTHONPATH', '')}"
    env["HOME"] = str(tmp_path)
    env["HERMES_ORG_ROOT"] = str(tmp_path)
    exe = shutil.which("hermes-org")
    cmd = [exe, *args] if exe else [sys.executable, "-m", "hermes_organization.cli", *args]
    return subprocess.run(cmd, cwd=Path(__file__).resolve().parents[1], env=env, text=True, capture_output=True)


def test_route_and_costs_commands_subprocess(tmp_path: Path) -> None:
    route_result = _run_cli(["route", "providers"], tmp_path)
    assert route_result.returncode == 0, route_result.stderr
    assert "openai" in route_result.stdout
    costs_result = _run_cli(["costs", "show", "run-unknown"], tmp_path)
    assert costs_result.returncode != 0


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


def test_route_discovery_and_cost_summary_subprocess(tmp_path: Path) -> None:
    providers = _run_cli(["route", "providers"], tmp_path)
    assert providers.returncode == 0, providers.stderr
    assert "openai" in providers.stdout
    models = _run_cli(["route", "models"], tmp_path)
    assert models.returncode == 0, models.stderr
    assert "Models" in models.stdout
    decide = _run_cli(["route", "decide", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"], tmp_path)
    assert decide.returncode == 0, decide.stderr
    assert "run_id" in decide.stdout
    summary = _run_cli(["costs", "summary"], tmp_path)
    assert summary.returncode == 0, summary.stderr
    assert '"summary"' in summary.stdout


def test_inline_route_decide_project_is_attributed_in_costs_summary(tmp_path: Path) -> None:
    inline = ["route", "decide", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"]
    decide = _run_cli([*inline, "--project", "proj-a", "--json"], tmp_path)
    assert decide.returncode == 0, decide.stderr
    explain = _run_cli(["route", "explain", json.loads(decide.stdout)["run_id"], "--json"], tmp_path)
    assert explain.returncode == 0, explain.stderr
    assert json.loads(explain.stdout)["request"]["project_id"] == "proj-a"
    other = _run_cli(inline, tmp_path)
    assert other.returncode == 0, other.stderr
    summary = _run_cli(["costs", "summary", "--project", "proj-a", "--json"], tmp_path)
    assert summary.returncode == 0, summary.stderr
    data = json.loads(summary.stdout)["summary"]
    assert data["total_persisted_runs"] == 1
    assert data["project_breakdown"] == {"proj-a": 1}


def test_route_decide_text_output_shows_artifact_path_and_statuses(tmp_path: Path) -> None:
    root = tmp_path / "[red]" / "a-fairly-long-directory-name-to-force-wrapping-in-narrow-terminals"
    root.mkdir(parents=True)
    inline = ["route", "decide", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"]
    result = _run_cli(inline, root)
    assert result.returncode == 0, result.stderr
    lines = dict(line.split(": ", 1) for line in result.stdout.splitlines() if ": " in line)
    assert lines["routing_status"] == "decided"
    assert lines["execution_status"] == "not_started"
    assert "no provider was called" in lines["provider_called"]
    artifact_path = Path(lines["artifact_path"])
    assert "[red]" in artifact_path.parts
    assert artifact_path.name == lines["run_id"]
    assert artifact_path.exists()


def _assert_clean_failure(result: subprocess.CompletedProcess[str], code: int) -> None:
    assert result.returncode == code, result.stdout + result.stderr
    assert "Traceback" not in result.stderr
    assert "Traceback" not in result.stdout


def test_route_decide_bad_request_files_have_no_traceback(tmp_path: Path) -> None:
    cases = {
        "bad.json": "{not json",
        "list.json": "[1, 2]",
        "bigint.json": '{"x": ' + "9" * 5000 + "}",
        "deep.json": "[" * 200000,
        "badyaml.yaml": "a: [unclosed",
        "baddate.yaml": "date: 2026-02-30\n",
        "scalar.yaml": "just text",
    }
    for name, content in cases.items():
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        _assert_clean_failure(_run_cli(["route", "decide", "--request-file", str(path)], tmp_path), 2)
    binary = tmp_path / "binary.json"
    binary.write_bytes(b"\xff\xfe\x00")
    _assert_clean_failure(_run_cli(["route", "decide", "--request-file", str(binary)], tmp_path), 2)


def test_route_decide_missing_or_directory_request_file(tmp_path: Path) -> None:
    _assert_clean_failure(_run_cli(["route", "decide", "--request-file", str(tmp_path / "nope.json")], tmp_path), 2)
    _assert_clean_failure(_run_cli(["route", "decide", "--request-file", str(tmp_path)], tmp_path), 2)


def test_route_decide_unknown_workflow_prints_error_exit_1(tmp_path: Path) -> None:
    result = _run_cli(["route", "decide", "--workflow", "no_such_workflow", "--task-type", "x", "--complexity", "low", "--risk", "low", "--budget", "1"], tmp_path)
    _assert_clean_failure(result, 1)
    request = json.dumps({"project_id": "p", "workflow_id": "no_such_workflow", "task_type": "x", "complexity": "low", "risk": "low", "privacy": "internal", "context_size": "small", "required_tools": [], "budget_usd": 1, "fallback_allowed": False})
    _assert_clean_failure(_run_cli(["route", "decide", "--request", request], tmp_path), 1)


def test_error_messages_with_rich_markup_are_printed_literally(tmp_path: Path) -> None:
    # An unmatched closing tag would make Rich raise MarkupError if the message were parsed as markup.
    name = "bad[/red]"
    result = _run_cli(["route", "decide", "--workflow", name, "--task-type", "x", "--complexity", "low", "--risk", "low", "--budget", "1"], tmp_path)
    _assert_clean_failure(result, 1)
    assert name in result.stdout.replace("\n", "") + result.stderr.replace("\n", "")
    assert "MarkupError" not in result.stdout + result.stderr
    for args in (["route", "show", name], ["route", "explain", name], ["costs", "show", name], ["spec", "show", name], ["spec", "path", name], ["spec", "validate", name], ["spec", "transition", name, "--to", "approved"]):
        failed = _run_cli(args, tmp_path)
        _assert_clean_failure(failed, 1)
        assert name in failed.stdout.replace("\n", "") + failed.stderr.replace("\n", ""), args


def test_user_text_with_rich_markup_is_not_swallowed_in_tables(tmp_path: Path) -> None:
    created = _run_cli(["spec", "create", "--project", "hermes-organization", "--title", "T [/red] [bold]x[/bold]", "--request", "Add a thing"], tmp_path)
    assert created.returncode == 0, created.stderr
    listed = _run_cli(["spec", "list"], tmp_path)
    assert listed.returncode == 0, listed.stderr
    assert "[/red]" in listed.stdout and "[bold]x[/bold]" in listed.stdout


def _json_ok(args: list[str], tmp_path: Path) -> dict[str, object]:
    result = _run_cli(args, tmp_path)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_read_commands_accept_json(tmp_path: Path) -> None:
    doctor = _json_ok(["doctor", "--json"], tmp_path)
    assert {check["area"] for check in doctor["checks"]} >= {"Providers", "Projects"}
    registries = _json_ok(["route", "registries", "--json"], tmp_path)
    assert any(p["provider_id"] == "openai" for p in registries["providers"])
    assert registries["models"]

    assert _json_ok(["spec", "list", "--json"], tmp_path) == {"specs": []}
    created = _run_cli(["spec", "create", "--project", "hermes-organization", "--title", "T", "--request", "Add a thing"], tmp_path)
    assert created.returncode == 0, created.stderr
    spec_id = created.stdout.strip().splitlines()[-1]

    listed = _json_ok(["spec", "list", "--json"], tmp_path)
    assert [s["spec_id"] for s in listed["specs"]] == [spec_id]
    shown = _json_ok(["spec", "show", spec_id, "--json"], tmp_path)
    assert shown["spec_id"] == spec_id and shown["project"] == "hermes-organization"
    path = _json_ok(["spec", "path", spec_id, "--json"], tmp_path)
    assert path["spec_id"] == spec_id and Path(path["path"]).is_dir()
    validate = _run_cli(["spec", "validate", spec_id, "--json"], tmp_path)
    assert "valid" in json.loads(validate.stdout)

    request = json.dumps({"project_id": "hermes-organization", "workflow_id": "system_diagnostic", "task_type": "classification", "complexity": "low", "risk": "low", "privacy": "internal", "context_size": "small", "required_tools": [], "budget_usd": 0.25, "fallback_allowed": False})
    run_id = _json_ok(["route", "decide", "--request", request, "--json"], tmp_path)["run_id"]
    assert _json_ok(["route", "show", run_id, "--json"], tmp_path)["run_id"] == run_id


def test_doctor_reports_resolved_root_and_config_dir(tmp_path: Path) -> None:
    data = _json_ok(["doctor", "--json"], tmp_path)
    assert data["root"] == str(tmp_path.resolve())
    assert Path(data["config_dir"]).name == "config"
    text = _run_cli(["doctor"], tmp_path)
    assert text.returncode == 0, text.stderr
    assert f"root: {tmp_path.resolve()}" in text.stdout.replace("\n", "")


def _stored_artifact(tmp_path: Path, run_id: str) -> dict[str, object]:
    return json.loads((tmp_path / "runtime" / "runs" / run_id / "artifact.json").read_text(encoding="utf-8"))


_INLINE = ["route", "decide", "--workflow", "spec_factory", "--task-type", "implementation", "--complexity", "complex", "--risk", "medium", "--budget", "medium"]


def test_new_runs_do_not_claim_budget_was_evaluated(tmp_path: Path) -> None:
    run_id = _json_ok([*_INLINE, "--json"], tmp_path)["run_id"]
    # Read the stored artifact: 'route explain' relabels a persisted within_budget on read.
    stored = _stored_artifact(tmp_path, run_id)
    assert stored["routing_decision"]["budget_evaluation"]["status"] == "not_evaluated"
    explain = _json_ok(["route", "explain", run_id, "--json"], tmp_path)
    assert explain["budget_evaluation"]["status"] == "not_evaluated"
    assert explain["request"]["budget_usd"] == "medium"
    assert _json_ok(["costs", "show", run_id, "--json"], tmp_path)["cost"]["budget_usd"] == "medium"


def test_historical_within_budget_is_not_evaluated_everywhere(tmp_path: Path) -> None:
    run_id = _json_ok([*_INLINE, "--json"], tmp_path)["run_id"]
    artifact_file = tmp_path / "runtime" / "runs" / run_id / "artifact.json"
    data = json.loads(artifact_file.read_text(encoding="utf-8"))
    data["routing_decision"]["budget_evaluation"]["status"] = "within_budget"
    artifact_file.write_text(json.dumps(data), encoding="utf-8")
    assert _json_ok(["route", "explain", run_id, "--json"], tmp_path)["budget_evaluation"]["status"] == "not_evaluated"
    assert _json_ok(["route", "show", run_id, "--json"], tmp_path)["route"]["budget_evaluation"]["status"] == "not_evaluated"
    summary = _json_ok(["costs", "summary", "--json"], tmp_path)
    assert [run["routing_decision"]["budget_evaluation"]["status"] for run in summary["runs"]] == ["not_evaluated"]


def test_inline_and_request_decisions_share_the_same_shape(tmp_path: Path) -> None:
    inline = ["route", "decide", "--workflow", "system_diagnostic", "--task-type", "classification", "--complexity", "low", "--risk", "low", "--budget", "0.25", "--project", "hermes-organization"]
    inline_id = _json_ok([*inline, "--json"], tmp_path)["run_id"]
    request = json.dumps({"project_id": "hermes-organization", "workflow_id": "system_diagnostic", "task_type": "classification", "complexity": "low", "risk": "low", "privacy": "internal", "context_size": "small", "required_tools": [], "budget_usd": "0.25", "fallback_allowed": False})
    request_id = _json_ok(["route", "decide", "--request", request, "--json"], tmp_path)["run_id"]
    # Compare the complete stored artifacts, not the normalized read views.
    first = _stored_artifact(tmp_path, inline_id)
    second = _stored_artifact(tmp_path, request_id)
    for artifact in (first, second):
        # The request embedded in the decision is the stored request.
        assert artifact["routing_decision"]["request"] == artifact["request"]
    # Only the values that legitimately differ per run are dropped, by explicit top-level path; the nested
    # structures (including the whole request, empty dicts and every default) are compared as stored.
    per_run_fields = ("run_id", "created_at")
    for artifact in (first, second):
        for field in per_run_fields:
            assert artifact.pop(field)
    assert first == second
    # The defaults the inline path fills in must be the ones the --request path was given.
    assert first["request"] == {
        "project_id": "hermes-organization",
        "workflow_id": "system_diagnostic",
        "task_type": "classification",
        "complexity": "low",
        "risk": "low",
        "privacy": "internal",
        "context_size": "small",
        "required_tools": [],
        "budget_usd": "0.25",
        "fallback_allowed": False,
    }
    assert first["routing_decision"]["budget_evaluation"] == {"budget_usd": "0.25", "status": "not_evaluated"}
    assert first["routing_decision"]["fallback_policy"] == {"fallback_allowed": False}


def test_equivalence_comparison_detects_a_drifted_default(tmp_path: Path) -> None:
    inline = ["route", "decide", "--workflow", "system_diagnostic", "--task-type", "classification", "--complexity", "low", "--risk", "low", "--budget", "0.25", "--project", "hermes-organization"]
    inline_id = _json_ok([*inline, "--json"], tmp_path)["run_id"]
    request = json.dumps({"project_id": "hermes-organization", "workflow_id": "system_diagnostic", "task_type": "classification", "complexity": "low", "risk": "low", "privacy": "confidential", "context_size": "small", "required_tools": [], "budget_usd": "0.25", "fallback_allowed": False})
    request_id = _json_ok(["route", "decide", "--request", request, "--json"], tmp_path)["run_id"]
    first = _stored_artifact(tmp_path, inline_id)
    second = _stored_artifact(tmp_path, request_id)
    for artifact in (first, second):
        del artifact["run_id"], artifact["created_at"]
    assert first != second


def _hostile_config(tmp_path: Path) -> Path:
    config = tmp_path / "config"
    shutil.copytree(Path(__file__).resolve().parents[1] / "config", config)
    (config / "models.yaml").write_text(
        """version: 1
model_classes:
  "bad[/red]":
    description: d
    provider: "prov[/blue]"
    model: "bad[/red]"
    enabled: true
    max_output_tokens: 10
    allowed_task_types: ["task[/green]", "[bold]x"]
  trailing_backslash:
    description: d
    provider: openai
    model: 'model\\'
    enabled: true
    max_output_tokens: 10
    allowed_task_types: [planning]
""",
        encoding="utf-8",
    )
    (config / "providers.yaml").write_text(
        """version: 1
providers:
  "prov[/blue]":
    enabled: true
    managed_by: "mgr[/yellow]"
    status: "st[/magenta]"
    purpose: ["cap[/cyan]", "[bold]y"]
""",
        encoding="utf-8",
    )
    return config


def test_registry_tables_print_markup_like_values_literally(tmp_path: Path, monkeypatch) -> None:
    from typer.testing import CliRunner

    from hermes_organization import cli, routing

    monkeypatch.setattr(routing, "CONFIG_DIR", _hostile_config(tmp_path))
    monkeypatch.setenv("HERMES_ORG_ROOT", str(tmp_path))
    monkeypatch.setattr(cli.console, "width", 400)
    runner = CliRunner()
    models = runner.invoke(cli.app, ["route", "models"])
    assert models.exit_code == 0, models.output
    assert isinstance(models.exception, (type(None), SystemExit))
    rows = [line for line in models.output.splitlines() if "bad[/red]" in line]
    # The class key AND the actual model value both carry the literal; the Model cell is checked on its own.
    assert rows and rows[0].count("bad[/red]") == 2
    assert "prov[/blue]" in models.output and "task[/green], [bold]x" in models.output
    assert any("trailing_backslash" in line and "model\\" in line for line in models.output.splitlines())
    providers = runner.invoke(cli.app, ["route", "providers"])
    assert providers.exit_code == 0, providers.output
    assert isinstance(providers.exception, (type(None), SystemExit))
    for literal in ("prov[/blue]", "mgr[/yellow]", "st[/magenta]","cap[/cyan], [bold]y"):
        assert literal in providers.output
    registries = runner.invoke(cli.app, ["route", "registries"])
    assert registries.exit_code == 0, registries.output
    assert "bad[/red]" in registries.output and "prov[/blue]:bad[/red]" in registries.output


def _seed_run(tmp_path: Path, run_id: str, created_at: str, project: str | None, workflow: str, provider: str, model_class: str) -> None:
    from hermes_organization.artifacts import RunArtifact, RunArtifactStore

    request = {"workflow_id": workflow} if project is None else {"project_id": project, "workflow_id": workflow}
    decision = {"workflow_id": workflow, "provider_id": provider, "model_class": model_class}
    RunArtifactStore(tmp_path).save(RunArtifact(run_id=run_id, created_at=created_at, request=request, routing_decision=decision, costs={}, events=[]))


def _seed_runs(tmp_path: Path) -> None:
    _seed_run(tmp_path, "run-b", "2026-01-02T00:00:00+00:00", "proj-a", "wf-1", "openai", "fast")
    _seed_run(tmp_path, "run-c", "2026-01-03T00:00:00+00:00", "proj-b", "wf-2", "anthropic", "strong")
    _seed_run(tmp_path, "run-a", "2026-01-01T00:00:00+00:00", None, "wf-1", "openai", "fast")


def _listed_ids(args: list[str], tmp_path: Path) -> list[str]:
    return [row["run_id"] for row in _json_ok(["route", "list", *args, "--json"], tmp_path)]


def test_route_list_orders_newest_first_with_json_fields(tmp_path: Path) -> None:
    _seed_runs(tmp_path)
    rows = _json_ok(["route", "list", "--json"], tmp_path)
    assert [row["run_id"] for row in rows] == ["run-c", "run-b", "run-a"]
    assert rows[0] == {"run_id": "run-c", "created_at": "2026-01-03T00:00:00+00:00", "workflow": "wf-2", "project": "proj-b", "provider": "anthropic", "model_class": "strong"}
    assert rows[2]["project"] is None
    text = _run_cli(["route", "list"], tmp_path)
    assert text.returncode == 0, text.stderr
    assert text.stdout.index("run-c") < text.stdout.index("run-b") < text.stdout.index("run-a")


def test_route_list_filters_and_limit(tmp_path: Path) -> None:
    _seed_runs(tmp_path)
    assert _listed_ids(["--project", "proj-a"], tmp_path) == ["run-b"]
    assert _listed_ids(["--workflow", "wf-1"], tmp_path) == ["run-b", "run-a"]
    assert _listed_ids(["--provider", "anthropic"], tmp_path) == ["run-c"]
    assert _listed_ids(["--workflow", "wf-1", "--provider", "openai", "--project", "proj-a"], tmp_path) == ["run-b"]
    assert _listed_ids(["--project", "nope"], tmp_path) == []
    assert _listed_ids(["--limit", "2"], tmp_path) == ["run-c", "run-b"]
    assert _listed_ids(["--limit", "1", "--workflow", "wf-1"], tmp_path) == ["run-b"]
    assert _run_cli(["route", "list", "--limit", "0"], tmp_path).returncode == 2


def test_route_list_without_runs_directory_prints_empty_table(tmp_path: Path) -> None:
    assert not (tmp_path / "runtime").exists()
    assert _json_ok(["route", "list", "--json"], tmp_path) == []
    result = _run_cli(["route", "list"], tmp_path)
    assert result.returncode == 0, result.stderr
    assert "Run ID" in result.stdout and "run-" not in result.stdout


def test_route_list_escapes_markup_in_values(tmp_path: Path, monkeypatch) -> None:
    from typer.testing import CliRunner

    from hermes_organization import cli

    _seed_run(tmp_path, "run-x", "2026-01-01T00:00:00+00:00", "proj[/red]", "wf[bold]x[/bold]", "prov[/blue]", "mc[/green]")
    monkeypatch.setenv("HERMES_ORG_ROOT", str(tmp_path))
    monkeypatch.setattr(cli.console, "width", 400)
    result = CliRunner().invoke(cli.app, ["route", "list"])
    assert result.exit_code == 0, result.output
    for literal in ("proj[/red]", "wf[bold]x[/bold]", "prov[/blue]", "mc[/green]"):
        assert literal in result.output


def _seed_costed_run(tmp_path: Path, run_id: str, cost: float) -> None:
    from hermes_organization.artifacts import RunArtifact, RunArtifactStore

    RunArtifactStore(tmp_path).save(RunArtifact(run_id=run_id, created_at="2026-01-01T00:00:00+00:00", request={"project_id": "p"}, routing_decision={"provider_id": "openai"}, costs={"estimated_cost_usd": cost, "actual_cost_usd": cost, "execution_status": "completed"}, events=[]))


def _seed_damaged_runs(tmp_path: Path) -> None:
    _seed_costed_run(tmp_path, "run-ok", 2.0)
    _seed_costed_run(tmp_path, "run-trunc", 1.0)
    (tmp_path / "runtime" / "runs" / "run-trunc" / "artifact.json").write_text('{"run_id": "run-trunc", "re', encoding="utf-8")
    _seed_costed_run(tmp_path, "run-nocosts", 1.0)
    (tmp_path / "runtime" / "runs" / "run-nocosts" / "costs.json").unlink()
    (tmp_path / "runtime" / "runs" / "run-empty").mkdir(parents=True)


def test_costs_summary_tolerates_damaged_runs(tmp_path: Path) -> None:
    _seed_damaged_runs(tmp_path)
    data = _json_ok(["costs", "summary", "--json"], tmp_path)
    summary = data["summary"]
    assert summary["total_persisted_runs"] == 1
    assert summary["estimated_total_usd"] == 2.0 and summary["actual_total_usd"] == 2.0
    assert summary["runs_with_unknown_costs"] == 0
    assert {u["run_id"] for u in summary["unreadable_runs"]} == {"run-trunc", "run-nocosts", "run-empty"}
    assert all(u["reason"] for u in summary["unreadable_runs"])
    assert data["unreadable_runs"] == summary["unreadable_runs"]
    text = _run_cli(["costs", "summary"], tmp_path)
    assert text.returncode == 0, text.stderr
    assert "Traceback" not in text.stderr
    for run_id in ("run-trunc", "run-nocosts", "run-empty"):
        assert run_id in text.stderr
    assert [row["run_id"] for row in _json_ok(["route", "list", "--json"], tmp_path)] == ["run-ok"]


def test_single_run_commands_report_unreadable_run(tmp_path: Path) -> None:
    _seed_damaged_runs(tmp_path)
    for command in (["route", "show"], ["route", "explain"], ["costs", "show"]):
        for run_id in ("run-trunc", "run-nocosts", "run-empty"):
            result = _run_cli([*command, run_id], tmp_path)
            assert result.returncode == 1, (command, run_id)
            assert f"Error: run {run_id} is unreadable: " in result.stdout
            assert "Traceback" not in result.stdout + result.stderr
        assert _run_cli([*command, "run-ok"], tmp_path).returncode == 0
        assert _run_cli([*command, "nope"], tmp_path).returncode == 1
