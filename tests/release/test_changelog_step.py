"""The changelog draft shows the version the bump keyword resolves to (#130).

The ``changelog`` step runs before the ``version`` step, so the draft cannot
read ``state.next_version`` as a version: a keyword such as ``minor`` must be
resolved first, the way the ``version`` step resolves it.
"""

from repoplone.release import _types as t
from repoplone.release.steps.changelog import step_prepare_changelog
from repoplone.utils import versions as vutils
from types import SimpleNamespace

import pytest


@pytest.fixture
def draft_versions(monkeypatch):
    """Record the version each draft is built for; print nothing."""
    versions: list[str] = []

    def _update_changelog(settings, draft=True, version=""):
        versions.append(version)
        return "## draft\n", ""

    monkeypatch.setattr(
        "repoplone.release.steps.changelog.chgutils.update_changelog",
        _update_changelog,
    )
    monkeypatch.setattr(
        "repoplone.release.steps.changelog.dutils.indented_print",
        lambda text: None,
    )
    monkeypatch.setattr(
        "repoplone.release.steps.changelog.dutils.check_confirm",
        lambda: True,
    )
    return versions


@pytest.fixture
def settings():
    return SimpleNamespace(_tmp_changelog="")


def _run(settings, state):
    return step_prepare_changelog("changelog", "Display Changelog", settings, state)


def test_keyword_draft_uses_the_resolved_version(settings, draft_versions):
    state = t.PipelineState(
        version_format="semver", original_version="1.0.0", next_version="minor"
    )
    _run(settings, state)
    assert draft_versions == [vutils.next_version("minor", "1.0.0")]
    assert draft_versions != ["minor"]


def test_explicit_version_draft_uses_that_version(settings, draft_versions):
    state = t.PipelineState(
        version_format="semver", original_version="1.0.0", next_version="2.0.0"
    )
    _run(settings, state)
    assert draft_versions == ["2.0.0"]


def test_calver_draft_uses_the_computed_version(settings, draft_versions):
    state = t.PipelineState(
        version_format="calver", original_version="20260213.0", next_version=""
    )
    _run(settings, state)
    assert draft_versions == [vutils.next_version("calver", "20260213.0")]


def test_semver_draft_without_argument_does_not_name_a_version(
    settings, draft_versions
):
    """A version picked later in a menu leaves the draft on the current one."""
    state = t.PipelineState(
        version_format="semver", original_version="1.0.0", next_version=""
    )
    _run(settings, state)
    assert draft_versions == [""]


def test_invalid_keyword_draft_falls_back_to_current(settings, draft_versions):
    """An invalid version is reported by the version step, not by the draft."""
    state = t.PipelineState(
        version_format="semver", original_version="1.0.0", next_version="bogus"
    )
    _run(settings, state)
    assert draft_versions == [""]
