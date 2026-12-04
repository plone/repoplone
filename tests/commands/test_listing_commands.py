"""Cover ``repoplone packages`` and ``repoplone components``.

Filters combine with AND, a repeated filter keeps any of its values, and the
entries follow the document order of ``repository.toml``.
"""

from repoplone.cli import app
from typer.testing import CliRunner

import json
import pytest
import shutil


runner = CliRunner()


@pytest.fixture
def project(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    """The multi-package project, with a publishing table on each package."""
    dst = tmp_path / "fake-multi-package"
    shutil.copytree(test_resources_dir / "fake-multi-package", dst)
    shutil.copy(
        test_resources_dir / "publishing" / "table.toml", dst / "repository.toml"
    )
    monkeypatch.chdir(dst)
    return dst


def _packages(*args: str) -> list[dict]:
    result = runner.invoke(app, ["packages", "--json", *args])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def _names(rows: list[dict]) -> list[str]:
    return [row["name"] for row in rows]


def test_packages_are_listed_in_document_order(project):
    assert _names(_packages()) == [
        "acme.core",
        "acme.theme",
        "@acme/volto-core",
        "@acme/volto-theme",
    ]


def test_each_package_carries_its_mode_and_index(project):
    rows = {row["name"]: row for row in _packages()}
    assert rows["acme.core"]["mode"] == "local"
    assert rows["acme.core"]["index"] == "https://test.pypi.org/legacy/"
    assert rows["acme.theme"]["mode"] == "trusted"


def test_each_package_carries_a_workspace_and_a_slug(project):
    rows = {row["name"]: row for row in _packages()}
    assert rows["@acme/volto-core"]["slug"] == "acme-volto-core"
    assert rows["acme.core"]["slug"] == "acme.core"
    assert rows["acme.core"]["workspace"] == {
        "name": "backend",
        "path": "backend",
        "type": "python-plone",
    }
    assert rows["@acme/volto-theme"]["workspace"]["name"] == "frontend"


def test_a_filter_keeps_the_packages_of_one_family(project):
    assert _names(_packages("--family", "node")) == [
        "@acme/volto-core",
        "@acme/volto-theme",
    ]


def test_filters_combine_with_and(project):
    assert _names(_packages("--family", "node", "--publishing", "none")) == [
        "@acme/volto-core",
    ]


def test_a_repeated_filter_keeps_any_of_its_values(project):
    assert _names(_packages("--publishing", "trusted", "--publishing", "local")) == [
        "acme.core",
        "acme.theme",
        "@acme/volto-theme",
    ]


def test_a_component_filter_keeps_the_packages_it_installs(project):
    assert _names(_packages("--component", "backend")) == ["acme.core", "acme.theme"]


def test_a_type_alias_matches_its_canonical_type(project):
    assert _names(_packages("--type", "backend")) == ["acme.core", "acme.theme"]


def test_an_unknown_publishing_mode_exits_with_one(project):
    result = runner.invoke(app, ["packages", "--publishing", "sometimes"])
    assert result.exit_code == 1
    assert "'sometimes' is not one of: local, trusted, none" in result.output


def test_packages_table_is_printed_without_json(project):
    result = runner.invoke(app, ["packages", "--family", "python"])
    assert result.exit_code == 0
    assert "acme.core" in result.output
    assert "@acme" not in result.output


def test_components_are_listed_with_their_packages(project):
    result = runner.invoke(app, ["components", "--json"])
    assert result.exit_code == 0, result.output
    rows = json.loads(result.stdout)
    assert [row["name"] for row in rows] == ["backend", "frontend"]
    assert rows[0]["packages"] == ["acme.core", "acme.theme"]


def test_a_component_type_filter(project):
    result = runner.invoke(app, ["components", "--type", "python-plone", "--json"])
    assert result.exit_code == 0, result.output
    assert [row["name"] for row in json.loads(result.stdout)] == ["backend"]
