"""A post release is refused when the repository has a Node package (#131).

A post release such as ``1.0.0.post1`` has no semantic version form, and the
Node packages would silently receive the base version. The version step
refuses it before anything is written, and ``versions next`` does not show a
wrong frontend value.
"""

from repoplone import _types
from repoplone import settings as settings_module
from repoplone.release import _types as t
from repoplone.release.steps import version as version_step
from repoplone.utils import versions as vutils

import pytest


POST = "1.0.0.post1"


@pytest.fixture
def node_settings(test_public_project, bust_path_cache):
    """The fake distribution has an enabled Node package."""
    return settings_module.get_settings()


@pytest.fixture
def backend_settings(test_backend_only_project, bust_path_cache):
    """The backend-only fixture has no Node package."""
    return settings_module.get_settings()


@pytest.fixture
def captured(monkeypatch):
    messages: list[str] = []
    monkeypatch.setattr(
        "repoplone.release.steps.version.dutils.print",
        lambda *args, **kwargs: messages.append(str(args[0])),
    )
    monkeypatch.setattr(
        "repoplone.release.steps.version.dutils.indented_print",
        lambda *args, **kwargs: messages.append(str(args[0])),
    )
    monkeypatch.setattr(
        "repoplone.release.steps.version.dutils.check_confirm",
        lambda: True,
    )
    return messages


def test_node_repository_has_an_enabled_node_package(node_settings):
    """Guard for the other tests: the fixture really exercises the refusal."""
    assert any(p.enabled for p in node_settings.packages_for(_types.FAMILY_NODE))


def test_resolve_skipped_version_refuses_post_with_node(node_settings):
    with pytest.raises(ValueError, match="post release"):
        version_step.resolve_skipped_version(node_settings, "1.0.0a0", POST)


def test_version_step_refuses_post_with_node(node_settings, captured):
    state = t.PipelineState(
        version_format="semver", original_version="1.0.0a0", next_version=POST
    )
    ok = version_step.step_next_version("version", "Next version", node_settings, state)
    assert ok is False
    assert any("post release" in line for line in captured), captured
    assert state.next_version == POST


def test_post_is_allowed_without_node_package(backend_settings, captured, monkeypatch):
    monkeypatch.setattr(
        "repoplone.release.steps.version.utils.valid_next_version",
        lambda settings, version: True,
    )
    version = version_step.resolve_skipped_version(backend_settings, "1.0.0a0", POST)
    assert version == vutils.next_version(POST, "1.0.0a0")


def test_versions_next_shows_not_available_for_post(node_settings):
    rows = {
        version["bump"]: version
        for version in vutils.report_next_versions(node_settings)
    }
    assert rows["post"]["frontend"] == "not available"
    assert rows["post"]["repository"]
    assert rows["minor"]["frontend"] != "not available"


def test_is_post_release():
    assert vutils.is_post_release(POST)
    assert not vutils.is_post_release("1.0.0")
    assert not vutils.is_post_release("1.0.0a1")
    assert not vutils.is_post_release("20260101.1")
