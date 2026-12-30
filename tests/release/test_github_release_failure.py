"""Cover a GitHub release that the API refuses.

The step must fail, so the release exits with a non-zero code. A success
message for a release GitHub did not create would hide the failure.
"""

from repoplone.release.steps import github as github_step
from repoplone.utils import _github as ghutils
from types import SimpleNamespace

import pytest


class _Response:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _Session:
    def __init__(self, response: _Response):
        self.response = response

    def post(self, url, json=None):
        return self.response

    def close(self):
        pass


@pytest.fixture
def settings():
    return SimpleNamespace(
        remote_origin="git@github.com:plone/repoplone.git",
        changelogs=SimpleNamespace(root=None),
        towncrier=SimpleNamespace(sections=[]),
    )


def _refuse(monkeypatch, status_code: int, payload: dict) -> None:
    monkeypatch.setattr(ghutils, "release_target", lambda settings: "main")
    monkeypatch.setattr(ghutils, "check_token", lambda settings: True)
    session = _Session(_Response(status_code, payload))
    monkeypatch.setattr(ghutils, "gh_session", lambda: session)


def test_a_refused_release_raises(monkeypatch, settings):
    _refuse(monkeypatch, 422, {"message": "Validation Failed"})
    with pytest.raises(RuntimeError) as error:
        ghutils.create_release(settings, "1.0.0", "1.1.0", "- Fix a thing.")
    assert str(error.value) == (
        "Release 1.1.0 failed to be created (422 Validation Failed)"
    )


def test_a_created_release_returns_its_url(monkeypatch, settings):
    _refuse(monkeypatch, 201, {"html_url": "https://github.com/plone/x/1.1.0"})
    message = ghutils.create_release(settings, "1.0.0", "1.1.0", "- Fix a thing.")
    assert message == "Release 1.1.0 created at https://github.com/plone/x/1.1.0"


def test_gh_release_step_fails_when_github_refuses(monkeypatch, settings):
    """The step raises, so the pipeline stops and the command exits with 1."""
    _refuse(monkeypatch, 422, {"message": "Validation Failed"})
    state = SimpleNamespace(
        dry_run=False,
        original_version="1.0.0",
        next_version="1.1.0",
        changelog="- Fix a thing.",
    )
    with pytest.raises(RuntimeError, match="failed to be created"):
        github_step.step_gh_release("gh_release", "t", settings, state)
