"""Cover the GitHub release body when a package owns the repository changelog.

A single package at the repository root writes the changelog itself, so the
repository step keeps only the heading of the entry in ``_tmp_changelog``. The
release body must still carry the entries the package wrote into the file.
"""

from repoplone import _types as rt
from repoplone import settings as settings_utils
from repoplone.release import _types as t
from repoplone.release.steps import github as github_step
from repoplone.utils import _github as ghutils
from repoplone.utils import changelog as chgutils

import pytest


class _Response:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _Session:
    """Record the payload of the release POST, and answer 201."""

    def __init__(self):
        self.payloads: list[dict] = []

    def post(self, url, json=None):
        self.payloads.append(json)
        return _Response(201, {"html_url": "https://github.com/plone/x/1.0.0"})


@pytest.fixture
def session(monkeypatch):
    session = _Session()
    monkeypatch.setattr(ghutils, "check_token", lambda settings: True)
    monkeypatch.setattr(ghutils, "gh_session", lambda: session)
    monkeypatch.setattr(ghutils, "release_target", lambda settings: "main")
    monkeypatch.setattr(ghutils, "_get_owner_repo", lambda origin: "plone/repoplone")
    return session


@pytest.fixture
def root_settings(test_root_package_project, bust_path_cache):
    return settings_utils.get_settings()


def test_release_body_has_the_entries_of_a_root_package(
    root_settings, session, monkeypatch
):
    """The root package's towncrier build writes its news into CHANGELOG.md.

    The repository step writes nothing but the heading, then the Python release
    step builds the package's changelog, and the GitHub release reads the
    entry back from the file.
    """
    version = "1.0.0"
    package = root_settings.packages_for(rt.FAMILY_PYTHON)[0]
    # The repository step: the root package owns the changelog, so only the
    # heading is returned and the file is left as it is.
    root_settings._tmp_changelog, _ = chgutils.update_changelog(
        root_settings, draft=False, version=version
    )
    # The release_python step: the package's own towncrier build writes it.
    chgutils.update_backend_changelog(
        root_settings, package, draft=False, version=version
    )
    state = t.PipelineState(
        dry_run=False, original_version="0.9.0", next_version=version
    )

    github_step.step_gh_release("gh_release", "t", root_settings, state)

    body = session.payloads[0]["body"]
    assert "- Added the root thing." in body
    assert body.startswith(f"## {version} (")
