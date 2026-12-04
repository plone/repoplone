"""Cover the version a restart takes as the one before the release.

A release that failed after the ``repository`` step has already written the
new version to the version file. A restart must read the old version from the
latest version tag, or the compose files and the closing message get the new
version twice.
"""

from git import Repo
from repoplone import settings as settings_utils
from repoplone.release.pipeline import ReleasePipeline
from repoplone.utils import release as release_utils
from types import SimpleNamespace

import pytest


@pytest.fixture
def tagged_project(test_multi_package_project, bust_path_cache):
    """The multi-package project as a git repository tagged at 1.0.0.

    The version file then holds 1.1.0, as it does after a failed release.
    """
    root = test_multi_package_project
    repo = Repo.init(root, initial_branch="main")
    with repo.config_writer() as config:
        config.set_value("user", "name", "Test")
        config.set_value("user", "email", "test@example.com")
    repo.git.add("-A")
    repo.git.commit("-q", "-m", "Initial")
    repo.create_tag("1.0.0", message="Release 1.0.0")
    settings = settings_utils.get_settings()
    settings.version_path.write_text("1.1.0\n")
    return root


def test_the_version_before_is_the_latest_tag(tagged_project):
    settings = SimpleNamespace(root_path=tagged_project, version="1.1.0")
    assert release_utils.version_before_release(settings, "1.1.0") == "1.0.0"


def test_the_version_before_falls_back_to_the_version_file(tmp_path):
    """A folder without a repository has no tag: the version file answers."""
    settings = SimpleNamespace(root_path=tmp_path, version="1.1.0")
    assert release_utils.version_before_release(settings, "1.2.0") == "1.1.0"


def test_a_restart_from_repository_keeps_the_old_version(tagged_project):
    settings = settings_utils.get_settings()
    assert settings.version == "1.1.0"
    pipeline = ReleasePipeline(
        settings, desired_version="1.1.0", start_step="repository"
    )
    assert pipeline.state.original_version == "1.0.0"
    assert pipeline.state.resumed_step == "repository"


def test_a_normal_run_reads_the_version_file(tagged_project):
    """Without a restart the version file is the source, as before."""
    settings = settings_utils.get_settings()
    pipeline = ReleasePipeline(settings, desired_version="1.2.0")
    assert pipeline.state.original_version == "1.1.0"
    assert pipeline.state.resumed_step == ""


def test_a_restart_before_the_version_step_reads_the_version_file(tagged_project):
    """The version file is not written yet, so it is still the old version."""
    settings = settings_utils.get_settings()
    pipeline = ReleasePipeline(
        settings, desired_version="1.2.0", start_step="changelog"
    )
    assert pipeline.state.original_version == "1.1.0"


def test_a_restart_after_the_tag_names_the_tagged_release_as_the_target(
    tagged_project,
):
    """A ``git`` or later restart runs after the tag of the release exists.

    That tag is the release itself, not its predecessor: it is skipped.
    """
    repo = Repo(tagged_project)
    repo.create_tag("1.1.0", message="Release 1.1.0")
    settings = settings_utils.get_settings()
    pipeline = ReleasePipeline(settings, desired_version="1.1.0", start_step="git")
    assert pipeline.state.original_version == "1.0.0"
