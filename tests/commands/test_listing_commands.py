"""Cover ``repoplone packages`` and ``repoplone components``.

Filters combine with AND, a repeated filter keeps any of its values, and the
entries follow the document order of ``repository.toml``.
"""

from repoplone.cli import app
from typer.testing import CliRunner

import json
import pytest
import shutil
import tomlkit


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


@pytest.mark.parametrize("option", ["--app", "--component"])
def test_an_app_filter_keeps_the_packages_it_installs(project, option: str):
    """``--component`` is the deprecated name of ``--app``."""
    assert _names(_packages(option, "backend")) == ["acme.core", "acme.theme"]


def test_a_package_row_lists_its_apps(project):
    """``components`` repeats ``apps`` under its deprecated name until 2.0."""
    rows = _packages()
    assert rows, "population guard"
    assert rows[0]["apps"] == ["backend"]
    assert all(row["components"] == row["apps"] for row in rows)


def test_a_type_alias_matches_its_canonical_type(project):
    assert _names(_packages("--type", "backend")) == ["acme.core", "acme.theme"]


def test_an_unknown_publishing_mode_exits_with_one(project):
    result = runner.invoke(app, ["packages", "--publishing", "sometimes"])
    assert result.exit_code == 1
    assert "'sometimes' is not one of: local, trusted, none" in result.output


def _depend(project, package: str, *names: str, key: str = "dependencies"):
    """Make a fixture package depend on other packages of the repository.

    :param project: The project folder.
    :param package: Folder of the package, relative to the project.
    :param names: Packages it depends on.
    :param key: ``dependencies`` or ``peerDependencies`` for a Node package.
    """
    folder = project / package
    if (folder / "package.json").is_file():
        manifest = folder / "package.json"
        data = json.loads(manifest.read_text())
        data[key] = {**(data.get(key) or {}), **dict.fromkeys(names, "*")}
        manifest.write_text(json.dumps(data, indent=2) + "\n")
        return
    pyproject = folder / "pyproject.toml"
    document = tomlkit.parse(pyproject.read_text())
    document["project"]["dependencies"] = [f"{name}>=1.0" for name in names]
    pyproject.write_text(tomlkit.dumps(document))


def test_order_document_is_the_default(project):
    _depend(project, "frontend/packages/volto-core", "@acme/volto-theme")
    assert _names(_packages("--order", "document")) == _names(_packages())


def test_order_dependencies_publishes_a_dependency_first(project):
    _depend(project, "frontend/packages/volto-core", "@acme/volto-theme")
    _depend(project, "backend", "Acme_Theme")
    assert _names(_packages("--order", "dependencies")) == [
        "acme.theme",
        "acme.core",
        "@acme/volto-theme",
        "@acme/volto-core",
    ]


def test_order_dependencies_reads_peer_dependencies(project):
    _depend(
        project,
        "frontend/packages/volto-core",
        "@acme/volto-theme",
        key="peerDependencies",
    )
    assert _names(_packages("--order", "dependencies", "--family", "node")) == [
        "@acme/volto-theme",
        "@acme/volto-core",
    ]


def test_order_dependencies_keeps_document_order_without_dependencies(project):
    assert _names(_packages("--order", "dependencies")) == _names(_packages())


def test_order_dependencies_refuses_a_cycle(project):
    _depend(project, "frontend/packages/volto-core", "@acme/volto-theme")
    _depend(project, "frontend/packages/volto-theme", "@acme/volto-core")
    result = runner.invoke(app, ["packages", "--order", "dependencies"])
    assert result.exit_code == 1
    assert (
        "Error: These packages depend on each other in a cycle: "
        "@acme/volto-core -> @acme/volto-theme -> @acme/volto-core."
    ) in result.output


def test_an_unknown_order_exits_with_one(project):
    result = runner.invoke(app, ["packages", "--order", "alphabetical"])
    assert result.exit_code == 1
    assert "'alphabetical' is not one of: document, dependencies" in result.output


def test_packages_table_is_printed_without_json(project):
    result = runner.invoke(app, ["packages", "--family", "python"])
    assert result.exit_code == 0
    assert "acme.core" in result.output
    assert "@acme" not in result.output


@pytest.mark.parametrize("command", ["apps", "components"])
def test_apps_are_listed_with_their_packages(project, command: str):
    """``components`` is the deprecated name of the ``apps`` command."""
    result = runner.invoke(app, [command, "--json"])
    assert result.exit_code == 0, result.output
    rows = json.loads(result.stdout)
    assert [row["name"] for row in rows] == ["backend", "frontend"]
    assert rows[0]["packages"] == ["acme.core", "acme.theme"]


def test_an_app_type_filter(project):
    result = runner.invoke(app, ["apps", "--type", "python-plone", "--json"])
    assert result.exit_code == 0, result.output
    assert [row["name"] for row in json.loads(result.stdout)] == ["backend"]


@pytest.mark.parametrize("option", ["--app", "--component"])
def test_an_app_name_filter(project, option: str):
    result = runner.invoke(app, ["apps", option, "frontend", "--json"])
    assert result.exit_code == 0, result.output
    assert [row["name"] for row in json.loads(result.stdout)] == ["frontend"]


def test_the_deprecated_command_is_hidden(project):
    result = runner.invoke(app, ["--help"], env={"COLUMNS": "200"})
    assert result.exit_code == 0
    assert " apps " in result.stdout
    assert " components " not in result.stdout
