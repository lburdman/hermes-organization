import json
import os

import pytest

from hermes_organization.artifacts import RunArtifact, RunArtifactStore, RunUnreadableError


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


def _healthy(store: RunArtifactStore, run_id: str = "run-ok") -> None:
    store.save(RunArtifact.create(run_id, {"project_id": "p"}, {"provider_id": "x"}, {"estimated_cost_usd": 1.5, "actual_cost_usd": 1.5}, events=[{"type": "e"}]))


def test_list_separates_unreadable_runs(tmp_path) -> None:
    store = RunArtifactStore(tmp_path)
    _healthy(store)
    _healthy(store, "run-trunc")
    (store.path_for("run-trunc") / "artifact.json").write_text('{"run_id": "run-trunc", "requ', encoding="utf-8")
    _healthy(store, "run-nocosts")
    (store.path_for("run-nocosts") / "costs.json").unlink()
    store.path_for("run-empty").mkdir(parents=True)
    runs, unreadable = store.list()
    assert [r.run_id for r in runs] == ["run-ok"]
    assert {u.run_id for u in unreadable} == {"run-trunc", "run-nocosts", "run-empty"}
    assert all(u.reason for u in unreadable)
    with pytest.raises(RunUnreadableError, match="run run-empty is unreadable"):
        store.load("run-empty")
    with pytest.raises(FileNotFoundError):
        store.load("missing")


def test_artifact_without_run_id_is_unreadable(tmp_path) -> None:
    store = RunArtifactStore(tmp_path)
    _healthy(store)
    path = store.path_for("run-ok") / "artifact.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["run_id"]
    path.write_text(json.dumps(data), encoding="utf-8")
    runs, unreadable = store.list()
    assert runs == [] and [u.run_id for u in unreadable] == ["run-ok"]
    assert "run_id" in unreadable[0].reason


@pytest.mark.parametrize("bad", ['"NaN"', '"Infinity"', "1e999", "NaN", "true", '"abc"', "[]"])
def test_non_finite_or_invalid_amounts_are_unreadable(tmp_path, bad) -> None:
    store = RunArtifactStore(tmp_path)
    _healthy(store)
    _healthy(store, "run-bad")
    for name in ("artifact.json", "costs.json"):
        path = store.path_for("run-bad") / name
        path.write_text(path.read_text(encoding="utf-8").replace("1.5", bad, 1), encoding="utf-8")
    runs, unreadable = store.list()
    assert [r.run_id for r in runs] == ["run-ok"]
    assert [u.run_id for u in unreadable] == ["run-bad"]


def test_dot_prefixed_run_ids_are_listed_or_reported(tmp_path) -> None:
    store = RunArtifactStore(tmp_path)
    _healthy(store, ".historical")
    store.path_for(".empty").mkdir(parents=True)
    runs, unreadable = store.list()
    assert [r.run_id for r in runs] == [".historical"]
    assert [u.run_id for u in unreadable] == [".empty"]


def test_save_is_atomic_and_leaves_no_temp_files(tmp_path, monkeypatch) -> None:
    store = RunArtifactStore(tmp_path)
    run_dir = store.save(RunArtifact.create("run-1", {}, {}, {}))
    assert sorted(p.name for p in run_dir.iterdir()) == ["artifact.json", "costs.json", "events.jsonl", "request.json", "routing-decision.json"]

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        store.save(RunArtifact.create("run-2", {}, {}, {}))
    assert list(store.path_for("run-2").iterdir()) == []
