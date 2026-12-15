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


def _flat(text: str) -> str:
    # Rich wraps long lines and draws boxes around usage errors; drop that noise.
    return "".join(ch for ch in text if ch.isalnum() or ch in "/._-:")


def _invoke(args: list[str], monkeypatch, tmp_path: Path):
    from typer.testing import CliRunner

    from hermes_organization import cli as cli_module

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_ORG_ROOT", str(tmp_path))
    return CliRunner().invoke(cli_module.app, args)


def _assert_clean_failure(result, exit_codes: set[int]) -> None:
    assert result.exit_code in exit_codes
    assert "Traceback" not in result.output
    assert isinstance(result.exception, SystemExit)


def test_route_decide_unknown_workflow_inline_exits_cleanly(monkeypatch, tmp_path: Path) -> None:
    result = _invoke(["route", "decide", "--workflow", "no_such_workflow", "--task-type", "classification", "--complexity", "low", "--risk", "low", "--budget", "low"], monkeypatch, tmp_path)
    _assert_clean_failure(result, {1})
    assert "Error:" in result.output
    assert "no_such_workflow" in result.output


def test_route_decide_unknown_workflow_request_exits_cleanly(monkeypatch, tmp_path: Path) -> None:
    payload = {"project_id": "hermes-organization", "workflow_id": "no_such_workflow", "task_type": "classification", "complexity": "low", "risk": "low", "privacy": "internal", "context_size": "small", "required_tools": [], "budget_usd": 0.25, "fallback_allowed": False}
    result = _invoke(["route", "decide", "--request", json.dumps(payload)], monkeypatch, tmp_path)
    _assert_clean_failure(result, {1})
    assert "Error:" in result.output
    assert "no_such_workflow" in result.output


