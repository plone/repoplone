"""Cover declining a question of the release: it exits 0 and is not a failure.

``typer.Exit`` is a ``RuntimeError``, so the handler of failed steps must let
it through. Each test runs the real ``release`` command and answers no at one
question: after the changelog, at the version, and at the final question.
"""

from repoplone.cli import app
from typer.testing import CliRunner

import pytest


runner = CliRunner()

# Answers: the warnings of the checks before the release, then the questions.
DECLINE_CHANGELOG = "y\nn\n"
DECLINE_VERSION = "y\ny\nn\n"
DECLINE_FINAL = "y\ny\n1\nn\n"


@pytest.mark.parametrize(
    "explicit_version, cli_input, goodbye",
    [
        pytest.param([], DECLINE_CHANGELOG, "Exiting now", id="changelog"),
        pytest.param(["1.0.0a1"], DECLINE_VERSION, "Exiting now", id="version"),
        pytest.param([], DECLINE_FINAL, "Exiting now", id="final"),
    ],
)
def test_declining_a_question_exits_zero(
    bust_path_cache,
    test_internal_project,
    initialize_repo,
    set_environment_variables,
    explicit_version: list[str],
    cli_input: str,
    goodbye: str,
):
    set_environment_variables({})
    initialize_repo(test_internal_project)
    result = runner.invoke(app, ["release", *explicit_version], input=cli_input)
    assert result.exit_code == 0, result.output
    assert goodbye in result.output
    assert "Release failed" not in result.output
