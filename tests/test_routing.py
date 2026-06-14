from hermes_organization.routing import CostLedger, DeterministicRouter, ModelRegistry, ProviderRegistry


def test_provider_registry_loads() -> None:
    registry = ProviderRegistry()
    assert "openai" in registry.providers
    assert registry.get("openai").enabled is True


def test_model_registry_loads() -> None:
    registry = ModelRegistry()
    assert "general_strong" in registry.model_classes
    assert registry.get("general_strong").provider == "openai"


def test_router_is_deterministic_and_uses_configured_model() -> None:
    route = DeterministicRouter().route("spec_factory", "implementation", "complex", "medium", "medium")
    assert route.workflow_id == "spec_factory"
    assert route.model_class == "general_strong"
    assert route.provider_id == "openai"


def test_cost_ledger_computes_simple_total() -> None:
    route = DeterministicRouter().route("spec_factory", "implementation", "complex", "medium", "medium")
    record = CostLedger().record(route, 100, 50)
    assert record["total_tokens"] == 150
    assert record["cost"] > 0
