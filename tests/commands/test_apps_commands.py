"""Cover the commands that work per component.

``fake-components`` declares three apps: ``backend`` (python-plone),
``volto`` (node-volto) and ``aurora`` (node-aurora), with ``@acme/videos-core``
shared by both frontend apps.
"""

from pathlib import Path
from repoplone import settings as settings_utils
from repoplone.cli import app
from repoplone.commands import dependencies as deps_cmd
from repoplone.release import _types as rt
from repoplone.release.steps import node as node_step
from repoplone.utils import changelog as changelog_utils
from repoplone.utils.dependencies import versions as versions_utils
from typer.testing import CliRunner

import json
import logging
import pytest
import tomllib


runner = CliRunner()


@pytest.fixture
def apps(test_apps_project, bust_path_cache) -> Path:
    return test_apps_project


@pytest.fixture
def latest(monkeypatch):
    """Answer the registries without the network."""
    answers = {
        "Products.CMFPlone": "6.2.4",
        "@plone/volto": "19.0.0-alpha.7",
        "@plone/aurora": "1.0.0-alpha.31",
    }
    monkeypatch.setattr(
        versions_utils, "python_latest_package_version", lambda name: answers[name]
    )
    monkeypatch.setattr(
        versions_utils, "node_latest_package_version", lambda name: answers[name]
    )
    return answers


@pytest.fixture
def make_targets(monkeypatch) -> list[str]:
    """Record the make targets the commands run, instead of running them."""
    targets: list[str] = []

    class FakeMake:
        def __init__(self, path):
            pass

        def run(self, target):
            targets.append(target)

    monkeypatch.setattr(deps_cmd, "Make", FakeMake)
    return targets


def _rows(stdout: str, title: str) -> list[str]:
    return [line for line in stdout.splitlines() if f" {title} " in line]


# ------------------------------------------------------------ deps info


def test_deps_info_lists_every_app(apps):
    result = runner.invoke(app, ["deps", "info"])
    assert result.exit_code == 0
    assert "Products.CMFPlone" in _rows(result.stdout, "Backend")[0]
    assert "@plone/volto" in _rows(result.stdout, "Volto")[0]
    assert "@plone/aurora" in _rows(result.stdout, "Aurora")[0]


def test_deps_check_compares_each_app(apps, latest):
    result = runner.invoke(app, ["deps", "check"])
    assert result.exit_code == 0
    (backend,) = _rows(result.stdout, "Backend")
    assert "6.2.3" in backend
    assert "6.2.4" in backend
    (volto,) = _rows(result.stdout, "Volto")
    assert "19.0.0-alpha.6" in volto
    assert "19.0.0-alpha.7" in volto
    (aurora,) = _rows(result.stdout, "Aurora")
    assert "1.0.0-alpha.30" in aurora
    assert "1.0.0-alpha.31" in aurora


def test_deps_check_reports_an_app_not_managed_by_uv(apps, latest):
    """A python component outside uv gets a row saying so; the others still print."""
    pyproject = apps / "backend" / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text().replace("managed = true", "managed = false")
    )
    result = runner.invoke(app, ["deps", "check"], env={"COLUMNS": "200"})
    assert result.exit_code == 0, result.stdout
    (backend,) = _rows(result.stdout, "Backend")
    assert "Products.CMFPlone" in backend
    # The version in use is known; only the latest one is not looked up.
    assert backend.index("6.2.3") < backend.index("not managed by uv")
    assert "6.2.4" not in backend
    (volto,) = _rows(result.stdout, "Volto")
    assert "19.0.0-alpha.7" in volto
    (aurora,) = _rows(result.stdout, "Aurora")
    assert "1.0.0-alpha.31" in aurora


# --------------------------------------------------------- deps upgrade


def test_deps_upgrade_aurora(apps, latest, make_targets):
    result = runner.invoke(app, ["deps", "upgrade", "aurora"])
    assert result.exit_code == 0, result.stdout
    assert "Upgrade @plone/aurora (Aurora) from 1.0.0-alpha.30 to 1.0.0-alpha.31" in (
        result.stdout
    )
    text = (apps / "aurora" / "pnpm-workspace.yaml").read_text()
    assert "'@plone/aurora': 1.0.0-alpha.31\n" in text
    assert make_targets == ["aurora-install"]
    # The news entry goes to the component's first package.
    assert "packages/aurora-videos/news" in result.stdout.replace("\n", "")


