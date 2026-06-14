from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


ALLOWED_STATUSES = [
    "draft",
    "researching",
    "under_review",
    "changes_requested",
    "ready_for_approval",
    "approved",
    "rejected",
    "superseded",
]
ALLOWED_REQUIREMENT_PRIORITIES = {"must", "should", "could", "wont"}
ALLOWED_REQUIREMENT_TYPES = {"functional", "non_functional", "security", "operational", "research"}


@dataclass(slots=True)
class ValidationIssue:
    level: str
    message: str
    path: str | None = None


@dataclass(slots=True)
class SpecificationValidationResult:
    valid: bool
    validated_at: str
    spec_id: str
    errors: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "validated_at": self.validated_at,
            "spec_id": self.spec_id,
            "errors": [asdict(issue) for issue in self.errors],
            "warnings": [asdict(issue) for issue in self.warnings],
            "checks": self.checks,
        }


@dataclass(slots=True)
class Specification:
    spec_id: str
    project_id: str
    title: str
    slug: str
    workflow: str
    workflow_version: str
    status: str
    created_at: str
    updated_at: str
    created_by: str
    request_source: str
    model_class: str
    permission_profile: str
    approval_required: bool
    requirements: list[dict[str, Any]]
    open_questions: list[str]
    artifacts: dict[str, str]
    request: str
    description: str = ""
    approval: dict[str, Any] | None = None
    current_state: str | None = None
    current_state_reason: str | None = None
    approval_metadata: dict[str, Any] | None = None
    history_path: str | None = None

    @classmethod
    def from_metadata(cls, data: dict[str, Any]) -> "Specification":
        return cls(
            spec_id=data["spec_id"],
            project_id=data["project_id"],
            title=data["title"],
            slug=data["slug"],
            workflow=data["workflow"],
            workflow_version=data["workflow_version"],
            status=data["status"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            created_by=data["created_by"],
            request_source=data["request_source"],
            model_class=data["model_class"],
            permission_profile=data["permission_profile"],
            approval_required=bool(data["approval_required"]),
            requirements=list(data.get("requirements", [])),
            open_questions=list(data.get("open_questions", [])),
            artifacts=dict(data.get("artifacts", {})),
            request=data.get("request", ""),
            description=data.get("description", ""),
            approval=data.get("approval"),
            current_state=data.get("current_state"),
            current_state_reason=data.get("current_state_reason"),
            approval_metadata=data.get("approval_metadata"),
            history_path=data.get("history_path"),
        )
