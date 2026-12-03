"""Checks that keep a release from losing work.

* #129: a repository changelog without the towncrier start marker stops the
  release before any step, and the changelog writer refuses to delete the
  news fragments of an entry it could not insert.
* #133: tracked files with uncommitted changes stop a release, because the
  ``git`` step commits every tracked change.
* #128: ``gh_release`` skips a non-GitHub origin instead of failing a release
  that is already tagged and pushed.
"""

from repoplone import _types as t
from repoplone import settings as settings_utils
from repoplone.release.steps import github as github_step
from repoplone.utils import changelog as chgutils
from repoplone.utils import release as release_utils

import pytest


MARKER = chgutils.CHANGELOG_PLACEHOLDER


@pytest.fixture
def project_settings(test_public_project, bust_path_cache):
    return settings_utils.get_settings()


@pytest.fixture
def multi_settings(test_multi_package_project, bust_path_cache):
    """A spec 2 project with a repository news section and a fragment."""
    return settings_utils.get_settings()


@pytest.fixture
def root_settings(test_root_package_project, bust_path_cache):
    return settings_utils.get_settings()


@pytest.fixture
def git_project(test_public_project, initialize_repo, bust_path_cache):
    """A clean git repository of the public project."""
    repo = initialize_repo(test_public_project)
    return repo, settings_utils.get_settings()


def _drop_marker(settings) -> None:
    root = settings.changelogs.root
    root.write_text(root.read_text().replace(MARKER, ""))


# --- #129 changelog marker ------------------------------------------------


def test_marker_present_passes(project_settings):
    result = release_utils.readiness_check(project_settings)
    assert result.errors == []


def test_marker_missing_is_an_error(project_settings):
    _drop_marker(project_settings)

    result = release_utils.readiness_check(project_settings)

    assert len(result.errors) == 1
    assert MARKER in result.errors[0]


def test_marker_missing_is_an_error_in_a_dry_run(project_settings):
    _drop_marker(project_settings)

    result = release_utils.readiness_check(project_settings, dry_run=True)

    assert len(result.errors) == 1


def test_missing_changelog_is_an_error(project_settings):
    project_settings.changelogs.root.unlink()

    result = release_utils.readiness_check(project_settings)

    assert len(result.errors) == 1
    assert "does not exist" in result.errors[0]


def test_marker_not_needed_when_a_root_package_writes_the_changelog(root_settings):
    """The root package's towncrier build writes the changelog itself."""
    _drop_marker(root_settings)

    result = release_utils.readiness_check(root_settings)

    assert result.errors == []


def test_writer_refuses_a_changelog_without_marker(multi_settings):
    """Without the marker, the entry is lost: its fragments must stay."""
    _drop_marker(multi_settings)
    root = multi_settings.changelogs.root
    before = root.read_text()
    fragment = multi_settings.root_path / "news" / "5.feature"
    assert fragment.exists()
    sections = {"repository": {"name": "Project", "changes": "- A change\n"}}

    with pytest.raises(RuntimeError, match="towncrier release notes start"):
        chgutils._update_project_changelog(
            multi_settings, sections, draft=False, version="9.9.9"
        )

    assert root.read_text() == before
    assert fragment.exists()


def test_writer_draft_ignores_a_missing_marker(project_settings):
    _drop_marker(project_settings)
    sections = {"repository": {"name": "Project", "changes": "- A change\n"}}

    entry, _ = chgutils._update_project_changelog(
        project_settings, sections, draft=True, version="9.9.9"
    )

    assert entry.startswith("## 9.9.9 (")


# --- #133 uncommitted changes ---------------------------------------------


def test_clean_tree_passes(git_project):
    _, settings = git_project

    result = release_utils.readiness_check(settings)

    assert result.errors == []
    assert result.warnings == []


def test_changed_tracked_file_is_an_error(git_project):
    _, settings = git_project
    settings.version_path.write_text("0.0.1\n")

    result = release_utils.readiness_check(settings)

    assert len(result.errors) == 1
    assert settings.version_path.name in result.errors[0]
    assert result.warnings == []


@pytest.mark.parametrize(
    "dry_run,restart",
    [
        (True, False),
        (False, True),
    ],
)
def test_changed_tracked_file_is_a_warning(git_project, dry_run, restart):
    """A dry run writes nothing; a restart follows steps that changed files."""
    _, settings = git_project
    settings.version_path.write_text("0.0.1\n")

    result = release_utils.readiness_check(settings, dry_run=dry_run, restart=restart)

    assert result.errors == []
    assert len(result.warnings) == 1
    assert settings.version_path.name in result.warnings[0]


def test_untracked_file_passes(git_project):
    _, settings = git_project
    (settings.root_path / "notes.txt").write_text("not tracked\n")

    result = release_utils.readiness_check(settings)

    assert result.errors == []


def test_folder_without_git_passes(project_settings):
    """The ``git`` step reports a missing repository on its own."""
    result = release_utils.readiness_check(project_settings)

    assert result.errors == []
    assert result.warnings == []


# --- #128 GitHub release on another forge ---------------------------------


def test_gh_release_skips_a_non_github_origin(project_settings, monkeypatch):
    printed: list[str] = []

    def _no_github(settings):
        raise ValueError("not a GitHub repository")

    monkeypatch.setattr(github_step.ghutils, "check_token", _no_github)
    monkeypatch.setattr(github_step.dutils, "indented_print", printed.append)
    state = t.PipelineState(
        dry_run=False, original_version="1.0.0", next_version="1.1.0"
    )

    assert github_step.step_gh_release("gh_release", "GitHub", project_settings, state)
    assert printed == [
        "- Skipping GitHub release creation: origin is not a GitHub repository."
    ]
