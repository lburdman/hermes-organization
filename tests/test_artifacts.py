from hermes_organization.artifacts import RunArtifact


def test_run_artifact_serializes() -> None:
    artifact = RunArtifact.create("run-1", {"provider_id": "openai"}, {"cost": 0.1})
    data = artifact.to_dict()
    assert data["run_id"] == "run-1"
    assert data["route"]["provider_id"] == "openai"
