"""Tests for the ``repository`` release step (#29).

The step is split into three helpers, each covered here independently:

* ``_update_changelog`` — delegates to the changelog machinery on a real run
  and is a no-op on dry-run.
* ``_update_version_file`` — writes ``next_version`` to ``settings.version_path``
  on a real run; leaves the file untouched on dry-run.
* ``_update_compose_files`` — replaces ``original_version`` with
  ``next_version`` in the image tags of compose files (#134); missing files
  are reported but never created; writes are skipped on dry-run.

A single orchestrator test then confirms ``step_update_repository`` wires the
helpers together and reports success.
"""

from repoplone import settings as settings_module
from repoplone.release import _types as t
from repoplone.release.steps import repository as repo_step
from repoplone.release.steps.changelog import step_prepare_changelog

import pytest


@pytest.fixture
def captured_output(monkeypatch):
    """Capture indented_print calls from the repository step module."""
    captured: list[str] = []
    monkeypatch.setattr(
        "repoplone.release.steps.repository.dutils.indented_print",
        lambda text: captured.append(text),
    )
    return captured


@pytest.fixture
def stub_changelog(monkeypatch):
    """Replace the changelog updater with a recording stub."""
    calls: list[tuple] = []

    def _stub(settings, draft, version):
        calls.append((settings, draft, version))
        return f"## {version} (2026-01-01)\n", ""

    monkeypatch.setattr(
        "repoplone.release.steps.repository.chgutils.update_changelog",
        _stub,
    )
    return calls


@pytest.fixture
def repo_settings(test_public_project, bust_path_cache):
    return settings_module.get_settings()


# ---------------------------------------------------------------------------
# _update_version_file
# ---------------------------------------------------------------------------


def test_update_version_file_dry_run_does_not_write(repo_settings, captured_output):
    version_file = repo_settings.version_path
    original = version_file.read_text()
    state = t.PipelineState(dry_run=True, next_version="9.9.9")

    repo_step._update_version_file(repo_settings, state)

    assert version_file.read_text() == original
    assert captured_output == [f"- Would update {version_file} file"]


def test_update_version_file_real_run_writes(repo_settings, captured_output):
    version_file = repo_settings.version_path
    state = t.PipelineState(dry_run=False, next_version="9.9.9")

    repo_step._update_version_file(repo_settings, state)

    assert version_file.read_text() == "9.9.9\n"
    assert captured_output == [f"- Updated {version_file} file"]


# ---------------------------------------------------------------------------
# _update_compose_files
# ---------------------------------------------------------------------------


def test_update_compose_files_dry_run_does_not_write(repo_settings, captured_output):
    compose_files = [
        path for path in repo_settings.compose_path if path.exists() and path.is_file()
    ]
    assert compose_files, "fixture must contain at least one docker-compose file"
    snapshots = {path: path.read_text() for path in compose_files}
    state = t.PipelineState(
        dry_run=True, original_version="1.0.0", next_version="9.9.9"
    )

    repo_step._update_compose_files(repo_settings, state)

    for path, content in snapshots.items():
        assert path.read_text() == content
    assert any("Would update" in line for line in captured_output)


def test_update_compose_files_real_run_replaces_version(
    repo_settings, captured_output, tmp_path
):
    compose = tmp_path / "docker-compose.yml"
    compose.write_text(
        "services:\n"
        "  backend:\n"
        "    image: ghcr.io/example/app-backend:1.0.0\n"
        "  db:\n"
        "    image: postgres:1.0.0\n"
    )
    repo_settings.compose_path = [compose]
    repo_settings.container_images_prefix = "ghcr.io/example/app"
    state = t.PipelineState(
        dry_run=False, original_version="1.0.0", next_version="9.9.9"
    )

    repo_step._update_compose_files(repo_settings, state)

    assert compose.read_text() == (
        "services:\n"
        "  backend:\n"
        "    image: ghcr.io/example/app-backend:9.9.9\n"
        "  db:\n"
        "    image: postgres:1.0.0\n"
    )
    assert captured_output == [f"- Updated {compose} file"]


@pytest.mark.parametrize(
    "prefix,line,expected",
    [
        # Plain tag
        (
            "ghcr.io/org/app",
            "    image: ghcr.io/org/app-backend:1.0.0\n",
            "    image: ghcr.io/org/app-backend:2.0.0\n",
        ),
        # Tag as a variable default
        (
            "ghcr.io/org/app",
            "    image: ghcr.io/org/app-frontend:${APP_VERSION:-1.0.0}\n",
            "    image: ghcr.io/org/app-frontend:${APP_VERSION:-2.0.0}\n",
        ),
        # Prefix as a variable default
        (
            "ghcr.io/org/app",
            "    image: ${PREFIX:-ghcr.io/org/app}-volto:${VERSION:-1.0.0}\n",
            "    image: ${PREFIX:-ghcr.io/org/app}-volto:${VERSION:-2.0.0}\n",
        ),
        # Quoted value
        (
            "ghcr.io/org/app",
            '    image: "ghcr.io/org/app-backend:1.0.0"\n',
            '    image: "ghcr.io/org/app-backend:2.0.0"\n',
        ),
        # Another image with the same tag
        (
            "ghcr.io/org/app",
            "    image: plone/plone-zeo:1.0.0\n",
            "    image: plone/plone-zeo:1.0.0\n",
        ),
        # The version outside an image line
        (
            "ghcr.io/org/app",
            "      - APP_RELEASE=1.0.0\n",
            "      - APP_RELEASE=1.0.0\n",
        ),
        # A longer version that starts with the old one
        (
            "ghcr.io/org/app",
            "    image: ghcr.io/org/app-backend:1.0.0a1\n",
            "    image: ghcr.io/org/app-backend:1.0.0a1\n",
        ),
        # A version that ends with the old one
        (
            "ghcr.io/org/app",
            "    image: ghcr.io/org/app-backend:11.0.0\n",
            "    image: ghcr.io/org/app-backend:11.0.0\n",
        ),
        # No prefix: every image tag
        (
            "",
            "    image: example:1.0.0\n",
            "    image: example:2.0.0\n",
        ),
    ],
)
def test_bump_image_tags(prefix, line, expected):
    assert repo_step.bump_image_tags(line, prefix, "1.0.0", "2.0.0") == expected


