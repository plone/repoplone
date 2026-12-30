"""The ``repoplone publishing setup`` command, run against a fake registry."""

from repoplone.cli import app
from repoplone.exceptions import RepoPloneException
from typer.testing import CliRunner

import pytest
import shutil


runner = CliRunner()
PYPI_PROJECT = "https://pypi.org/pypi/acme.theme/json"
NPM_NAME = "@acme/volto-theme"
SESSION_TOKEN = "npm_SESSIONSECRET0123456789"  # noqa: S105 a fake token of the fake registry
PUBLISH_TOKEN = "npm_PUBLISHSECRET9876543210"  # noqa: S105 a fake token of the fake registry


@pytest.fixture
def project(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    """The multi-package project: acme.theme on PyPI, @acme/volto-theme on npm."""
    dst = tmp_path / "fake-setup"
    shutil.copytree(test_resources_dir / "fake-multi-package", dst)
    shutil.copy(
        test_resources_dir / "publishing" / "setup.toml", dst / "repository.toml"
    )
    monkeypatch.chdir(dst)
    return dst


def _setup(*args: str):
    return runner.invoke(
        app, ["publishing", "setup", "--repository", "acme/fake-setup", *args]
    )


def _error(result) -> str:
    assert isinstance(result.exception, RepoPloneException), result.output
    return result.exception.message


def test_a_dry_run_lists_the_plan_and_changes_nothing(project, network, make_npm):
    npm = make_npm(NPM_NAME)
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _setup("--dry-run")
    assert result.exit_code == 0, result.output
    assert "Dry run: nothing was changed." in result.output
    assert "acme.theme" in result.output
    assert npm.publish_calls == []
    assert npm.login_calls == 0


def test_without_a_terminal_and_without_yes_the_command_fails_and_changes_nothing(
    project, network, make_npm
):
    npm = make_npm(NPM_NAME)
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _setup()
    assert result.exit_code == 1
    assert "no terminal" in _error(result)
    assert npm.publish_calls == []
    assert npm.login_calls == 0


def test_family_python_leaves_npm_out_of_the_plan(project, network, make_npm):
    make_npm(NPM_NAME)
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _setup("--dry-run", "--family", "python")
    assert result.exit_code == 0, result.output
    assert "acme.theme" in result.output
    assert NPM_NAME not in result.output


def test_an_unknown_family_is_an_error(project):
    result = _setup("--dry-run", "--family", "ruby")
    assert result.exit_code == 1
    assert "--family must be one of" in _error(result)


def test_a_full_run_against_the_fake_registry(project, network, make_npm, monkeypatch):
    monkeypatch.setenv("NPM_TOKEN", PUBLISH_TOKEN)
    npm = make_npm(NPM_NAME)
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _setup("--yes")
    assert result.exit_code == 0, result.output
    assert npm.publish_auth == [f"Bearer {PUBLISH_TOKEN}"]
    assert npm.trust[0]["claims"]["repository"] == "acme/fake-setup"
    assert npm.logouts == [f"/-/user/token/{SESSION_TOKEN}"]
    assert "PyPI Project Name: acme.theme" in result.output
    assert "npm expires a new trusted publisher" in result.output
    assert PUBLISH_TOKEN not in result.output
    assert SESSION_TOKEN not in result.output


def test_a_failed_package_exits_with_1_after_the_results(project, network, make_npm):
    npm = make_npm(NPM_NAME)
    npm.read_status = 500
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _setup("--yes")
    assert result.exit_code == 1
    assert "Result" in result.output
    assert npm.publish_calls == []
