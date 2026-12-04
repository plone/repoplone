from repoplone import __version__
from repoplone.cli import app, cli
from repoplone.exceptions import RepoPloneException
from typer.testing import CliRunner

import pytest
import sys


runner = CliRunner()


def test_cli_option_version(test_public_project, bust_path_cache):
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert f"repoplone {__version__}" in result.stdout


@pytest.mark.parametrize(
    "path,spec",
    [
        ["repository_toml/spec-version-2.toml", "2"],
        ["repository_toml/spec-version-int-2.toml", "2"],
        ["repository_toml/spec-version-3.toml", "3"],
    ],
)
def test_settings_dump_refuses_unsupported_spec_version(
    repository_toml_factory, bust_path_cache, path, spec
):
    repository_toml_factory(path)
    result = runner.invoke(app, ["settings", "dump"])
    assert result.exit_code == 1
    assert isinstance(result.exception, RepoPloneException)
    assert f"uses specification {spec}, which needs repoplone 2" in (
        result.exception.message
    )


def test_cli_entrypoint_prints_spec_version_error(
    repository_toml_factory, bust_path_cache, monkeypatch, capsys
):
    repository_toml_factory("repository_toml/spec-version-2.toml")
    monkeypatch.setattr(sys, "argv", ["repoplone", "settings", "dump"])
    with pytest.raises(SystemExit) as exc:
        cli()
    assert exc.value.code == 1
    assert "needs repoplone 2" in capsys.readouterr().err


@pytest.mark.parametrize("option", ["--version", "--help"])
def test_cli_options_work_with_unsupported_spec_version(
    repository_toml_factory, bust_path_cache, option
):
    repository_toml_factory("repository_toml/spec-version-2.toml")
    result = runner.invoke(app, [option])
    assert result.exit_code == 0