def test_update_compose_files_after_a_dev_version_replaces_the_last_release(
    repo_settings, captured_output, tmp_path, monkeypatch
):
    """No image is tagged with a development version: the tags keep the release."""
    compose = tmp_path / "docker-compose.yml"
    compose.write_text("services:\n  backend:\n    image: ghcr.io/example/app:1.0.0\n")
    repo_settings.compose_path = [compose]
    repo_settings.container_images_prefix = "ghcr.io/example/app"
    monkeypatch.setattr(
        "repoplone.release.steps.repository.release_utils.version_before_release",
        lambda settings, release_version: "1.0.0",
    )
    state = t.PipelineState(
        dry_run=False, original_version="1.0.1.dev0", next_version="1.0.1"
    )

    repo_step._update_compose_files(repo_settings, state)

    assert compose.read_text() == (
        "services:\n  backend:\n    image: ghcr.io/example/app:1.0.1\n"
    )


def test_update_compose_files_missing_file_reports_no_op(
    repo_settings, captured_output, tmp_path
):
    missing = tmp_path / "absent.yml"
    repo_settings.compose_path = [missing]
    state = t.PipelineState(
        dry_run=False, original_version="1.0.0", next_version="9.9.9"
    )

    repo_step._update_compose_files(repo_settings, state)

    assert not missing.exists()
    assert captured_output == [f"- No {missing} file to update"]


# ---------------------------------------------------------------------------
# _update_changelog
# ---------------------------------------------------------------------------


def test_update_changelog_dry_run_skips_machinery(
    repo_settings, captured_output, stub_changelog
):
    state = t.PipelineState(dry_run=True, next_version="9.9.9")

    repo_step._update_changelog(repo_settings, state)

    assert stub_changelog == []
    assert captured_output == [f"- Would update {repo_settings.changelogs.root} file"]


def test_update_changelog_real_run_invokes_machinery(
    repo_settings, captured_output, stub_changelog
):
    state = t.PipelineState(dry_run=False, next_version="9.9.9")

    repo_step._update_changelog(repo_settings, state)

    assert len(stub_changelog) == 1
    _, draft, version = stub_changelog[0]
    assert draft is False
    assert version == "9.9.9"
    assert captured_output == [f"- Updated {repo_settings.changelogs.root} file"]


def test_update_changelog_real_run_stores_entry_for_gh_release(
    repo_settings, captured_output, stub_changelog
):
    """The GitHub release body must use the entry for ``next_version``."""
    state = t.PipelineState(
        dry_run=False, next_version="9.9.9", changelog="## 1.0.0 (2026-01-01)\n"
    )

    repo_step._update_changelog(repo_settings, state)

    assert state.changelog == "## 9.9.9 (2026-01-01)\n"


def test_repository_step_entry_uses_next_version_after_the_changelog_display(
    repo_settings, monkeypatch
):
    """Regression: the entry is written for the resolved ``next_version``.

    The ``changelog`` step runs before the ``version`` step, so when the next
    version is chosen interactively its draft falls back to ``version.txt``
    (the current version). The display changes nothing in the state, and the
    ``repository`` step writes the entry for the resolved ``next_version``.
    """
    monkeypatch.setattr(
        "repoplone.release.steps.changelog.dutils.check_confirm", lambda: True
    )
    monkeypatch.setattr(
        "repoplone.release.steps.changelog.dutils.indented_print", lambda text: None
    )
    monkeypatch.setattr(
        "repoplone.release.steps.repository.dutils.indented_print", lambda text: None
    )
    original_version = repo_settings.version_path.read_text().strip()
    next_version = "99.0.0"
    # Next version not known yet, as when it is prompted in the version step
    state = t.PipelineState(
        dry_run=False, original_version=original_version, next_version=""
    )
    assert step_prepare_changelog("changelog", "Changelog", repo_settings, state)
    assert state.changelog == ""

    state.next_version = next_version
    repo_step._update_changelog(repo_settings, state)

    assert state.changelog.startswith(f"## {next_version} (")
    changelog = repo_settings.changelogs.root.read_text()
    assert f"## {next_version} (" in changelog


# ---------------------------------------------------------------------------
# step_update_repository orchestrator
# ---------------------------------------------------------------------------


def test_step_update_repository_wires_all_helpers(
    repo_settings, captured_output, stub_changelog
):
    """Smoke test: dry-run path returns True and never writes version.txt."""
    version_file = repo_settings.version_path
    original = version_file.read_text()
    state = t.PipelineState(
        dry_run=True, original_version=original.strip(), next_version="9.9.9"
    )

    ok = repo_step.step_update_repository("repository", "Update", repo_settings, state)

    assert ok is True
    assert version_file.read_text() == original
    assert stub_changelog == []
    # One message per artefact: changelog + version.txt + one compose file
    assert len(captured_output) >= 3
    assert all("Would update" in line or "No " in line for line in captured_output)
