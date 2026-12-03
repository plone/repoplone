"""Cover the messages printed when a component's lockfile sync fails."""

from pathlib import Path
from repoplone.commands import dependencies as deps_command

import pytest
import typer


class _FailingMake:
    def __init__(self, path):
        self.path = path

    def run(self, target):
        raise RuntimeError("boom")


def test_sync_error_message_closes_the_target_quote(monkeypatch, capsys):
    """The error names the make target inside quotes, and closes them."""
    monkeypatch.setattr(deps_command, "Make", _FailingMake)
    monkeypatch.setattr(
        deps_command, "_news_path", lambda settings, component: Path("news")
    )
    component = type("Component", (), {"name": "frontend"})()
    with pytest.raises(typer.Exit):
        deps_command._sync_dependencies(
            type("Settings", (), {"root_path": Path(".")})(), component
        )
    output = capsys.readouterr().out
    assert " - Error running 'make frontend-install': boom" in output
