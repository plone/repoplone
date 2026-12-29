from datetime import date
from repoplone.cli import app
from typer.testing import CliRunner

import pytest
import sys


runner = CliRunner()


def test_current_version(caplog, test_internal_project_calver, bust_path_cache):
    result = runner.invoke(app, ["versions", "current"])
    assert result.exit_code == 0
    messages = result.stdout.split("\n")
    assert "Current versions" in messages[0]
    assert "Repository" in messages[4]
    assert "fake-project" in messages[4]
    assert "20251006.1" in messages[4]
    assert "Backend" in messages[5]
    assert "fake.project" in messages[5]
    assert "20251006.1" in messages[5]
    assert "Frontend" in messages[6]
    assert "fake-project" in messages[6]
    assert "20251006.1.0" in messages[6]


def test_next_version(caplog, test_internal_project_calver, bust_path_cache):
    result = runner.invoke(app, ["versions", "next"])
    assert result.exit_code == 0
    messages = result.stdout.split("\n")
    assert "Possible next version" in messages[0]
    assert "calver" in messages[4]
    today = date.today().strftime("%Y%m%d")
    assert f"{today}.1" in messages[4]
    assert f"{today}.1.0" in messages[4]


@pytest.mark.parametrize("current", ["0.0.0", "1.0"])
def test_next_version_refuses_current_version_not_calver(
    current, monkeypatch, capsys, test_internal_project_calver, bust_path_cache
):
    """The entry point prints the message as an error and exits 1, no traceback."""
    (test_internal_project_calver / "version.txt").write_text(f"{current}\n")
    monkeypatch.setattr(sys, "argv", ["repoplone", "versions", "next"])
    with pytest.raises(SystemExit) as exc:
        app()
    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert (
        f"Error: version.txt: {current} is not a calver version (YYYYMMDD.N)\n"
        in captured.err
    )
    assert "Traceback" not in captured.err
