"""Cover the GitHub release body when a package owns the repository changelog.

A single package at the repository root writes the changelog itself, so the
repository step writes nothing but the heading, and the state keeps the entry
drafted before the release. The release body must still carry the entries the
package wrote into the file.
"""

from pathlib import Path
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

    def close(self):
        pass


@pytest.fixture
def session(monkeypatch):
    session = _Session()
    monkeypatch.setattr(ghutils, "check_token", lambda settings: True)
    monkeypatch.setattr(ghutils, "gh_session", lambda: session)
    monkeypatch.setattr(ghutils, "release_target", lambda settings: "main")
    monkeypatch.setattr(ghutils, "_get_owner_repo", lambda origin: "plone/repoplone")
    return session


def _drop_title_format(pyproject: Path) -> None:
    """Drop ``title_format`` from the copy, so towncrier's default heading is used."""
    lines = pyproject.read_text().splitlines(keepends=True)
    kept = [line for line in lines if not line.startswith("title_format")]
    assert len(kept) == len(lines) - 1, "title_format line not found in the copy"
    pyproject.write_text("".join(kept))


@pytest.mark.parametrize(
    "keep_title_format, heading_prefix",
    [
        pytest.param(True, "## ", id="title_format"),
        pytest.param(False, "# ", id="default_title"),
    ],
)
def test_release_body_has_the_entries_of_a_root_package(
    test_root_package_project,
    bust_path_cache,
    session,
    monkeypatch,
    keep_title_format,
    heading_prefix,
):
    """The root package's towncrier build writes its news into CHANGELOG.md.

    The repository step writes nothing but the heading, then the Python release
    step builds the package's changelog, and the GitHub release reads the
    entry back from the file. The default towncrier heading, without a
    ``title_format``, must give the same body as the ``##`` heading.
    """
    if not keep_title_format:
        _drop_title_format(test_root_package_project / "pyproject.toml")
    root_settings = settings_utils.get_settings()
    version = "1.0.0"
    package = root_settings.packages_for(rt.FAMILY_PYTHON)[0]
    state = t.PipelineState(
        dry_run=False,
        original_version="0.9.0",
        next_version=version,
        # Drafted before the release. The body must come from the file instead.
        changelog="- Drafted before the release.",
    )
    # The repository step: the root package owns the changelog, so nothing is
    # written to the file and the state keeps the draft.
    # The release_python step: the package's own towncrier build writes it.
    chgutils.update_backend_changelog(
        root_settings, package, draft=False, version=version
    )

    github_step.step_gh_release("gh_release", "t", root_settings, state)

    body = session.payloads[0]["body"]
    assert "- Added the root thing." in body
    assert body.startswith(heading_prefix)
    assert f" {version} (" in body.splitlines()[0]
    # A step after gh_release reads the entry that was sent.
    assert state.changelog == body


def test_a_root_package_without_an_entry_sends_only_the_heading(
    test_root_package_project, bust_path_cache, session
):
    """The package wrote no entry, so the body is the heading, as it has always been."""
    root_settings = settings_utils.get_settings()
    state = t.PipelineState(
        dry_run=False,
        original_version="0.9.0",
        next_version="9.9.9",
        changelog="## 9.9.9 (2026-01-01)\n\n### Project\n\n- Drafted.",
    )

    github_step.step_gh_release("gh_release", "t", root_settings, state)

    assert session.payloads[0]["body"] == "## 9.9.9 (2026-01-01)"