def test_route_decide_malformed_json_request_file(monkeypatch, tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    result = _invoke(["route", "decide", "--request-file", str(bad)], monkeypatch, tmp_path)
    _assert_clean_failure(result, {2})
    assert _flat(str(bad)) in _flat(result.output)
    assert "notvalidJSON" in _flat(result.output)


def test_route_decide_missing_request_file(monkeypatch, tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    result = _invoke(["route", "decide", "--request-file", str(missing)], monkeypatch, tmp_path)
    _assert_clean_failure(result, {2})
    assert _flat(str(missing)) in _flat(result.output)


def test_route_decide_non_object_json_request_file(monkeypatch, tmp_path: Path) -> None:
    listed = tmp_path / "list.json"
    listed.write_text("[1, 2]", encoding="utf-8")
    result = _invoke(["route", "decide", "--request-file", str(listed)], monkeypatch, tmp_path)
    _assert_clean_failure(result, {2})
    assert _flat(str(listed)) in _flat(result.output)
    assert "mustcontainanobject" in _flat(result.output)


_INLINE = ["route", "decide", "--workflow", "system_diagnostic", "--task-type", "classification", "--complexity", "low", "--risk", "low", "--budget", "low"]
_PAYLOAD = {"project_id": "hermes-organization", "workflow_id": "system_diagnostic", "task_type": "classification", "complexity": "low", "risk": "low", "privacy": "internal", "context_size": "small", "required_tools": [], "budget_usd": 0.25, "fallback_allowed": False}


def test_route_decide_human_output_shows_status_and_artifact(monkeypatch, tmp_path: Path) -> None:
    result = _invoke(_INLINE, monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output
    assert "routing_status: decided" in result.output
    assert "execution_status: not_started" in result.output
    assert "provider_called: false" in result.output
    lines = result.output.splitlines()
    artifact_line = next(line for line in lines if line.startswith("artifact_path:"))
    run_id = next(line for line in lines if line.startswith("run_id:")).split(": ", 1)[1]
    assert run_id in artifact_line
    assert Path(artifact_line.split(": ", 1)[1].strip()).exists()


def test_route_decide_json_output_unchanged(monkeypatch, tmp_path: Path) -> None:
    result = _invoke([*_INLINE, "--json"], monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert set(data) == {"run_id", "provider_id", "model_class", "model_name", "routing_status", "execution_status", "provider_called", "estimated_cost_usd", "actual_cost_usd", "routing_reasons", "artifact_path"}
    assert data["provider_called"] is False


def _root_line(output: str) -> str:
    return next(line for line in output.splitlines() if line.startswith("Root: "))


def test_route_decide_inline_text_prints_resolved_root(monkeypatch, tmp_path: Path) -> None:
    result = _invoke(_INLINE, monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output
    assert _root_line(result.output) == f"Root: {tmp_path.resolve()}"


def test_route_decide_request_file_text_prints_resolved_root(monkeypatch, tmp_path: Path) -> None:
    request_file = tmp_path / "request.json"
    request_file.write_text(json.dumps(_PAYLOAD), encoding="utf-8")
    result = _invoke(["route", "decide", "--request-file", str(request_file)], monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output
    assert _root_line(result.output) == f"Root: {tmp_path.resolve()}"


def test_route_decide_json_has_no_root(monkeypatch, tmp_path: Path) -> None:
    result = _invoke([*_INLINE, "--json"], monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output
    assert "Root" not in json.loads(result.output)
    assert "Root:" not in result.output


def test_route_decide_project_conflicts_with_request(monkeypatch, tmp_path: Path) -> None:
    result = _invoke(["route", "decide", "--project", "other", "--request", json.dumps(_PAYLOAD)], monkeypatch, tmp_path)
    assert result.exit_code == 2
    assert "doesnotmatch" in _flat(result.output)


def test_route_decide_project_matching_request_ok(monkeypatch, tmp_path: Path) -> None:
    result = _invoke(["route", "decide", "--project", "hermes-organization", "--request", json.dumps(_PAYLOAD), "--json"], monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output


def test_route_decide_project_with_request_missing_project_id_still_required(monkeypatch, tmp_path: Path) -> None:
    payload = {k: v for k, v in _PAYLOAD.items() if k != "project_id"}
    result = _invoke(["route", "decide", "--project", "hermes-organization", "--request", json.dumps(payload)], monkeypatch, tmp_path)
    assert result.exit_code == 2
    assert "project_id" in result.output


_TAIL_KEYS = ["routing_status", "execution_status", "provider_called", "estimated_cost_usd", "actual_cost_usd", "request", "rejected_candidates", "budget_evaluation", "fallback_policy"]


def _saved_run(output: str, tmp_path: Path) -> dict[str, dict]:
    run_id = json.loads(output)["run_id"]
    run_dir = next(tmp_path.rglob(run_id))
    return {name: json.loads((run_dir / f"{name}.json").read_text(encoding="utf-8")) for name in ["request", "routing-decision", "costs"]}


def test_route_decide_inline_artifact_contents(monkeypatch, tmp_path: Path) -> None:
    result = _invoke([*_INLINE, "--project", "hermes-organization", "--json"], monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output
    saved = _saved_run(result.output, tmp_path)
    request, decision, cost = saved["request"], saved["routing-decision"], saved["costs"]
    expected_request = {"workflow_id": "system_diagnostic", "task_type": "classification", "complexity": "low", "risk": "low", "budget_usd": "low", "project_id": "hermes-organization"}
    assert request == expected_request
    assert list(request) == list(expected_request)
    assert list(decision)[-len(_TAIL_KEYS):] == _TAIL_KEYS
    assert {k: decision[k] for k in _TAIL_KEYS} == {"routing_status": "decided", "execution_status": "not_started", "provider_called": False, "estimated_cost_usd": None, "actual_cost_usd": None, "request": expected_request, "rejected_candidates": [], "budget_evaluation": {"budget_usd": "low", "status": "within_budget"}, "fallback_policy": {"fallback_allowed": False}}
    assert cost == {"estimated_cost_usd": None, "actual_cost_usd": None, "provider_called": False, "execution_status": "not_started", "budget_usd": "low"}
    assert list(cost) == ["estimated_cost_usd", "actual_cost_usd", "provider_called", "execution_status", "budget_usd"]


def test_route_decide_request_artifact_contents(monkeypatch, tmp_path: Path) -> None:
    payload = {**_PAYLOAD, "fallback_allowed": True}
    result = _invoke(["route", "decide", "--request", json.dumps(payload), "--json"], monkeypatch, tmp_path)
    assert result.exit_code == 0, result.output
    saved = _saved_run(result.output, tmp_path)
    request, decision, cost = saved["request"], saved["routing-decision"], saved["costs"]
    assert request == payload
    assert list(request) == list(payload)
    assert list(decision)[-len(_TAIL_KEYS):] == _TAIL_KEYS
    assert {k: decision[k] for k in _TAIL_KEYS} == {"routing_status": "decided", "execution_status": "not_started", "provider_called": False, "estimated_cost_usd": None, "actual_cost_usd": None, "request": payload, "rejected_candidates": [], "budget_evaluation": {"budget_usd": 0.25, "status": "within_budget"}, "fallback_policy": {"fallback_allowed": True}}
    assert list(cost) == ["route", "prompt_tokens", "completion_tokens", "total_tokens", "unit_cost", "cost", "estimated_cost_usd", "actual_cost_usd", "provider_called", "execution_status"]
    assert (cost["estimated_cost_usd"], cost["actual_cost_usd"], cost["provider_called"], cost["execution_status"]) == (None, None, False, "not_started")
    assert (cost["prompt_tokens"], cost["completion_tokens"], cost["total_tokens"]) == (0, 0, 0)
    assert cost["route"] == {k: decision[k] for k in cost["route"]}
