from hermes_organization.config import load_organization_config


def test_configuration_loads() -> None:
    config = load_organization_config()

    assert "providers" in config
    assert "models" in config
    assert "projects" in config
    assert "workflows" in config
    assert "permissions" in config
    assert "approvals" in config


def test_openai_is_active_provider() -> None:
    config = load_organization_config()
    openai = config["providers"]["providers"]["openai"]

    assert openai["enabled"] is True
    assert openai["status"] == "active"


def test_openrouter_is_not_active_without_credits() -> None:
    config = load_organization_config()
    openrouter = config["providers"]["providers"]["openrouter"]

    assert openrouter["enabled"] is False
    assert openrouter["status"] == "configured_without_credits"


def test_system_diagnostic_is_enabled() -> None:
    config = load_organization_config()
    diagnostic = config["workflows"]["workflows"]["system_diagnostic"]

    assert diagnostic["enabled"] is True
    assert diagnostic["status"] == "implemented"