def test_deps_upgrade_volto_leaves_aurora_alone(
    apps, latest, make_targets, monkeypatch
):
    monkeypatch.setattr(
        deps_cmd.dependencies, "sync_distribution", lambda *a, **k: False
    )
    aurora_before = (apps / "aurora" / "pnpm-workspace.yaml").read_text()
    result = runner.invoke(app, ["deps", "upgrade", "VOLTO"])
    assert result.exit_code == 0, result.stdout
    data = json.loads((apps / "volto" / "mrs.developer.json").read_text())
    assert data["core"]["tag"] == "19.0.0-alpha.7"
    assert (apps / "aurora" / "pnpm-workspace.yaml").read_text() == aurora_before
    assert make_targets == ["volto-install"]


def test_deps_upgrade_backend(apps, latest, make_targets, monkeypatch):
    calls = []

    def update(settings, pyproject, package, version):
        calls.append((pyproject, package, version))
        return True

    monkeypatch.setattr(deps_cmd.dependencies, "update_backend_constraints", update)
    result = runner.invoke(app, ["deps", "upgrade", "backend"])
    assert result.exit_code == 0, result.stdout
    assert calls == [
        (apps / "backend" / "pyproject.toml", "Products.CMFPlone", "6.2.4")
    ]
    assert (apps / "backend" / "version.txt").read_text() == "6.2.4\n"
    assert make_targets == ["backend-install"]


def test_deps_upgrade_already_current(apps, latest, make_targets):
    result = runner.invoke(app, ["deps", "upgrade", "aurora", "1.0.0-alpha.30"])
    assert result.exit_code == 0
    assert "already at version 1.0.0-alpha.30" in result.stdout
    assert make_targets == []


def test_deps_upgrade_unknown_app(apps):
    result = runner.invoke(app, ["deps", "upgrade", "frontend"])
    assert result.exit_code == 1
    assert "no app named 'frontend'" in result.stdout
    assert "'backend', 'volto', 'aurora'" in result.stdout


def test_deps_upgrade_rejects_a_pypi_version_for_node(apps):
    result = runner.invoke(app, ["deps", "upgrade", "aurora", "1.0.0a31"])
    assert result.exit_code == 1
    assert "Did you mean 1.0.0-alpha.31?" in result.stdout


def test_deps_upgrade_disabled_frontend_keeps_its_message(
    test_backend_only_project, bust_path_cache
):
    result = runner.invoke(app, ["deps", "upgrade", "frontend"])
    assert result.exit_code == 1
    assert "Frontend app is not enabled in repository.toml" in result.stdout


# ------------------------------------------------------ deps sync / constraints


def test_deps_sync_all_apps(apps, make_targets):
    result = runner.invoke(app, ["deps", "sync"])
    assert result.exit_code == 0
    assert make_targets == ["backend-install", "volto-install", "aurora-install"]


def test_deps_sync_one_app(apps, make_targets):
    result = runner.invoke(app, ["deps", "sync", "aurora"])
    assert result.exit_code == 0
    assert make_targets == ["aurora-install"]


def test_deps_sync_implicit_names(test_public_project, bust_path_cache, make_targets):
    result = runner.invoke(app, ["deps", "sync", "both"])
    assert result.exit_code == 0
    assert make_targets == ["backend-install", "frontend-install"]


def test_deps_constraints_needs_a_python_app(apps):
    result = runner.invoke(app, ["deps", "constraints", "volto"])
    assert result.exit_code == 1
    assert "App must be a python app: 'backend'." in result.stdout


# --------------------------------------------------- versions dependencies


def test_versions_dependencies_rows(apps):
    result = runner.invoke(app, ["versions", "dependencies"])
    assert result.exit_code == 0
    assert "6.2.3" in _rows(result.stdout, "Backend")[0]
    # Volto builds on @plone/volto itself: no extra Volto core row.
    (volto,) = _rows(result.stdout, "Volto")
    assert "19.0.0-alpha.6" in volto
    (aurora,) = _rows(result.stdout, "Aurora")
    assert "1.0.0-alpha.30" in aurora


# ---------------------------------------------------------- changelog copy


