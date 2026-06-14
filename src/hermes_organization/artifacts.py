from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RunArtifact:
    run_id: str
    created_at: str
    route: dict[str, Any]
    cost: dict[str, Any]

    @classmethod
    def create(cls, run_id: str, route: dict[str, Any], cost: dict[str, Any]) -> "RunArtifact":
        return cls(run_id=run_id, created_at=datetime.now(timezone.utc).isoformat(), route=route, cost=cost)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
