"""Cover the GitHub release of a restart from ``gh_release``.

A restart skips the steps that write the changelog entry, so the release body
is read back from the repository changelog. The release points at the branch
the release runs on, not at ``main``.
"""

from pathlib import Path
from repoplone import _types as t
from repoplone.release.steps import github as github_step
from repoplone.utils import _github as ghutils
from repoplone.utils import changelog as chgutils
from types import SimpleNamespace

import pytest


CHANGELOG = """# Changelog

<!-- towncrier release notes start -->

## 1.1.0 (2026-02-01)

- Fix the release restart.

## 1.0.0 (2026-01-01)

- First release.
"""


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
        return _Response(201, {"html_url": "https://github.com/plone/x/1.1.0"})

    def close(self):
        pass


@pytest.fixture
def session(monkeypatch):
    session = _Session()
    monkeypatch.setattr(ghutils, "check_token", lambda settings: True)
    monkeypatch.setattr(ghutils, "gh_session", lambda: session)
    return session


@pytest.fixture
def changelog_root(tmp_path: Path) -> Path:
    root = tmp_path / "CHANGES.md"
    root.write_text(CHANGELOG)
    return root


@pytest.fixture
def settings(tmp_path: Path, changelog_root: Path, monkeypatch):
    """A repository with a changelog, and a release that runs on a branch."""
    monkeypatch.setattr(ghutils, "release_target", lambda settings: "maintenance/1.x")
    return SimpleNamespace(
        remote_origin="git@github.com:plone/repoplone.git",
        root_path=tmp_path,
        changelogs=SimpleNamespace(root=changelog_root),
        towncrier=SimpleNamespace(sections=[]),
    )


def _state(**kwargs) -> t.PipelineState:
    values = {"dry_run": False, "original_version": "1.0.0", "next_version": "1.1.0"}
    values.update(kwargs)
    return t.PipelineState(**values)


def test_a_restart_builds_the_body_from_the_changelog_entry(settings, session):
    """The restart skipped the changelog steps, so the body is read back."""
    github_step.step_gh_release("gh_release", "t", settings, _state())
    assert session.payloads[0]["body"] == (
        "## 1.1.0 (2026-02-01)\n\n- Fix the release restart."
    )


def test_a_restart_body_does_not_include_the_next_entry(settings, session):
    github_step.step_gh_release("gh_release", "t", settings, _state())
    assert "First release" not in session.payloads[0]["body"]


def test_a_normal_run_keeps_the_entry_of_the_state(settings, session):
    """The ``repository`` step wrote the entry, and the state holds it."""
    state = _state(changelog="- Written by this run.")
    github_step.step_gh_release("gh_release", "t", settings, state)
    assert session.payloads[0]["body"] == "- Written by this run."
    assert state.changelog == "- Written by this run."


def test_a_version_without_an_entry_gives_an_empty_body(settings, session):
    github_step.step_gh_release(
        "gh_release", "t", settings, _state(next_version="9.9.9")
    )
    assert session.payloads[0]["body"] == ""


def test_repository_entry_reads_the_entry_of_the_version(settings):
    assert chgutils.repository_entry(settings, "1.0.0") == (
        "## 1.0.0 (2026-01-01)\n\n- First release."
    )


@pytest.fixture
def git_repo(tmp_path: Path, initialize_repo) -> Path:
    """A repository with one commit, and the changelog in it."""
    tmp_path.joinpath("CHANGES.md").write_text(CHANGELOG)
    initialize_repo(tmp_path)
    return tmp_path


def test_release_target_is_the_active_branch(git_repo):
    repo = ghutils.repo_for_project(git_repo)
    repo.git.checkout("-b", "maintenance/1.x")
    settings = SimpleNamespace(root_path=git_repo)
    assert ghutils.release_target(settings) == "maintenance/1.x"


def test_release_target_of_a_detached_head_is_the_commit(git_repo):
    repo = ghutils.repo_for_project(git_repo)
    repo.git.checkout("--detach")
    settings = SimpleNamespace(root_path=git_repo)
    assert ghutils.release_target(settings) == repo.head.commit.hexsha


def test_the_payload_targets_the_branch_of_the_repository(
    git_repo, session, monkeypatch
):
    """The release POST carries the branch, not a fixed ``main``."""
    repo = ghutils.repo_for_project(git_repo)
    repo.git.checkout("-b", "maintenance/1.x")
    settings = SimpleNamespace(
        remote_origin="git@github.com:plone/repoplone.git",
        root_path=git_repo,
    )
    ghutils.create_release(settings, "1.0.0", "1.1.0", "- Fix.")
    assert session.payloads[0]["target_commitish"] == "maintenance/1.x"
