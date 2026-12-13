from __future__ import annotations

import json
import math
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple


class RunUnreadableError(Exception):
    """A run directory exists but its artifacts are incomplete, malformed or inconsistent."""

    def __init__(self, run_id: str, reason: str):
        super().__init__(f"run {run_id} is unreadable: {reason}")
        self.run_id = run_id
        self.reason = reason


class UnreadableRun(NamedTuple):
    run_id: str
    reason: str


def _write_text_atomic(path: Path, text: str) -> None:
    """Write via a temporary file in the same directory and os.replace, so readers never see a partial file."""
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _read_text(run_dir: Path, name: str) -> str:
    try:
        return (run_dir / name).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ValueError(f"{name} is missing") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"{name} cannot be read: {exc}") from None


def _read_json(run_dir: Path, name: str) -> Any:
    text = _read_text(run_dir, name)
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{name} is not valid JSON: {exc}") from None


def _read_events(run_dir: Path) -> list[Any]:
    events = []
    for number, line in enumerate(_read_text(run_dir, "events.jsonl").splitlines(), start=1):
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"events.jsonl line {number} is not valid JSON: {exc}") from None
    return events


def _check_amount(costs: dict[str, Any], key: str) -> None:
    value = costs.get(key)
    if value is None:
        return
    if isinstance(value, bool):
        raise ValueError(f"costs {key} is not a number")
    try:
        amount = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"costs {key} is not a number") from None
    if not math.isfinite(amount):
        raise ValueError(f"costs {key} is not a finite number")


def _validate_shape(request: Any, decision: Any, costs: Any, events: Any) -> None:
    for name, value in (("request", request), ("routing_decision", decision), ("costs", costs)):
        if not isinstance(value, dict):
            raise ValueError(f"{name} is not a JSON object")
    if not isinstance(events, list) or not all(isinstance(event, dict) for event in events):
        raise ValueError("events is not a list of JSON objects")
    _check_amount(costs, "estimated_cost_usd")
    _check_amount(costs, "actual_cost_usd")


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
        _write_text_atomic(path, json.dumps(self.to_dict(), indent=2))


class RunListing(NamedTuple):
    runs: list[RunArtifact]
    unreadable: list[UnreadableRun]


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
        _write_text_atomic(run_dir / "request.json", json.dumps(artifact.request, indent=2))
        _write_text_atomic(run_dir / "routing-decision.json", json.dumps(artifact.routing_decision, indent=2))
        _write_text_atomic(run_dir / "costs.json", json.dumps(artifact.costs, indent=2))
        _write_text_atomic(run_dir / "events.jsonl", "\n".join(json.dumps(event) for event in artifact.events) + ("\n" if artifact.events else ""))
        # artifact.json last: it is the canonical record.
        _write_text_atomic(run_dir / "artifact.json", json.dumps(artifact.to_dict(), indent=2))
        return run_dir

    def load(self, run_id: str) -> RunArtifact:
        """Load a run. Raises FileNotFoundError if absent and RunUnreadableError if damaged."""
        run_dir = self.path_for(run_id)
        if not run_dir.is_dir():
            raise FileNotFoundError(f"Unknown run: {run_id}")
        try:
            return self._load_dir(run_dir, run_id)
        except ValueError as exc:
            raise RunUnreadableError(run_id, str(exc)) from exc

    def _load_dir(self, run_dir: Path, run_id: str) -> RunArtifact:
        # Every persisted file must be intact, even though artifact.json is the canonical source.
        request = _read_json(run_dir, "request.json")
        decision = _read_json(run_dir, "routing-decision.json")
        costs = _read_json(run_dir, "costs.json")
        events = _read_events(run_dir)
        _validate_shape(request, decision, costs, events)
        if not (run_dir / "artifact.json").exists():
            return RunArtifact(run_id=run_id, created_at="", request=request, routing_decision=decision, costs=costs, events=events)
        data = _read_json(run_dir, "artifact.json")
        if not isinstance(data, dict):
            raise ValueError("artifact.json is not a JSON object")
        for key in ("run_id", "request", "routing_decision", "costs"):
            if key not in data:
                raise ValueError(f"artifact.json is missing {key}")
        if not isinstance(data["run_id"], str) or not data["run_id"]:
            raise ValueError("artifact.json run_id is not a non-empty string")
        created_at = data.get("created_at", "")
        if created_at is not None and not isinstance(created_at, str):
            raise ValueError("artifact.json created_at is not a string")
        artifact_events = data.get("events", [])
        _validate_shape(data["request"], data["routing_decision"], data["costs"], artifact_events)
        return RunArtifact(
            run_id=data["run_id"],
            created_at=created_at or "",
            request=data["request"],
            routing_decision=data["routing_decision"],
            costs=data["costs"],
            events=artifact_events,
        )

    def list(self) -> RunListing:
        """Return readable runs and, separately, the run directories that could not be read."""
        if not self.runs_dir.exists():
            return RunListing([], [])
        runs: list[RunArtifact] = []
        unreadable: list[UnreadableRun] = []
        # No name-based filtering: save() and load() accept any run id, including ones starting with ".".
        for run_dir in sorted(self.runs_dir.iterdir()):
            if not run_dir.is_dir():
                continue
            try:
                runs.append(self.load(run_dir.name))
            except RunUnreadableError as exc:
                unreadable.append(UnreadableRun(exc.run_id, exc.reason))
        return RunListing(runs, unreadable)
