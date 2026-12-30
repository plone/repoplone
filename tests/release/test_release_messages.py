"""Cover the wording of the messages printed when the GitHub release is skipped."""

from repoplone.release.steps import github as github_step
from repoplone.utils import _github as ghutils

import pytest


@pytest.fixture
def printed(monkeypatch):
    lines: list[str] = []
    monkeypatch.setattr(
        github_step.dutils, "indented_print", lambda msg, *a, **kw: lines.append(msg)
    )
    return lines


def test_skip_message_separates_the_missing_token_sentences(monkeypatch, printed):
    """Without a token the step explains the skip, with a space between the parts."""
    monkeypatch.setattr(github_step.ghutils, "check_token", lambda settings: False)
    state = type("State", (), {"dry_run": False})()
    assert github_step.step_gh_release("id", "t", None, state) is True
    assert printed == [
        "- Skipping GitHub release creation as you do not have a GITHUB_TOKEN "
        "environment variable set or an authenticated `gh` CLI session"
    ]


def test_create_release_message_separates_the_missing_token_sentences(monkeypatch):
    """The message returned when the token is missing has a space after GITHUB_TOKEN."""
    monkeypatch.setattr(ghutils, "check_token", lambda settings: False)
    message = ghutils.create_release(None, "1.0.0", "1.1.0", "")
    assert message == (
        "Release 1.1.0 not created because GITHUB_TOKEN "
        "is not present or does not have correct permissions"
    )
