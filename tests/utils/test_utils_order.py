"""Cover ``utils._order``: the dependency order of a repository's packages."""

from pathlib import Path
from repoplone import _types as t
from repoplone.utils import _order as order_utils

import json
import pytest


def _node(root: Path, name: str, **keys: list[str]) -> t.Package:
    """Return a Node package whose ``package.json`` declares ``keys``.

    :param root: Folder to create the package in.
    :param name: Package name.
    :param keys: ``dependencies`` or ``peerDependencies`` names.
    :returns: The package.
    """
    path = root / name.replace("/", "-").lstrip("@")
    path.mkdir(parents=True)
    data: dict = {"name": name}
    for key, names in keys.items():
        data[key] = dict.fromkeys(names, "*")
    (path / "package.json").write_text(json.dumps(data))
    return _package(name, path, "node-volto")


def _python(root: Path, name: str, *requirements: str) -> t.Package:
    """Return a Python package whose ``pyproject.toml`` lists ``requirements``.

    :param root: Folder to create the package in.
    :param name: Package name.
    :param requirements: Requirement strings of ``project.dependencies``.
    :returns: The package.
    """
    path = root / name
    path.mkdir(parents=True)
    listed = ", ".join(json.dumps(item) for item in requirements)
    (path / "pyproject.toml").write_text(
        f'[project]\nname = "{name}"\ndependencies = [{listed}]\n'
    )
    return _package(name, path, "python-plone")


def _package(name: str, path: Path, package_type: str) -> t.Package:
    return t.Package(
        enabled=True,
        name=name,
        path=path,
        changelog=path / "CHANGELOG.md",
        towncrier=path / "towncrier.toml",
        base_package="",
        code_path=path,
        type=package_type,
    )


def _names(packages: list[t.Package]) -> list[str]:
    return [package.name for package in packages]


def test_a_chain_is_published_from_its_end(tmp_path):
    packages = [
        _node(tmp_path, "a", dependencies=["b"]),
        _node(tmp_path, "b", peerDependencies=["c"]),
        _node(tmp_path, "c"),
    ]
    assert _names(order_utils.dependency_order(packages)) == ["c", "b", "a"]


def test_unrelated_packages_keep_document_order(tmp_path):
    packages = [
        _node(tmp_path, "z"),
        _node(tmp_path, "a", dependencies=["m"]),
        _node(tmp_path, "y"),
        _node(tmp_path, "m"),
    ]
    assert _names(order_utils.dependency_order(packages)) == ["z", "y", "m", "a"]


def test_dependencies_outside_the_repository_are_ignored(tmp_path):
    packages = [
        _node(tmp_path, "a", dependencies=["@plone/volto", "react"]),
        _node(tmp_path, "b"),
    ]
    assert _names(order_utils.dependency_order(packages)) == ["a", "b"]


def test_python_names_are_normalized(tmp_path):
    packages = [
        _python(tmp_path, "acme.core", "Acme_Theme[extra]>=1.0; python_version>'3'"),
        _python(tmp_path, "acme.theme"),
    ]
    assert _names(order_utils.dependency_order(packages)) == [
        "acme.theme",
        "acme.core",
    ]


def test_an_invalid_requirement_is_skipped(tmp_path):
    packages = [
        _python(tmp_path, "acme.core", "not a requirement !!", "acme.theme"),
        _python(tmp_path, "acme.theme"),
    ]
    assert _names(order_utils.dependency_order(packages)) == [
        "acme.theme",
        "acme.core",
    ]


def test_families_do_not_depend_on_each_other(tmp_path):
    """A Node package named like a Python one is a different package."""
    packages = [
        _python(tmp_path / "py", "shared", "other"),
        _node(tmp_path / "node", "other"),
    ]
    assert _names(order_utils.dependency_order(packages)) == ["shared", "other"]


def test_a_package_without_a_manifest_has_no_dependencies(tmp_path):
    path = tmp_path / "empty"
    path.mkdir()
    packages = [_package("empty", path, "node-volto"), _node(tmp_path, "b")]
    assert _names(order_utils.dependency_order(packages)) == ["empty", "b"]


def test_a_self_dependency_is_not_a_cycle(tmp_path):
    packages = [_node(tmp_path, "a", dependencies=["a"])]
    assert _names(order_utils.dependency_order(packages)) == ["a"]


def test_a_cycle_names_its_packages(tmp_path):
    packages = [
        _node(tmp_path, "free"),
        _node(tmp_path, "a", dependencies=["b"]),
        _node(tmp_path, "b", dependencies=["c"]),
        _node(tmp_path, "c", dependencies=["a"]),
        _node(tmp_path, "waits", dependencies=["a"]),
    ]
    with pytest.raises(order_utils.DependencyCycleError) as exc:
        order_utils.dependency_order(packages)
    assert exc.value.names == ["a", "b", "c", "a"]
    assert exc.value.message == (
        "These packages depend on each other in a cycle: a -> b -> c -> a."
    )
