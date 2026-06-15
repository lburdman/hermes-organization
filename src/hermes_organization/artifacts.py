from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RunArtifact:
    run_id: str
    created_at: str
    request: dict[str, Any]
    routing_decision: dict[str, Any]
    costs: dict[str, Any]
    events: list[dict[str, Any]]

    @classmethod
    def create(
        cls,
        run_id: str,
        request: dict[str, Any],
        routing_decision: dict[str, Any],
        costs: dict[str, Any],
        events: list[dict[str, Any]] | None = None,
    ) -> "RunArtifact":
        return cls(
            run_id=run_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            request=request,
            routing_decision=routing_decision,
            costs=costs,
            events=events or [],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "request": self.request,
            "routing_decision": self.routing_decision,
            "costs": self.costs,
            "events": self.events,
        }

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")


class RunArtifactStore:
    def __init__(self, root_dir: Path):
        self.root_dir = Path(root_dir)

    @property
    def runs_dir(self) -> Path:
        return self.root_dir / "runtime" / "runs"

    def path_for(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    def save(self, artifact: RunArtifact) -> Path:
        run_dir = self.path_for(artifact.run_id)
        run_dir.mkdir(parents=True, exist_ok=False)
        (run_dir / "artifact.json").write_text(json.dumps(artifact.to_dict(), indent=2), encoding="utf-8")
        (run_dir / "request.json").write_text(json.dumps(artifact.request, indent=2), encoding="utf-8")
        (run_dir / "routing-decision.json").write_text(json.dumps(artifact.routing_decision, indent=2), encoding="utf-8")
        (run_dir / "costs.json").write_text(json.dumps(artifact.costs, indent=2), encoding="utf-8")
        (run_dir / "events.jsonl").write_text("\n".join(json.dumps(event) for event in artifact.events) + ("\n" if artifact.events else ""), encoding="utf-8")
        return run_dir

    def load(self, run_id: str) -> RunArtifact:
        run_dir = self.path_for(run_id)
        artifact_path = run_dir / "artifact.json"
        if artifact_path.exists():
            data = json.loads(artifact_path.read_text(encoding="utf-8"))
            return RunArtifact(
                run_id=str(data["run_id"]),
                created_at=str(data.get("created_at", "")),
                request=data["request"],
                routing_decision=data["routing_decision"],
                costs=data["costs"],
                events=data.get("events", []),
            )
        return RunArtifact(
            run_id=run_id,
            created_at="",
            request=json.loads((run_dir / "request.json").read_text(encoding="utf-8")),
            routing_decision=json.loads((run_dir / "routing-decision.json").read_text(encoding="utf-8")),
            costs=json.loads((run_dir / "costs.json").read_text(encoding="utf-8")),
            events=[json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if line],
        )

    def list(self) -> list[RunArtifact]:
        if not self.runs_dir.exists():
            return []
        return [self.load(run_dir.name) for run_dir in sorted(self.runs_dir.iterdir()) if run_dir.is_dir()]

