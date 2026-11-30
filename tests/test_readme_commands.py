from __future__ import annotations

import re
from pathlib import Path

from typing import Any

import pytest
import typer.main

from hermes_organization.cli import app

README = Path(__file__).resolve().parents[1] / "README.md"


def _command_paths(command: Any, prefix: tuple[str, ...] = ()) -> list[str]:
    # Groups expose a ``commands`` mapping; leaf commands do not.
    if hasattr(command, "commands"):
        paths: list[str] = []
        for name, sub in sorted(command.commands.items()):
            paths.extend(_command_paths(sub, (*prefix, name)))
        return paths
    return [" ".join(prefix)]


def test_cli_command_paths_are_discovered() -> None:
    paths = _command_paths(typer.main.get_command(app))
    assert {"doctor", "route decide", "costs summary", "spec approve"} <= set(paths)


def test_every_cli_command_is_documented_in_readme() -> None:
    readme = README.read_text(encoding="utf-8")
    missing = [path for path in _command_paths(typer.main.get_command(app)) if f"`hermes-org {path}" not in readme]
    assert not missing, f"commands missing from README.md: {missing}"


DOCS = README.parent / "docs"
CANONICAL_DOCS = {
    "README.md": README,
    "docs/phase-4-result.md": DOCS / "phase-4-result.md",
    "docs/phase-4-traceability.md": DOCS / "phase-4-traceability.md",
}
HISTORICAL_DOC = DOCS / "phase-4b-traceability.md"
_PHASE4_COMMAND = re.compile(r"`hermes-org (route|costs) ([A-Za-z0-9_-]+)")


def _registered_phase4_commands() -> set[str]:
    return {
        path
        for path in _command_paths(typer.main.get_command(app))
        if path.split(" ")[0] in {"route", "costs"}
    }


def _documented_phase4_commands(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return {f"{group} {name}" for group, name in _PHASE4_COMMAND.findall(text)}


@pytest.mark.parametrize("label", sorted(CANONICAL_DOCS))
def test_phase4_command_lists_match_registered_commands(label: str) -> None:
    registered = _registered_phase4_commands()
    documented = _documented_phase4_commands(CANONICAL_DOCS[label])
    assert documented == registered, (
        f"{label}: missing {sorted(registered - documented)}, "
        f"obsolete {sorted(documented - registered)}"
    )


def test_historical_phase4b_doc_mentions_no_removed_commands() -> None:
    text = HISTORICAL_DOC.read_text(encoding="utf-8")
    # The 4B doc lists commands without the ``hermes-org`` prefix, e.g. "`route show`".
    mentioned = {" ".join(m) for m in re.findall(r"`(route|costs) ([a-z]+)`?", text)}
    obsolete = mentioned - _registered_phase4_commands()
    assert not obsolete, f"docs/phase-4b-traceability.md mentions removed commands: {sorted(obsolete)}"


def test_friction_audit_is_linked_and_only_names_real_commands() -> None:
    audit = DOCS / "cli-friction-audit.md"
    assert "docs/cli-friction-audit.md" in README.read_text(encoding="utf-8")
    registered = set(_command_paths(typer.main.get_command(app)))
    text = audit.read_text(encoding="utf-8")
    mentioned = {" ".join(m) for m in re.findall(r"`(route|costs|spec) ([a-z]+)[ `]", text)}
    assert mentioned <= registered, f"audit mentions unknown commands: {sorted(mentioned - registered)}"


def test_readme_links_phase4_docs_and_marks_4b_historical() -> None:
    readme = README.read_text(encoding="utf-8")
    assert "docs/phase-4-result.md" in readme
    assert "docs/phase-4-traceability.md" in readme
    assert "docs/phase-4b-traceability.md" in readme
    assert "historical" in readme.lower()
