"""Cover the exit codes and messages of the root command for a broken or missing file.

The tests run the console entry point, not the Typer test runner: a
:class:`RepoPloneException` is printed as ``Error: <message>`` by the
application's ``__call__``, which the test runner does not go through.
"""

from repoplone.cli import app
from typer.testing import CliRunner

import pytest
import sys


runner = CliRunner()


@pytest.fixture
def entrypoint(monkeypatch, bust_path_cache):
    """Return a callable running ``repoplone`` with the given arguments.

    The callable returns the exit code.
    """

    def func(*args: str) -> int:
        monkeypatch.setattr(sys, "argv", ["repoplone", *args])
        with pytest.raises(SystemExit) as exc:
            app()
        return int(exc.value.code or 0)

    return func


@pytest.fixture
def project(repository_toml_factory):
    """Return a callable writing a fixture file and its version and changelog."""

    def func(filename: str):
        root = repository_toml_factory(f"repository_toml/{filename}")
        (root / "version.txt").write_text("1.0.0a0\n")
        (root / "CHANGELOG.md").write_text(
            "# Changelog\n\n<!-- towncrier release notes start -->\n"
        )
        return root

    return func


def test_missing_file_prints_the_message_and_exits_zero(test_dir, entrypoint, capsys):
    assert entrypoint("settings", "dump") == 0
    captured = capsys.readouterr()
    assert "Did not find a repository.toml file." in captured.out
    assert "Error" not in captured.err


def test_repository_without_name_exits_one(project, entrypoint, capsys):
    project("spec2_invalid_missing_name.toml")
    assert entrypoint("settings", "dump") == 1
    captured = capsys.readouterr()
    assert "Did not find" not in captured.out
    assert captured.err.startswith("Error: repository.toml: [repository] has no name")
    assert "Traceback" not in captured.err


def test_unreadable_package_version_exits_one(
    project, entrypoint, capsys, get_resource_file
):
    root = project("spec2_unreadable_version.toml")
    backend = root / "backend"
    backend.mkdir()
    (backend / "pyproject.toml").write_text(
        get_resource_file("pyproject/no_version.toml").read_text()
    )
    assert entrypoint("settings", "dump") == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("Error: ")
    assert "acme.core" in captured.err
    assert "backend" in captured.err
    assert "Traceback" not in captured.err


def test_file_that_is_not_toml_exits_one(
    test_dir, entrypoint, capsys, get_resource_file
):
    broken = get_resource_file("toml_syntax/broken.toml")
    (test_dir / "repository.toml").write_text(broken.read_text())
    assert entrypoint("settings", "dump") == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("Error: repository.toml is not valid TOML")
    assert "Traceback" not in captured.err


def test_invalid_release_steps_exit_one_without_traceback(project, entrypoint, capsys):
    project("spec2_invalid_old_step_id.toml")
    assert entrypoint("settings", "dump") == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("Error: ")
    assert "release_python" in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize(
    "args",
    [
        ["changelog", "--help"],
        ["release", "--help"],
        ["settings", "dump", "--help"],
    ],
)
def test_help_works_without_a_repository_file(test_dir, bust_path_cache, args):
    result = runner.invoke(app, args)
    assert result.exit_code == 0
    assert "Usage" in result.output
    assert "Did not find" not in result.output