def test_changelog_is_copied_to_its_app(apps):
    result = settings_utils.get_settings()
    package = result.package("@acme/aurora-videos")
    (package.path / "CHANGELOG.md").write_text("# aurora-videos 1.0.1\n")
    changelog_utils._copy_to_apps(result, package)
    assert (apps / "aurora" / "CHANGELOG.md").read_text() == ("# aurora-videos 1.0.1\n")
    assert "aurora-videos" not in (apps / "volto" / "CHANGELOG.md").read_text()


def test_changelog_copy_warns_when_app_has_no_changelog(apps, caplog):
    """The copy is skipped, the file is not created, and the skip is reported."""
    result = settings_utils.get_settings()
    package = result.package("@acme/aurora-videos")
    (package.path / "CHANGELOG.md").write_text("# aurora-videos 1.0.1\n")
    missing = apps / "aurora" / "CHANGELOG.md"
    missing.unlink()
    with caplog.at_level(logging.WARNING, logger="repoplone"):
        changelog_utils._copy_to_apps(result, package)
    assert not missing.exists()
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("@acme/aurora-videos" in w and str(missing) in w for w in warnings)


def test_changelog_preview_warns_before_the_release(apps, caplog):
    """The preview reports the copy a release would skip, and creates nothing."""
    missing = apps / "aurora" / "CHANGELOG.md"
    missing.unlink()
    with caplog.at_level(logging.WARNING, logger="repoplone"):
        result = runner.invoke(app, ["changelog", "preview"])
    assert result.exit_code == 0, result.output
    assert not missing.exists()
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert [w for w in warnings if "Not copying" in w] == [
        f"Not copying the changelog of @acme/aurora-videos to {missing}: "
        "the file does not exist."
    ]


def test_changelog_preview_is_quiet_when_every_copy_has_a_file(apps, caplog):
    with caplog.at_level(logging.WARNING, logger="repoplone"):
        result = runner.invoke(app, ["changelog", "preview"])
    assert result.exit_code == 0, result.output
    assert not [r for r in caplog.records if "Not copying" in r.getMessage()]


def test_shared_package_changelog_is_not_copied(apps):
    """No component names videos-core as its changelog_package."""
    result = settings_utils.get_settings()
    package = result.package("@acme/videos-core")
    before = {
        name: (apps / name / "CHANGELOG.md").read_text() for name in ("volto", "aurora")
    }
    (package.path / "CHANGELOG.md").write_text("# videos-core 1.0.1\n")
    changelog_utils._copy_to_apps(result, package)
    for name, text in before.items():
        assert (apps / name / "CHANGELOG.md").read_text() == text


def test_implicit_frontend_changelog_copy(test_public_project, bust_path_cache):
    """The primary node package still feeds frontend/CHANGELOG.md."""
    result = settings_utils.get_settings()
    package = result.frontend
    frontend = test_public_project / "frontend" / "CHANGELOG.md"
    frontend.write_text("# old\n")
    (package.path / "CHANGELOG.md").write_text("# frontend 1.0.1\n")
    changelog_utils._copy_to_apps(result, package)
    assert frontend.read_text() == "# frontend 1.0.1\n"


# ---------------------------------------------------------- release


def test_release_node_step_releases_a_shared_package_once(apps, monkeypatch):
    released: list[str] = []
    monkeypatch.setattr(
        node_step.utils,
        "release_frontend",
        lambda settings, package, version, dry_run, resume=False: released.append(
            package.name
        ),
    )
    result = settings_utils.get_settings()
    state = rt.PipelineState(dry_run=True, next_version="1.0.0")
    assert node_step.step_release_node("id", "t", result, state) is True
    assert released == [
        "@acme/volto-videos",
        "@acme/aurora-videos",
        "@acme/videos-core",
    ]


# ---------------------------------------------------------- github-outputs


def _outputs(stdout: str) -> tuple[dict[str, str], list[str]]:
    lines = stdout.splitlines()
    start = lines.index("paths-filter<<REPOPLONE_PATHS_FILTER")
    end = lines.index("REPOPLONE_PATHS_FILTER")
    simple = dict(line.split("=", 1) for line in lines[:start])
    return simple, lines[start + 1 : end]


