from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hermes_organization.config import CONFIG_DIR, ConfigurationError, load_yaml


@dataclass(frozen=True)
class ProviderRecord:
    provider_id: str
    enabled: bool
    status: str
    managed_by: str
    purpose: tuple[str, ...]


@dataclass(frozen=True)
class ModelRecord:
    model_class: str
    provider: str
    model: str
    enabled: bool
    max_output_tokens: int
    allowed_task_types: tuple[str, ...]
    description: str


@dataclass(frozen=True)
class RouteDecision:
    workflow_id: str
    task_type: str
    complexity: str
    risk: str
    budget_tier: str
    provider_id: str
    model_class: str
    model_provider: str
    model_name: str
    fallback_provider_id: str | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class RegistryError(RuntimeError):
    pass


class ProviderRegistry:
    def __init__(self, path: Path | None = None):
        self.path = path or (CONFIG_DIR / "providers.yaml")
        data = load_yaml(self.path).get("providers", {})
        self.providers = {
            provider_id: ProviderRecord(
                provider_id=provider_id,
                enabled=bool(record.get("enabled", False)),
                status=str(record.get("status", "")),
                managed_by=str(record.get("managed_by", "")),
                purpose=tuple(record.get("purpose", []) or ()),
            )
            for provider_id, record in data.items()
        }

    def enabled_provider_ids(self) -> tuple[str, ...]:
        return tuple(pid for pid, record in self.providers.items() if record.enabled)

    def get(self, provider_id: str) -> ProviderRecord:
        try:
            return self.providers[provider_id]
        except KeyError as exc:
            raise RegistryError(f"Unknown provider: {provider_id}") from exc

    def enabled(self) -> dict[str, ProviderRecord]:
        return {pid: record for pid, record in self.providers.items() if record.enabled}


class ModelRegistry:
    def __init__(self, path: Path | None = None):
        self.path = path or (CONFIG_DIR / "models.yaml")
        data = load_yaml(self.path).get("model_classes", {})
        self.model_classes = {
            model_class: ModelRecord(
                model_class=model_class,
                provider=str(record.get("provider", "")),
                model=str(record.get("model", "")),
                enabled=bool(record.get("enabled", False)),
                max_output_tokens=int(record.get("max_output_tokens", 0)),
                allowed_task_types=tuple(record.get("allowed_task_types", []) or ()),
                description=str(record.get("description", "")),
            )
            for model_class, record in data.items()
        }

    def get(self, model_class: str) -> ModelRecord:
        try:
            return self.model_classes[model_class]
        except KeyError as exc:
            raise RegistryError(f"Unknown model class: {model_class}") from exc

    def enabled(self) -> dict[str, ModelRecord]:
        return {model_class: record for model_class, record in self.model_classes.items() if record.enabled}


class DeterministicRouter:
    def __init__(self, provider_registry: ProviderRegistry | None = None, model_registry: ModelRegistry | None = None):
        self.provider_registry = provider_registry or ProviderRegistry()
        self.model_registry = model_registry or ModelRegistry()

    def route(self, workflow_id: str, task_type: str, complexity: str, risk: str, budget_tier: str) -> RouteDecision:
        workflow = load_yaml(CONFIG_DIR / "workflows.yaml").get("workflows", {}).get(workflow_id)
        if not workflow:
            raise ConfigurationError(f"Unknown workflow: {workflow_id}")
        model_class = str(workflow["model_class"])
        model = self.model_registry.get(model_class)
        provider = self.provider_registry.get(model.provider)
        fallback_provider_id = self._fallback_provider_id(model.provider)
        reason = f"workflow={workflow_id}; task_type={task_type}; complexity={complexity}; risk={risk}; budget={budget_tier}"
        return RouteDecision(
            workflow_id=workflow_id,
            task_type=task_type,
            complexity=complexity,
            risk=risk,
            budget_tier=budget_tier,
            provider_id=provider.provider_id if provider.enabled else (fallback_provider_id or provider.provider_id),
            model_class=model_class,
            model_provider=model.provider,
            model_name=model.model,
            fallback_provider_id=fallback_provider_id if not provider.enabled else None,
            reason=reason,
        )

    def explain(self, workflow_id: str, task_type: str, complexity: str, risk: str, budget_tier: str) -> dict[str, Any]:
        decision = self.route(workflow_id, task_type, complexity, risk, budget_tier)
        return {
            "requested": {
                "workflow_id": workflow_id,
                "task_type": task_type,
                "complexity": complexity,
                "risk": risk,
                "budget_tier": budget_tier,
            },
            "decision": decision.to_dict(),
            "explanation": decision.reason,
        }

    def _fallback_provider_id(self, provider_id: str) -> str | None:
        if provider_id == "openai":
            return None
        for candidate in self.provider_registry.enabled_provider_ids():
            return candidate
        return None


class CostLedger:
    def __init__(self, path: Path | None = None):
        self.path = path or (CONFIG_DIR / "budgets.yaml")
        self.data = load_yaml(self.path)

    def budgets(self) -> dict[str, Any]:
        return self.data.get("budgets", {})

    def record(self, route: RouteDecision, prompt_tokens: int, completion_tokens: int) -> dict[str, Any]:
        unit_cost = self.budgets().get(route.budget_tier, {}).get("unit_cost", 0)
        total_tokens = prompt_tokens + completion_tokens
        cost = total_tokens * float(unit_cost)
        return {
            "route": route.to_dict(),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "unit_cost": unit_cost,
            "cost": round(cost, 6),
        }
