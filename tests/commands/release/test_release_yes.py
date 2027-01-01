"""Cover ``repoplone release --yes``: a release without questions (#218).

The release runs with no input at all, as a script, a CI job or an agent runs
it. Every question takes its default answer, and is printed with it.
"""

from git import Repo
from pathlib import Path
from repoplone.cli import app
from repoplone.utils import _github
from repoplone.utils import display as dutils
from typer.testing import CliRunner

import pytest
import sys


runner = CliRunner()


@pytest.fixture
def project_repo(
    bust_path_cache, test_internal_project, initialize_repo, set_environment_variables
) -> Repo:
    set_environment_variables({})
    return initialize_repo(test_internal_project)


def test_release_yes_takes_the_first_version_of_the_menu(project_repo):
    result = runner.invoke(app, ["release", "--yes"], input="")
    assert result.exit_code == 0, result.output
    output = result.output
    assert "Do you want to continue the release? yes" in output
    assert "1 - 1.0.0a1 (a)" in output
    assert "Choose from 1" in output
    assert "- Completed the release of version 1.0.0a1 from version 1.0.0a0" in output
    assert "Aborted." not in output
    root = Path(project_repo.working_tree_dir)
    assert (root / "version.txt").read_text().strip() == "1.0.0a1"
    assert "1.0.0a1" in [tag.name for tag in project_repo.tags]


def test_release_yes_confirms_a_given_version(project_repo):
    result = runner.invoke(app, ["release", "--yes", "1.0.0b1"], input="")
    assert result.exit_code == 0, result.output
    assert "- Bump version from 1.0.0a0 to 1.0.0b1" in result.output
    assert "- Completed the release of version 1.0.0b1 from version 1.0.0a0" in (
        result.output
    )


def test_release_without_yes_still_asks(project_repo):
    result = runner.invoke(app, ["release"], input="")
    assert result.exit_code == 1
    assert "Aborted." in result.output


def test_release_yes_ends_with_the_command(project_repo):
    runner.invoke(app, ["release", "--yes", "--dry-run", "1.0.0a1"], input="")
    assert dutils.answers_yes() is False


def test_answering_yes_never_reads_the_input(monkeypatch):
    def ask(*args, **kwargs):
        raise AssertionError("asked the user")

    monkeypatch.setattr(dutils.Confirm, "ask", ask)
    monkeypatch.setattr(dutils.Prompt, "ask", ask)
    with dutils.answering_yes():
        assert dutils.check_confirm() is True
        assert dutils.choice("Pick", [{"micro": "1.0.1"}, {"minor": "1.1.0"}]) == (
            "micro"
        )
    assert dutils.answers_yes() is False


def test_answering_yes_does_not_reuse_the_gh_token(monkeypatch):
    """Answering yes for the user is no consent to use their gh credentials."""
    _github._reset_gh_cli_token_cache()
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    looked_up: list[str] = []
    monkeypatch.setattr(_github.shutil, "which", lambda name: looked_up.append(name))
    with dutils.answering_yes():
        assert _github._token_from_gh_cli() is None
    assert looked_up == []
    _github._reset_gh_cli_token_cache()
