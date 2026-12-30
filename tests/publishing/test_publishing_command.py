"""The ``repoplone publishing status`` command, and what the rest of the CLI loads."""

from repoplone.cli import app
from repoplone.exceptions import RepoPloneException
from typer.testing import CliRunner

import json
import pytest
import shutil
import subprocess
import sys


runner = CliRunner()
PYPI_PROJECT = "https://pypi.org/pypi/acme.theme/json"


@pytest.fixture
def project(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    """The multi-package project: acme.core local, acme.theme trusted."""
    dst = tmp_path / "fake-multi-package"
    shutil.copytree(test_resources_dir / "fake-multi-package", dst)
    shutil.copy(
        test_resources_dir / "publishing" / "table.toml", dst / "repository.toml"
    )
    monkeypatch.chdir(dst)
    return dst


def _set_mode(project, mode: str) -> None:
    """Give acme.theme another mode in repository.toml."""
    path = project / "repository.toml"
    text = path.read_text()
    assert text.count('mode = "trusted"') == 1
    path.write_text(text.replace('mode = "trusted"', f'mode = "{mode}"'))


def _status(*args: str):
    return runner.invoke(app, ["publishing", "status", *args])


def _error(result) -> str:
    """Return the message of the error that stopped the command.

    The root app prints it as ``Error: ...`` on standard error; the test runner
    calls the command directly, so the exception is what it keeps.
    """
    assert isinstance(result.exception, RepoPloneException), result.output
    return result.exception.message


def test_json_standard_output_is_only_the_object(project, network):
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _status("--repository", "acme/theme", "--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["repository"] == "acme/theme"
    assert data["workflow"] == "release.yml"
    assert data["environment"] == "release"
    assert data["packages"] == [
        {
            "name": "acme.theme",
            "family": "python",
            "index": "https://upload.pypi.org/legacy/",
            "state": "missing",
            "detail": "not on PyPI yet",
        }
    ]


def test_the_workflow_warning_goes_to_standard_error(project, network):
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _status("--repository", "acme/theme", "--json")
    assert "is not in .github/workflows" in result.stderr
    json.loads(result.stdout)


def test_an_error_state_exits_with_1_after_printing_everything(project, network):
    network.get(PYPI_PROJECT).respond(status_code=500)
    result = _status("--repository", "acme/theme", "--json")
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert [p["state"] for p in data["packages"]] == ["error"]


def test_a_text_table_is_printed_on_standard_output(project, network):
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _status("--repository", "acme/theme")
    assert result.exit_code == 0
    assert "acme.theme" in result.stdout
    assert "missing" in result.stdout


def test_an_empty_environment_is_null_in_json(project, network):
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _status("--repository", "acme/theme", "--environment", "", "--json")
    assert json.loads(result.stdout)["environment"] is None


def test_a_workflow_that_is_not_a_file_name_exits_with_1(project):
    result = _status("--repository", "acme/theme", "--workflow", "release")
    assert result.exit_code == 1
    assert "workflow file name" in _error(result)


def test_a_package_that_is_not_trusted_exits_with_1(project):
    result = _status("--package", "acme.core", "--repository", "acme/theme")
    assert result.exit_code == 1
    assert 'mode = "trusted"' in _error(result)


def test_an_unknown_package_lists_the_known_ones(project):
    result = _status("--package", "nope", "--repository", "acme/theme")
    assert result.exit_code == 1
    assert "acme.core" in _error(result)
    assert "acme.theme" in _error(result)


def test_without_a_remote_the_repository_option_is_named(project):
    # The fixture has no origin remote, so the message must name --repository.
    result = _status("--json")
    assert result.exit_code == 1
    assert "--repository" in _error(result)


def test_no_trusted_package_says_so_and_exits_with_0(project):
    _set_mode(project, "local")
    result = _status("--repository", "acme/theme", "--json")
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["packages"] == []
    assert data["repository"] == "acme/theme"
    assert "No package" in result.stderr


def test_no_trusted_package_in_text_mode_says_so_on_standard_output(project):
    _set_mode(project, "local")
    result = _status()
    assert result.exit_code == 0
    assert 'No package with mode = "trusted"' in result.stdout


def test_one_request_is_sent_for_the_one_trusted_package(project, network):
    network.get(PYPI_PROJECT).respond(status_code=404)
    result = _status("--repository", "acme/theme", "--json")
    assert result.exit_code == 0
    assert network.calls.call_count == 1


def test_the_release_command_does_not_load_the_publishing_code():
    code = (
        "import sys\n"
        "import repoplone.cli\n"
        "import repoplone.commands.release\n"
        "loaded = [m for m in sys.modules if m.startswith('repoplone.publishing')]\n"
        "assert not loaded, loaded\n"
    )
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
