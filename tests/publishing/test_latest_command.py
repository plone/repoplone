"""The ``repoplone publishing latest`` command: its options and its exit code."""

from repoplone.cli import app
from repoplone.commands.publishing import app as publishing_app
from repoplone.publishing import latest
from typer.testing import CliRunner

import pytest
import shutil
import typer


runner = CliRunner()


@pytest.fixture
def project(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    """A repository with a trusted package, in the working directory."""
    dst = tmp_path / "fake-multi-package"
    shutil.copytree(test_resources_dir / "fake-multi-package", dst)
    shutil.copy(
        test_resources_dir / "publishing" / "table.toml", dst / "repository.toml"
    )
    monkeypatch.chdir(dst)
    return dst


def test_the_command_is_listed_and_documents_its_options():
    """The command has its options, read from its parameters.

    The rendered ``--help`` text is not compared: with colours on (as on CI),
    the escape codes split the option names in the output.
    """
    result = runner.invoke(app, ["publishing", "latest", "--help"])
    assert result.exit_code == 0, result.output
    group = typer.main.get_command(publishing_app)
    flags = {
        opt
        for param in group.commands["latest"].params
        for opt in getattr(param, "opts", [])
    }
    assert {"--package", "--dry-run", "--yes"} <= flags


@pytest.mark.parametrize(("failed", "exit_code"), [(False, 0), (True, 1)])
def test_the_exit_code_follows_a_failed_package(
    project, monkeypatch, failed, exit_code
):
    def fake_run(settings, options, ui, **kwargs):
        report = latest.Report(
            package=None, index="", state=latest.State.ERROR, failed=failed
        )
        return latest.Result([report])

    monkeypatch.setattr(latest, "run", fake_run)
    result = runner.invoke(app, ["publishing", "latest", "--yes"])
    assert result.exit_code == exit_code, result.output


def test_the_options_reach_the_run(project, monkeypatch):
    seen = {}

    def fake_run(settings, options, ui, **kwargs):
        seen["options"] = options
        return latest.Result([])

    monkeypatch.setattr(latest, "run", fake_run)
    result = runner.invoke(
        app,
        [
            "publishing",
            "latest",
            "--package",
            "@plone/one",
            "--package",
            "@plone/two",
            "--dry-run",
        ],
    )
    assert result.exit_code == 0, result.output
    assert seen["options"].names == ["@plone/one", "@plone/two"]
    assert seen["options"].dry_run is True
    assert seen["options"].yes is False
