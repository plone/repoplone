from pathlib import Path
from repoplone.utils import dependencies
from repoplone.utils.dependencies import constraints as const_utils
from repoplone.utils.dependencies import pyproject as pyproject_utils
from packaging.version import Version
from types import SimpleNamespace

import pytest
import tomlkit


#: Settings as the defaults give them: the fallback lists must never be written.
DEFAULT_SETTINGS = SimpleNamespace(
    backend=SimpleNamespace(
        python_versions=["3.10", "3.11", "3.12", "3.13"],
        plone_versions=["6.1", "6.2"],
    )
)


def _copy(source: Path, tmp_path: Path) -> Path:
    target = tmp_path / "pyproject.toml"
    target.write_text(source.read_text())
    return target


def _update(
    monkeypatch, pyproject: Path, package: str, version: str, upstream: list[str]
) -> None:
    """Run the backend update with the upstream constraints served from memory."""
    monkeypatch.setattr(const_utils, "pypi_package_versions", lambda name: [version])
    monkeypatch.setattr(
        const_utils, "get_base_constraints", lambda name, ver: list(upstream)
    )
    dependencies.update_backend_constraints(
        DEFAULT_SETTINGS, pyproject, package, version
    )


def _project(pyproject: Path) -> dict:
    return tomlkit.parse(pyproject.read_text())["project"]


def test_no_classifiers_are_added(get_resource_file, tmp_path, monkeypatch):
    """A project without classifiers stays without them: no defaults are written."""
    path = _copy(get_resource_file("pyproject/no_classifiers.toml"), tmp_path)
    _update(
        monkeypatch,
        path,
        "Products.CMFPlone",
        "6.1.4",
        ["Products.CMFPlone==6.1.4", "Zope==5.10"],
    )
    assert "classifiers" not in _project(path)


def test_python_versions_below_requires_python_are_dropped(
    get_resource_file, tmp_path, monkeypatch
):
    """Python classifiers below the requires-python floor go; the others stay."""
    path = _copy(get_resource_file("pyproject/classifiers_mismatch.toml"), tmp_path)
    _update(
        monkeypatch,
        path,
        "Products.CMFPlone",
        "6.1.4",
        ["Products.CMFPlone==6.1.4", "Zope==5.10"],
    )
    data = pyproject_utils.parse_pyproject(path)
    assert pyproject_utils.python_versions(data) == ["3.12", "3.13"]
    classifiers = list(_project(path)["classifiers"])
    assert "Development Status :: 4 - Beta" in classifiers
    assert "Framework :: Plone" in classifiers


def test_framework_plone_follows_the_pinned_version(
    get_resource_file, tmp_path, monkeypatch
):
    """Framework :: Plone is the pinned major.minor only, not 6.2 next to 6.1."""
    path = _copy(get_resource_file("pyproject/classifiers_mismatch.toml"), tmp_path)
    _update(
        monkeypatch,
        path,
        "Products.CMFPlone",
        "6.1.4",
        ["Products.CMFPlone==6.1.4", "Zope==5.10"],
    )
    assert pyproject_utils.plone_versions(pyproject_utils.parse_pyproject(path)) == [
        "6.1"
    ]


def test_framework_plone_resolved_from_a_distribution_constraints(
    get_resource_file, tmp_path, monkeypatch
):
    """A distribution's Plone version is the Products.CMFPlone pin upstream lists.

    The project pins Products.CMFPlone 6.1.0 itself, so the pin in the upstream
    list is not in the file yet: it is still read from the fetched constraints.
    """
    path = _copy(get_resource_file("pyproject/classifiers_mismatch.toml"), tmp_path)
    _update(
        monkeypatch,
        path,
        "kitconcept.intranet",
        "1.0.0",
        ["Products.CMFPlone==6.2.0", "kitconcept.voltolighttheme==6.0.0a21"],
    )
    assert pyproject_utils.plone_versions(pyproject_utils.parse_pyproject(path)) == [
        "6.2"
    ]


def test_framework_plone_kept_without_a_cmfplone_pin(
    get_resource_file, tmp_path, monkeypatch
):
    """Without a Products.CMFPlone pin upstream, the Plone classifiers stay."""
    path = _copy(get_resource_file("pyproject/classifiers_mismatch.toml"), tmp_path)
    _update(
        monkeypatch,
        path,
        "kitconcept.intranet",
        "1.0.0",
        ["Zope==5.10"],
    )
    assert pyproject_utils.plone_versions(pyproject_utils.parse_pyproject(path)) == [
        "6.1",
        "6.2",
    ]


@pytest.mark.parametrize(
    "constraints,expected",
    [
        (["# comment", "Products.CMFPlone==6.2.4", "Zope==5.10"], "6.2"),
        (["Zope==5.10"], None),
        (["Products.CMFPlone>=6.1"], None),
        (["Products.CMFPlone==6.1.*"], None),
    ],
)
def test_plone_version_from_constraints(constraints: list[str], expected):
    assert const_utils.plone_version_from_constraints(constraints) == expected


@pytest.mark.parametrize(
    "requires_python,expected",
    [
        (">=3.12", Version("3.12")),
        (">=3.12.4,<4", Version("3.12")),
        ("", None),
    ],
)
def test_python_floor(requires_python: str, expected):
    assert pyproject_utils.python_floor(requires_python) == expected
