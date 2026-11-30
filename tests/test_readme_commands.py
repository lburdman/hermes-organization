from __future__ import annotations

from pathlib import Path

from typing import Any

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
