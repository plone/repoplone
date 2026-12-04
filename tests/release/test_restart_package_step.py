"""Cover restarting ``release_python`` after an earlier run set the version.

A run that fails in the upload has already set the package version and built
its changelog. Restarting from ``release_python`` must build and upload the
package without doing either again: hatch refuses the same version, and
towncrier refuses to build the changelog a second time.
"""

from repoplone import _types as t
from repoplone import settings as settings_utils
from repoplone.release.steps import python as python_step
from repoplone.utils import release as release_utils

import pytest


@pytest.fixture
def multi_settings(test_multi_package_project, bust_path_cache):
    return settings_utils.get_settings()


@pytest.fixture
def calls(monkeypatch):
    """Record the version and changelog writes, and the upload."""
    recorded: dict[str, list[str]] = {
        "version": [],
        "changelog": [],
        "publish": [],
    }
    monkeypatch.setattr(release_utils.PoCompile, "run", lambda self: None)
    monkeypatch.setattr(
        release_utils,
        "update_backend_version",
        lambda path, version: recorded["version"].append(version),
    )
    monkeypatch.setattr(
        release_utils,
        "update_backend_changelog",
        lambda *args, **kwargs: recorded["changelog"].append("built") or "",
    )
    monkeypatch.setattr(release_utils, "already_published", lambda package, v: False)
    monkeypatch.setattr(release_utils, "list_release_files", lambda *a, **k: [])
    monkeypatch.setattr(release_utils, "remove_release_files", lambda *a, **k: None)

    class _UV:
        def __init__(self, path):
            pass

        def build(self):
            pass

        def publish(self, index=""):
            recorded["publish"].append("uploaded")

    monkeypatch.setattr(release_utils, "UV", _UV)
    return recorded


def _set_package_version(monkeypatch, version: str) -> None:
    monkeypatch.setattr(release_utils, "get_backend_version", lambda path: version)


def test_resume_at_the_target_version_uploads_without_setting_it(
    multi_settings, calls, monkeypatch
):
    _set_package_version(monkeypatch, "1.1.0")
    package = multi_settings.packages_for(t.FAMILY_PYTHON)[0]
    release_utils.release_backend(
        multi_settings, package, "1.1.0", dry_run=False, resume=True
    )
    assert calls["version"] == []
    assert calls["changelog"] == []
    assert calls["publish"] == ["uploaded"]


def test_a_normal_run_still_sets_the_version(multi_settings, calls, monkeypatch):
    """Without a restart, the version is set even when it reads the target.

    The resume rule is for a restart only: a normal run keeps every write.
    """
    _set_package_version(monkeypatch, "1.1.0")
    package = multi_settings.packages_for(t.FAMILY_PYTHON)[0]
    release_utils.release_backend(
        multi_settings, package, "1.1.0", dry_run=False, resume=False
    )
    assert calls["version"] == ["1.1.0"]
    assert calls["changelog"] == ["built"]


def test_resume_below_the_target_version_still_sets_it(
    multi_settings, calls, monkeypatch
):
    """A package that never reached the target gets the full release."""
    _set_package_version(monkeypatch, "1.0.0")
    package = multi_settings.packages_for(t.FAMILY_PYTHON)[0]
    release_utils.release_backend(
        multi_settings, package, "1.1.0", dry_run=False, resume=True
    )
    assert calls["version"] == ["1.1.0"]
    assert calls["changelog"] == ["built"]
    assert calls["publish"] == ["uploaded"]


def test_the_release_python_step_passes_the_restart_on(multi_settings, monkeypatch):
    """The step reads ``resumed_step`` and passes it to every package."""
    seen: list[bool] = []

    def fake_release_backend(settings, package, version, dry_run, resume=False):
        seen.append(resume)

    monkeypatch.setattr(python_step.utils, "release_backend", fake_release_backend)
    state = t.PipelineState(
        dry_run=False, next_version="1.1.0", resumed_step="release_python"
    )
    python_step.step_release_python("release_python", "t", multi_settings, state)
    assert seen == [True] * len(multi_settings.packages_for(t.FAMILY_PYTHON))


def test_a_normal_run_passes_no_restart_on(multi_settings, monkeypatch):
    seen: list[bool] = []

    def fake_release_backend(settings, package, version, dry_run, resume=False):
        seen.append(resume)

    monkeypatch.setattr(python_step.utils, "release_backend", fake_release_backend)
    state = t.PipelineState(dry_run=False, next_version="1.1.0")
    python_step.step_release_python("release_python", "t", multi_settings, state)
    assert seen == [False] * len(multi_settings.packages_for(t.FAMILY_PYTHON))