def test_github_outputs_explicit(apps):
    result = runner.invoke(app, ["settings", "github-outputs"])
    assert result.exit_code == 0
    outputs, paths_filter = _outputs(result.stdout)
    assert outputs["image-name-prefix"] == "ghcr.io/organization/fake-components"
    assert outputs["backend-version"] == "6.2.3"
    assert outputs["volto-version"] == "19.0.0-alpha.6"
    assert outputs["volto-volto-version"] == "19.0.0-alpha.6"
    assert outputs["aurora-version"] == "1.0.0-alpha.30"
    assert "aurora-volto-version" not in outputs
    data = json.loads(outputs["apps"])
    assert [c["name"] for c in data] == ["backend", "volto", "aurora"]
    assert data[2]["path"] == "aurora"
    assert data[2]["image_name"] == "ghcr.io/organization/fake-components-aurora"
    # The deprecated name repeats the same value until 2.x.
    assert outputs["components"] == outputs["apps"]
    packages = {p["name"]: p for p in json.loads(outputs["packages"])}
    assert packages["@acme/videos-core"]["apps"] == ["volto", "aurora"]
    assert packages["@acme/videos-core"]["components"] == ["volto", "aurora"]
    assert packages["@acme/videos-core"]["path"] == "packages/videos-core"
    assert paths_filter[:3] == [
        "backend:",
        "  - 'backend/**'",
        "  - 'packages/acme-videos/**'",
    ]
    assert "aurora:" in paths_filter


def test_github_outputs_apps_by_name(apps):
    """``apps-by-name`` carries the entries of ``apps``, keyed by app name."""
    result = runner.invoke(app, ["settings", "github-outputs"])
    assert result.exit_code == 0
    outputs, _ = _outputs(result.stdout)
    by_name = json.loads(outputs["apps-by-name"])
    listed = json.loads(outputs["apps"])
    assert list(by_name) == ["backend", "volto", "aurora"]
    assert list(by_name.values()) == listed
    assert by_name["volto"]["volto_version"] == "19.0.0-alpha.6"


def test_github_outputs_implicit(test_public_project, bust_path_cache):
    result = runner.invoke(app, ["settings", "github-outputs"])
    assert result.exit_code == 0
    outputs, paths_filter = _outputs(result.stdout)
    assert [c["name"] for c in json.loads(outputs["apps"])] == [
        "backend",
        "frontend",
    ]
    assert outputs["frontend-version"] == outputs["frontend-volto-version"]
    assert "frontend:" in paths_filter
    assert "  - 'frontend/**'" in paths_filter


# --------------------------------------------------------- migrate --apps


def _app_view(result) -> list[tuple]:
    return [
        (c.name, c.type, c.path, c.base_package, c.packages, c.changelog_package)
        for c in result.apps
    ]


@pytest.mark.parametrize(
    "fixture,option",
    [
        ["test_multi_package_project", "--apps"],
        ["test_public_project", "--apps"],
        ["test_frontend_only_project", "--apps"],
        # The deprecated name of the option keeps working until 2.x.
        ["test_multi_package_project", "--components"],
    ],
)
def test_migrate_apps_keeps_the_apps(request, bust_path_cache, fixture, option):
    path = request.getfixturevalue(fixture)
    before = settings_utils.get_settings()
    result = runner.invoke(app, ["settings", "migrate", option])
    assert result.exit_code == 0, result.stdout
    assert "Declared the apps" in result.stdout
    data = tomllib.loads((path / "repository.toml").read_text())
    assert data["spec_version"] == "2"
    assert "component" not in data
    assert [c["name"] for c in data["app"]] == [c.name for c in before.apps]
    settings_utils.get_cwd_path.cache_clear()
    after = settings_utils.get_settings()
    assert after.explicit_apps is True
    assert _app_view(after) == _app_view(before)


def test_migrate_apps_refuses_explicit_files(apps):
    result = runner.invoke(app, ["settings", "migrate", "--apps"])
    assert result.exit_code == 1
    assert "already declares [[app]] tables" in result.stdout


def test_migrate_apps_refuses_another_path(
    test_multi_package_project, bust_path_cache, tmp_path
):
    other = tmp_path / "other.toml"
    other.write_text((test_multi_package_project / "repository.toml").read_text())
    result = runner.invoke(app, ["settings", "migrate", "--apps", "--path", str(other)])
    assert result.exit_code == 1
    assert "only works on the detected" in result.stdout


@pytest.mark.parametrize(
    "command", [["settings", "migrate", "--help"], ["deps", "upgrade", "--help"]]
)
def test_help_shows_the_app_table(command: list[str]):
    """Rich would read [[app]] as markup and print []."""
    result = runner.invoke(app, command)
    assert result.exit_code == 0
    assert "[[app]]" in result.stdout
    assert "[] " not in result.stdout
