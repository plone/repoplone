"""Cover the GitHub requirements of the release sanity check.

The GitHub token and origin matter only to the ``gh_release`` step. A
repository whose steps leave that step out gets no warning for them.
"""

from repoplone import _types as t
from repoplone import settings as settings_utils
from repoplone.utils import release as release_utils

import pytest


@pytest.fixture
def multi_settings(test_multi_package_project, bust_path_cache):
    return settings_utils.get_settings()


@pytest.fixture
def github(monkeypatch):
    """Stand in for the GitHub token check, recording the calls."""
    calls: list[str] = []

    def check(settings: t.RepositorySettings) -> bool:
        calls.append("token")
        return False

    monkeypatch.setattr(release_utils, "gh_check_token", check)
    monkeypatch.setattr(release_utils, "UV", _UV)
    monkeypatch.setattr(release_utils, "ReleaseIt", _ReleaseIt)
    return calls


class _UV:
    min_version = "0.8.15"

    def __init__(self, path):
        pass

    def check_authentication(self, index=""):
        return True

    def check_version(self):
        return True


class _ReleaseIt:
    def __init__(self, path):
        pass

    def check_authentication(self, index=""):
        return True


def test_github_is_not_checked_without_gh_release(multi_settings, github):
    steps = ["changelog", "version", "repository", "release_python", "git", "bye"]
    result = release_utils.sanity_check(multi_settings, step_ids=steps)
    assert github == []
    assert result.warnings == []


def test_github_is_checked_when_gh_release_runs(multi_settings, github):
    steps = ["git", "gh_release", "bye"]
    result = release_utils.sanity_check(multi_settings, step_ids=steps)
    assert github == ["token"]
    assert any("GITHUB_TOKEN is not present" in warning for warning in result.warnings)


def test_github_is_checked_without_a_step_list(multi_settings, github):
    """A caller that gives no step list keeps the full check."""
    result = release_utils.sanity_check(multi_settings)
    assert github == ["token"]
    assert any("GITHUB_TOKEN is not present" in warning for warning in result.warnings)
