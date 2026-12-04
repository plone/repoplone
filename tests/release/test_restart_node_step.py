"""Cover restarting ``release_node`` after an earlier run set the version.

A run that fails in ``npm publish`` has already set the version and built the
changelog of a Node package. Restarting from ``release_node`` must publish it
without doing either again, as ``release_python`` does for Python packages.
"""

from repoplone import _types as t
from repoplone import settings as settings_utils
from repoplone.release.steps import node as node_step
from repoplone.utils import release as release_utils

import pytest


@pytest.fixture
def multi_settings(test_multi_package_project, bust_path_cache):
    return settings_utils.get_settings()


@pytest.fixture
def calls(monkeypatch):
    """Record the version and changelog writes, and the release-it runs."""
    recorded: dict[str, list] = {
        "version": [],
        "changelog": [],
        "release_it": [],
    }
    monkeypatch.setattr(
        release_utils,
        "update_frontend_version",
        lambda path, version: recorded["version"].append(version),
    )
    monkeypatch.setattr(
        release_utils,
        "update_frontend_changelog",
        lambda *args, **kwargs: recorded["changelog"].append("built") or "",
    )
    monkeypatch.setattr(release_utils, "already_published", lambda package, v: False)

    class _ReleaseIt:
        def __init__(self, path):
            pass

        def run(self, dry_run, publish, version, bump=True, index=""):
            recorded["release_it"].append({
                "publish": publish,
                "version": version,
                "bump": bump,
            })
            return True

    monkeypatch.setattr(release_utils, "ReleaseIt", _ReleaseIt)
    return recorded


def _set_frontend_version(monkeypatch, version: str) -> None:
    monkeypatch.setattr(release_utils, "get_frontend_version", lambda path: version)


def _node_package(multi_settings):
    return multi_settings.packages_for(t.FAMILY_NODE)[0]


def _force_publish(package):
    package.publish = True


def test_resume_at_the_target_version_publishes_without_setting_it(
    multi_settings, calls, monkeypatch
):
    _set_frontend_version(monkeypatch, "1.1.0")
    package = _node_package(multi_settings)
    _force_publish(package)
    release_utils.release_frontend(
        multi_settings, package, "1.1.0", dry_run=False, resume=True
    )
    assert calls["version"] == []
    assert calls["changelog"] == []
    assert calls["release_it"] == [{"publish": True, "version": "1.1.0", "bump": False}]


def test_a_normal_run_still_sets_the_version(multi_settings, calls, monkeypatch):
    """Without a restart the version is set even when it reads the target."""
    _set_frontend_version(monkeypatch, "1.1.0")
    package = _node_package(multi_settings)
    _force_publish(package)
    release_utils.release_frontend(
        multi_settings, package, "1.1.0", dry_run=False, resume=False
    )
    assert calls["release_it"] == [{"publish": True, "version": "1.1.0", "bump": True}]


def test_resume_below_the_target_version_still_bumps(
    multi_settings, calls, monkeypatch
):
    """A package that never reached the target gets the full release."""
    _set_frontend_version(monkeypatch, "1.0.0")
    package = _node_package(multi_settings)
    _force_publish(package)
    release_utils.release_frontend(
        multi_settings, package, "1.1.0", dry_run=False, resume=True
    )
    assert calls["release_it"] == [{"publish": True, "version": "1.1.0", "bump": True}]


def test_resume_at_the_target_version_of_an_unpublished_package(
    multi_settings, calls, monkeypatch
):
    """A package that does not publish only needed its version and changelog."""
    _set_frontend_version(monkeypatch, "1.1.0")
    package = _node_package(multi_settings)
    package.publish = False
    release_utils.release_frontend(
        multi_settings, package, "1.1.0", dry_run=False, resume=True
    )
    assert calls["version"] == []
    assert calls["changelog"] == []
    assert calls["release_it"] == []


def test_the_release_node_step_passes_the_restart_on(multi_settings, monkeypatch):
    """The step reads ``resumed_step`` and passes it to every package."""
    seen: list[bool] = []

    def fake_release_frontend(settings, package, version, dry_run, resume=False):
        seen.append(resume)

    monkeypatch.setattr(node_step.utils, "release_frontend", fake_release_frontend)
    state = t.PipelineState(
        dry_run=False, next_version="1.1.0", resumed_step="release_node"
    )
    node_step.step_release_node("release_node", "t", multi_settings, state)
    assert seen == [True] * len(multi_settings.packages_for(t.FAMILY_NODE))


def test_a_normal_run_passes_no_restart_on(multi_settings, monkeypatch):
    seen: list[bool] = []

    def fake_release_frontend(settings, package, version, dry_run, resume=False):
        seen.append(resume)

    monkeypatch.setattr(node_step.utils, "release_frontend", fake_release_frontend)
    state = t.PipelineState(dry_run=False, next_version="1.1.0")
    node_step.step_release_node("release_node", "t", multi_settings, state)
    assert seen == [False] * len(multi_settings.packages_for(t.FAMILY_NODE))
