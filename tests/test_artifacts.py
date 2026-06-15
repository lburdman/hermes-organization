from hermes_organization.artifacts import RunArtifact, RunArtifactStore


def test_run_artifact_serializes() -> None:
    artifact = RunArtifact.create(
        "run-1",
        {"project_id": "hermes-organization"},
        {"provider_id": "openai", "execution_status": "not_started"},
        {"estimated_cost_usd": None, "actual_cost_usd": None},
    )
    data = artifact.to_dict()
    assert data["run_id"] == "run-1"
    assert data["request"]["project_id"] == "hermes-organization"
    assert data["routing_decision"]["provider_id"] == "openai"


def test_run_artifact_store_round_trip(tmp_path) -> None:
    store = RunArtifactStore(tmp_path)
    artifact = RunArtifact.create(
        "run-1",
        {"project_id": "hermes-organization"},
        {"provider_id": "openai", "execution_status": "not_started"},
        {"estimated_cost_usd": None, "actual_cost_usd": None},
        events=[{"type": "routing_decision_created"}],
    )
    run_dir = store.save(artifact)
    assert (run_dir / "request.json").exists()
    assert (run_dir / "routing-decision.json").exists()
    assert (run_dir / "costs.json").exists()
    assert (run_dir / "events.jsonl").exists()
    loaded = store.load("run-1")
    assert loaded.created_at == artifact.created_at
    assert loaded.request["project_id"] == "hermes-organization"
    assert loaded.routing_decision["provider_id"] == "openai"
