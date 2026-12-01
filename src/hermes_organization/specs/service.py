from __future__ import annotations

import json
from datetime import datetime, timezone, date
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from hermes_organization.config import ConfigurationError, CONFIG_DIR, load_yaml
from hermes_organization.specs.identifiers import (
    build_spec_id,
    is_valid_acceptance_id,
    is_valid_requirement_id,
    is_valid_spec_id,
    normalize_slug,
)
from hermes_organization.specs.models import (
    ALLOWED_REQUIREMENT_PRIORITIES,
    ALLOWED_REQUIREMENT_TYPES,
    ALLOWED_STATUSES,
    Specification,
    SpecificationValidationResult,
    ValidationIssue,
)
from hermes_organization.specs.state_machine import ALLOWED_TRANSITIONS, SpecStateMachine
from hermes_organization.specs.storage import SpecStorage


class SpecFactoryError(RuntimeError):
    pass


class SpecValidationError(SpecFactoryError):
    pass


class SpecFactoryService:
    def __init__(self, root_dir: Path | None = None):
        self.storage = SpecStorage(root_dir=root_dir)
        self.root_dir = self.storage.root_dir
        self.repo_root = Path(__file__).resolve().parents[3]
        self.templates_dir = self.repo_root / "templates" / "spec-factory"
        self.schema_path = self.repo_root / "schemas" / "spec-metadata.schema.json"
        self.state_machine = SpecStateMachine()

    def _utcnow(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _load_schema(self) -> dict[str, Any]:
        return json.loads(self.schema_path.read_text(encoding="utf-8"))

    def _workflow(self) -> dict[str, Any]:
        workflows = load_yaml(CONFIG_DIR / "workflows.yaml")["workflows"]
        workflow = workflows.get("spec_factory")
        if not workflow:
            raise ConfigurationError("Workflow spec_factory is not configured")
        return workflow

    def _project(self, project_id: str) -> dict[str, Any]:
        projects = load_yaml(CONFIG_DIR / "projects.yaml")["projects"]
        project = projects.get(project_id)
        if not project:
            raise ConfigurationError(f"Unknown project: {project_id}")
        return project

    def _next_sequence(self, project_specs_dir: Path, created_on: date) -> int:
        if not project_specs_dir.exists():
            return 1
        prefix = f"SPEC-{created_on:%Y%m%d}-"
        highest = 0
        for child in project_specs_dir.iterdir():
            if not child.is_dir() or not child.name.startswith(prefix):
                continue
            parts = child.name.split("-")
            if len(parts) >= 3 and parts[2].isdigit():
                highest = max(highest, int(parts[2]))
        return highest + 1

    def _template_context(self, **kwargs: Any) -> dict[str, Any]:
        return {k: v for k, v in kwargs.items()}

    def create_spec(self, project_id: str, title: str, request: str, created_by: str = "human") -> Specification:
        self._project(project_id)
        workflow = self._workflow()
        created_on = datetime.now(timezone.utc).date()
        specs_dir = self.storage.project_specs_dir(project_id)
        specs_dir.mkdir(parents=True, exist_ok=True)
        seq = self._next_sequence(specs_dir, created_on)
        spec_id = build_spec_id(created_on, seq, title)
        spec_dir = specs_dir / spec_id
        if spec_dir.exists():
            raise SpecFactoryError(f"Specification already exists: {spec_id}")

        spec_dir.mkdir(parents=False, exist_ok=False)
        slug = normalize_slug(title)
        now = self._utcnow()
        requirement = {
            "id": "REQ-001",
            "title": "Capture and refine the project request",
            "priority": "must",
            "type": "research",
            "status": "open",
            "acceptance_criteria": [
                {"id": "AC-001", "text": "The informal request is preserved verbatim in the brief and metadata."}
            ],
        }
        metadata = {
            "spec_id": spec_id,
            "project_id": project_id,
            "title": title,
            "slug": slug,
            "workflow": "spec_factory",
            "workflow_version": workflow["version"],
            "status": "draft",
            "created_at": now,
            "updated_at": now,
            "created_by": created_by,
            "request_source": "inline_request",
            "model_class": workflow["model_class"],
            "permission_profile": workflow["permission_profile"],
            "approval_required": True,
            "requirements": [requirement],
            "open_questions": ["What is the minimum viable scope?"],
            "artifacts": {
                "metadata": "metadata.yaml",
                "brief": "brief.md",
                "research": "research.md",
                "spec": "spec.md",
                "decisions": "decisions.md",
                "acceptance": "acceptance.md",
                "plan": "plan.md",
                "tasks": "tasks.md",
                "validation": "validation.json",
            },
            "request": request,
            "approval": None,
        }
        self._write_spec_files(spec_dir, metadata, request)
        return Specification.from_metadata(metadata | {"history_path": str(spec_dir / "state-history.jsonl")})

    def _write_spec_files(self, spec_dir: Path, metadata: dict[str, Any], request: str) -> None:
        template_ctx = self._template_context(
            title=metadata["title"],
            project_id=metadata["project_id"],
            spec_id=metadata["spec_id"],
            request=request,
        )
        files = {
            "metadata.yaml": yaml.safe_dump(metadata, sort_keys=False),
            "brief.md": self._render_brief(**template_ctx),
            "research.md": self._render_research(**template_ctx),
            "spec.md": self._render_spec(**template_ctx),
            "decisions.md": self._render_decisions(**template_ctx),
            "acceptance.md": self._render_acceptance(**template_ctx),
            "plan.md": self._render_plan(**template_ctx),
            "tasks.md": self._render_tasks(**template_ctx),
        }
        for name, content in files.items():
            (spec_dir / name).write_text(content, encoding="utf-8")
        history = spec_dir / "state-history.jsonl"
        history.write_text(json.dumps({"state": "draft", "at": metadata["created_at"], "actor": metadata["created_by"], "note": "created"}) + "\n", encoding="utf-8")
        validation = self.validate_spec(spec_dir.name, project_id=metadata["project_id"], spec_dir=spec_dir)
        (spec_dir / "validation.json").write_text(json.dumps(validation.to_dict(), indent=2), encoding="utf-8")

    def _render_brief(self, request: str, **ctx: Any) -> str:
        return (
            f"# Brief\n\n## Problem\n{request}\n\n## Objective\nDefine a structured specification workspace.\n\n"
            f"## Users or stakeholders\n- Hermes Organization maintainers\n- Reviewers\n\n## Desired outcome\nA validated spec package ready for human review.\n\n"
            f"## Context\nProject: {ctx['project_id']}\nSpec: {ctx['spec_id']}\n\n## Constraints\n- No implementation code\n- No automatic approval\n\n## Scope\nCreate specification artifacts only.\n\n## Out of scope\nImplementing the requested feature.\n\n## Assumptions\n- Request text is authoritative input.\n\n## Open questions\n- What decisions remain unresolved?\n"
        )

    def _render_research(self, **ctx: Any) -> str:
        return (
            "# Research\n\n## Existing system context\nInspect the Hermes Organization repo before implementation.\n\n"
            "## Relevant repository components\n- config/\n- src/hermes_organization/\n- templates/\n- policies/\n\n## Dependencies\n- YAML configuration\n- JSON Schema validation\n\n## Existing patterns\n- Typer CLI\n- Rich console output\n\n## Alternatives considered\n- LLM-authored research\n- Manual research placeholders\n\n## Risks\n- Unknown requirements may remain open.\n\n## Unknowns\n- External constraints and final prioritization.\n\n## Sources and evidence\n- Repository inspection only; no fabricated findings.\n"
        )

    def _render_spec(self, **ctx: Any) -> str:
        return (
            f"# Spec\n\n## Summary\nSpecification workspace for {ctx['title']}.\n\n## Goals\n- Structure the request\n- Track validation\n\n## Non-goals\n- Deliver the requested implementation\n\n## Functional requirements\n- Preserve the request text\n- Produce structured artifacts\n\n## Non-functional requirements\n- Safe filesystem behavior\n\n## Security requirements\n- No path traversal\n\n## Operational requirements\n- Validate before approval\n\n## Interfaces\n- hermes-org CLI\n\n## Data model\nSee metadata.yaml.\n\n## Error handling\nInvalid input must fail clearly.\n\n## Edge cases\n- Empty or incomplete request data\n\n## Open questions\n- Which requirements remain unresolved?\n"
        )

    def _render_decisions(self, **ctx: Any) -> str:
        return (
            f"# Decisions\n\n## Decision ID\nADR-001\n\n## Context\n{ctx['title']} requires a structured spec lifecycle.\n\n## Decision\nUse a spec factory with explicit human approval gating.\n\n## Alternatives\n- Ad hoc markdown only\n- Direct implementation\n\n## Consequences\n- Slower, safer progression to implementation\n\n## Reversibility\nHigh; artifacts can be superseded.\n\n## Status\nProposed\n"
        )

    def _render_acceptance(self, **ctx: Any) -> str:
        return (
            "# Acceptance\n\n| Requirement | Acceptance Criteria | Test Method | Expected Result | Evidence Location |\n"
            "|---|---|---|---|---|\n"
            "| REQ-001 | AC-001 | CLI + validation | Request is preserved | metadata.yaml / brief.md |\n"
        )

    def _render_plan(self, **ctx: Any) -> str:
        return (
            "# Plan\n\n## Implementation strategy\nCreate a version-controlled spec workspace.\n\n"
            "## Components affected\n- CLI\n- spec package\n- templates\n- validation\n\n## Files expected to change\n- metadata.yaml\n- Markdown artifacts\n\n## Dependencies\n- Workflow configuration\n- Schema validation\n\n## Migration needs\nNone.\n\n## Test strategy\nUnit, CLI, and integration tests.\n\n## Rollout\nEnable spec_factory workflow.\n\n## Rollback\nRemove generated spec directory.\n\n## Risks\nIncomplete metadata generation.\n"
        )

    def _render_tasks(self, **ctx: Any) -> str:
        return (
            "# Tasks\n\n- [ ] TASK-001 (REQ-001) — Owner: spec_author — Dependency: none — Evidence: validation.json\n"
            "- [ ] TASK-002 (REQ-001) — Owner: reviewer — Dependency: TASK-001 — Evidence: approval note\n"
        )

    def _load_metadata(self, spec_dir: Path) -> dict[str, Any]:
        return yaml.safe_load((spec_dir / "metadata.yaml").read_text(encoding="utf-8"))

    def load_spec(self, spec_dir: Path) -> dict[str, Any]:
        """Return the metadata of the spec stored in ``spec_dir`` (public API)."""
        return self._load_metadata(spec_dir)

    def read_history(self, spec_dir: Path) -> list[dict[str, Any]]:
        """Return the entries of ``state-history.jsonl`` in stored (chronological) order.

        A missing or empty file yields an empty list. A line that is not a valid
        JSON object raises ``SpecFactoryError`` naming the 1-based line number.
        """
        history_path = spec_dir / "state-history.jsonl"
        if not history_path.exists():
            return []

        def reject_constant(name: str) -> Any:
            raise ValueError(f"invalid JSON constant {name}")

        try:
            text = history_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise SpecFactoryError(f"Invalid state history {history_path}: not valid UTF-8 ({exc.reason})") from exc
        entries: list[dict[str, Any]] = []
        for number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line, parse_constant=reject_constant)
            except ValueError as exc:
                raise SpecFactoryError(f"Invalid state history {history_path}: line {number} is not valid JSON ({exc})") from exc
            if not isinstance(entry, dict):
                raise SpecFactoryError(f"Invalid state history {history_path}: line {number} is not a JSON object")
            entries.append(entry)
        return entries

    def _check_history(self, spec_dir: Path, status: Any) -> tuple[list[ValidationIssue], list[ValidationIssue]]:
        """Check ``state-history.jsonl`` and return ``(errors, warnings)``.

        Never raises for bad file contents: every problem becomes an issue.
        """
        history_path = spec_dir / "state-history.jsonl"
        errors: list[ValidationIssue] = []
        warnings: list[ValidationIssue] = []
        try:
            text = history_path.read_bytes().decode("utf-8")
        except FileNotFoundError:
            warnings.append(ValidationIssue("warning", "State history file is missing: state-history.jsonl", "state-history.jsonl"))
            return errors, warnings
        except UnicodeDecodeError as exc:
            errors.append(ValidationIssue("error", f"State history is not valid UTF-8 ({exc.reason})", "state-history.jsonl"))
            return errors, warnings
        except OSError as exc:
            errors.append(ValidationIssue("error", f"State history cannot be read: {exc.strerror or type(exc).__name__}", "state-history.jsonl"))
            return errors, warnings

        def reject_constant(name: str) -> Any:
            raise ValueError(f"invalid JSON constant {name}")

        previous_state: str | None = None
        last_state: str | None = None
        last_line_ok = False
        seen = False
        for number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            seen = True
            last_line_ok = False
            try:
                entry = json.loads(line, parse_constant=reject_constant)
            except (ValueError, RecursionError) as exc:
                reason = "too deeply nested" if isinstance(exc, RecursionError) else str(exc)
                errors.append(ValidationIssue("error", f"State history line {number} is not valid JSON ({reason})", "state-history.jsonl"))
                continue
            if not isinstance(entry, dict):
                errors.append(ValidationIssue("error", f"State history line {number} is not a JSON object", "state-history.jsonl"))
                continue
            state = entry.get("state")
            if not isinstance(state, str) or not state:
                errors.append(ValidationIssue("error", f"State history line {number} has no 'state' field", "state-history.jsonl"))
                continue
            if previous_state is not None and state not in ALLOWED_TRANSITIONS.get(previous_state, set()):
                errors.append(
                    ValidationIssue(
                        "error",
                        f"State history line {number} has an inconsistent transition: {previous_state} -> {state}",
                        "state-history.jsonl",
                    )
                )
            previous_state = state
            last_state = state
            last_line_ok = True
        if not seen:
            errors.append(ValidationIssue("error", "State history is empty", "state-history.jsonl"))
        elif last_line_ok and last_state != status:
            errors.append(
                ValidationIssue(
                    "error",
                    f"State history last state '{last_state}' does not match metadata status '{status}'",
                    "state-history.jsonl",
                )
            )
        return errors, warnings

    def validate_spec(self, spec_id: str, project_id: str | None = None, spec_dir: Path | None = None) -> SpecificationValidationResult:
        if spec_dir is None:
            if not project_id:
                raise SpecValidationError("project_id is required when spec_dir is not provided")
            spec_dir = self.storage.project_specs_dir(project_id) / spec_id
        metadata_path = spec_dir / "metadata.yaml"
        errors: list[ValidationIssue] = []
        warnings: list[ValidationIssue] = []
        checks: list[dict[str, Any]] = []
        validated_at = self._utcnow()

        if not metadata_path.exists():
            errors.append(ValidationIssue("error", "metadata.yaml is missing"))
            return SpecificationValidationResult(False, validated_at, spec_id, errors, warnings, checks)

        metadata = self._load_metadata(spec_dir)
        schema = self._load_schema()
        validator = Draft202012Validator(schema)
        for err in validator.iter_errors(metadata):
            errors.append(ValidationIssue("error", err.message, "/".join(str(p) for p in err.path) or None))

        checks.append({"name": "schema", "passed": not errors})
        required_files = ["brief.md", "research.md", "spec.md", "decisions.md", "acceptance.md", "plan.md", "tasks.md", "validation.json"]
        missing = [name for name in required_files if not (spec_dir / name).exists()]
        if missing:
            errors.append(ValidationIssue("error", f"Missing files: {', '.join(missing)}"))
        checks.append({"name": "required_files", "passed": not missing})

        if not is_valid_spec_id(metadata.get("spec_id", "")):
            errors.append(ValidationIssue("error", "Invalid spec_id format"))
        if metadata.get("status") not in ALLOWED_STATUSES:
            errors.append(ValidationIssue("error", "Invalid status"))
        if metadata.get("workflow") != "spec_factory":
            errors.append(ValidationIssue("error", "Unexpected workflow"))
        if metadata.get("permission_profile") != self._workflow()["permission_profile"]:
            errors.append(ValidationIssue("error", "Unknown permission profile"))
        projects = load_yaml(CONFIG_DIR / "projects.yaml").get("projects", {})
        if metadata.get("project_id", "") not in projects:
            errors.append(ValidationIssue("error", "Project missing"))

        req_ids = set()
        ac_ids = set()
        for req in metadata.get("requirements", []):
            req_id = req.get("id", "")
            if not is_valid_requirement_id(req_id) or req_id in req_ids:
                errors.append(ValidationIssue("error", f"Invalid or duplicate requirement id: {req_id}"))
            req_ids.add(req_id)
            if req.get("priority") not in ALLOWED_REQUIREMENT_PRIORITIES:
                errors.append(ValidationIssue("error", f"Invalid requirement priority: {req_id}"))
            if req.get("type") not in ALLOWED_REQUIREMENT_TYPES:
                errors.append(ValidationIssue("error", f"Invalid requirement type: {req_id}"))
            for ac in req.get("acceptance_criteria", []):
                ac_id = ac.get("id", "")
                if not is_valid_acceptance_id(ac_id) or ac_id in ac_ids:
                    errors.append(ValidationIssue("error", f"Invalid or duplicate acceptance id: {ac_id}"))
                ac_ids.add(ac_id)
            if req.get("priority") == "must" and not req.get("acceptance_criteria"):
                errors.append(ValidationIssue("error", f"Must requirement lacks acceptance criteria: {req_id}"))

        if metadata.get("status") == "ready_for_approval" and metadata.get("open_questions"):
            warnings.append(ValidationIssue("warning", "Open questions remain while moving to ready_for_approval"))

        if metadata.get("status") == "approved" and not metadata.get("approval"):
            errors.append(ValidationIssue("error", "Approval metadata missing"))

        history_errors, history_warnings = self._check_history(spec_dir, metadata.get("status"))
        errors.extend(history_errors)
        warnings.extend(history_warnings)
        checks.append({"name": "history", "passed": not history_errors})

        valid = not errors
        result = SpecificationValidationResult(valid, validated_at, metadata["spec_id"], errors, warnings, checks)
        (spec_dir / "validation.json").write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
        return result

    def transition_spec(self, spec_id: str, project_id: str, to_state: str, actor: str, note: str = "") -> Specification:
        spec_dir = self.storage.project_specs_dir(project_id) / spec_id
        metadata = self._load_metadata(spec_dir)
        self.state_machine.validate_transition(metadata["status"], to_state)
        if to_state == "ready_for_approval" and metadata.get("open_questions"):
            raise SpecFactoryError("Cannot move to ready_for_approval while open questions remain")
        metadata["status"] = to_state
        metadata["updated_at"] = self._utcnow()
        if to_state == "approved":
            metadata["approval"] = {"approver": actor, "timestamp": metadata["updated_at"], "note": note}
        if to_state == "rejected":
            metadata["rejection"] = {"approver": actor, "timestamp": metadata["updated_at"], "note": note}
        (spec_dir / "metadata.yaml").write_text(yaml.safe_dump(metadata, sort_keys=False), encoding="utf-8")
        with (spec_dir / "state-history.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"state": to_state, "at": metadata["updated_at"], "actor": actor, "note": note}) + "\n")
        self.validate_spec(spec_id, project_id=project_id, spec_dir=spec_dir)
        return Specification.from_metadata(metadata)
