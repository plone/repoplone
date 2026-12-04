from pathlib import Path
from repoplone import exceptions
from repoplone.cli import app
from typer.testing import CliRunner

import json
import pytest


runner = CliRunner()


DIST_PACKUMENT = {
    "name": "@kitconcept/volto-intranet",
    "versions": {
        "1.0.0-beta.1": {
            "volto_version": "19.0.0",
            "dependencies": {
                "@kitconcept/volto-solr": "^2.0.0",
                "@kitconcept/volto-light-theme": "2.0.0",
            },
        },
    },
}


class _Resp:
    def json(self):
        return DIST_PACKUMENT


@pytest.mark.vcr
def test_deps_info(
    bust_path_cache,
    in_project_path: Path,
    in_package_name: str,
    idx: int,
    title: str,
    package_name: str,
):
    result = runner.invoke(app, ["deps", "info"])
    assert result.exit_code == 0
    messages = result.stdout.splitlines()
    assert "Base packages" in messages[0]
    assert title in messages[idx]
    assert package_name in messages[idx]


@pytest.mark.vcr
def test_deps_check(
    caplog,
    bust_path_cache,
    in_project_path,
    in_package_name,
    idx: int,
    component: str,
    package_name: str,
    current_version: str,
    latest_version: str,
):
    result = runner.invoke(app, ["deps", "check"])
    assert result.exit_code == 0
    messages = result.stdout.splitlines()
    assert "Base packages versions" in messages[0]
    assert component in messages[idx]
    assert package_name in messages[idx]
    assert current_version in messages[idx]
    assert latest_version in messages[idx]


@pytest.mark.vcr
def test_deps_upgrade(
    bust_path_cache,
    in_project_path,
    in_package_name,
    in_patch_sync,
    component,
    package_name,
    version,
    expected,
):
    result = runner.invoke(app, ["deps", "upgrade", component, version])
    assert result.exit_code == 0
    messages = result.stdout.splitlines()
    assert expected in messages


def test_deps_upgrade_frontend_distribution(
    bust_path_cache,
    monkeypatch,
    test_internal_project_from_distribution,
):
    """Upgrading a distribution-based frontend refreshes distribution.json."""
    from repoplone.commands import dependencies as deps_cmd
    from repoplone.utils.dependencies import distribution as dist_utils
    from repoplone.utils.dependencies import versions as v_utils

    root = test_internal_project_from_distribution
    # Skip the 'make frontend-install' step; avoid the network for the
    # latest-version lookup and the npm packument fetch (but exercise the real
    # sync_distribution logic).
    monkeypatch.setattr(deps_cmd, "_sync_dependencies", lambda *a, **k: None)
    monkeypatch.setattr(
        v_utils, "node_latest_package_version", lambda package: "1.0.0-beta.1"
    )
    monkeypatch.setattr(dist_utils, "get_remote_data", lambda url: _Resp())

    result = runner.invoke(app, ["deps", "upgrade", "frontend", "1.0.0-beta.1"])
    assert result.exit_code == 0, result.stdout

    dist_file = root / "frontend" / "distribution.json"
    assert dist_file.exists()
    data = json.loads(dist_file.read_text())
    assert data["version"] == "1.0.0-beta.1"
    assert data["volto_version"] == "19.0.0"
    assert data["dependencies"]["@kitconcept/volto-solr"] == "^2.0.0"

    mrs = json.loads((root / "frontend" / "mrs.developer.json").read_text())
    assert mrs["core"]["tag"] == "19.0.0"

    package_json = json.loads(
        (root / "frontend" / "packages" / "fake-project" / "package.json").read_text()
    )
    assert package_json["dependencies"]["@kitconcept/volto-intranet"] == "1.0.0-beta.1"


@pytest.mark.parametrize(
    "version,expected",
    [
        [
            "2.0.0b3",
            "Error: 2.0.0b3 is not a valid semantic version. "
            "Did you mean 2.0.0-beta.3?",
        ],
        [
            "19.0.0a6",
            "Error: 19.0.0a6 is not a valid semantic version. "
            "Did you mean 19.0.0-alpha.6?",
        ],
        ["banana", "Error: banana is not a valid semantic version."],
    ],
)
def test_deps_upgrade_frontend_invalid_version(
    bust_path_cache, test_internal_project_from_distribution, version, expected
):
    """An invalid frontend version fails with a message, not a traceback."""
    root = test_internal_project_from_distribution
    mrs_path = root / "frontend" / "mrs.developer.json"
    mrs_before = mrs_path.read_text()

    result = runner.invoke(app, ["deps", "upgrade", "frontend", version])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert expected in result.stdout.splitlines()
    assert mrs_path.read_text() == mrs_before


def test_deps_upgrade_value_error(
    bust_path_cache, monkeypatch, test_internal_project_from_distribution
):
    """A ValueError raised while upgrading is reported without a traceback."""
    from repoplone.commands import dependencies as deps_cmd

    def check(settings, component=None):
        return ("@kitconcept/volto-intranet", "1.0.0-alpha.17", "1.0.0-beta.1")

    def upgrade(settings, component, version):
        raise ValueError(f"{version} is not valid SemVer string")

    monkeypatch.setitem(deps_cmd.UPGRADE_FUNC, "node", (check, upgrade))

    result = runner.invoke(app, ["deps", "upgrade", "frontend", "1.0.0-beta.1"])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert (
        "- Failed to upgrade @kitconcept/volto-intranet (Frontend) to version "
        "1.0.0-beta.1: 1.0.0-beta.1 is not valid SemVer string"
    ) in result.stdout.splitlines()


def test_deps_stamp_volto_version(
    bust_path_cache, test_internal_project_from_distribution
):
    root = test_internal_project_from_distribution
    result = runner.invoke(app, ["deps", "stamp-volto-version"])
    assert result.exit_code == 0, result.stdout

    pkg = json.loads(
        (root / "frontend" / "packages" / "fake-project" / "package.json").read_text()
    )
    assert pkg["volto_version"] == "18.14.1"


def test_deps_timeout(
    bust_path_cache,
    bust_package_versions_cache,
    requests_timeout,
    test_public_project,
    monkeypatch,
):
    from repoplone.utils.dependencies import versions

    def unreachable():
        raise exceptions.RepoPloneExternalException("dist.plone.org unreachable")

    # Both sources are down: dist.plone.org and, as the fallback, PyPI.
    monkeypatch.setattr(versions, "plone_release_versions", unreachable)
    result = runner.invoke(app, ["deps", "check"])
    assert result.exit_code == 1
    exception = result.exception
    assert isinstance(exception, exceptions.RepoPloneExternalException)
    assert "Failed to fetch versions for package" in exception.message


def test_deps_upgrade_backend_branch_refused_for_plone(
    bust_path_cache, test_public_project, in_patch_sync, monkeypatch
):
    """A branch for Plone fails with a message and leaves the pyproject alone."""
    from repoplone.commands import dependencies as deps_cmd

    def check(settings, component=None):
        return ("Products.CMFPlone", "6.1.0", "6.2.0")

    monkeypatch.setitem(
        deps_cmd.UPGRADE_FUNC, "python", (check, deps_cmd._upgrade_backend)
    )
    pyproject = test_public_project / "backend" / "pyproject.toml"
    before = pyproject.read_text()

    result = runner.invoke(app, ["deps", "upgrade", "backend", "@main"])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    prefix = "- Failed to upgrade Products.CMFPlone (Backend) to version @main"
    assert any(
        line.startswith(prefix) and "not published as a branch" in line
        for line in result.stdout.splitlines()
    )
    assert pyproject.read_text() == before
