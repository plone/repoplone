from datetime import date
from repoplone.utils import _path
from repoplone.utils import versions

import pytest


TODAY = date.today().strftime("%Y%m%d")


@pytest.mark.parametrize(
    "python_version,expected",
    [
        ["1.0.0a0", "1.0.0-alpha.0"],
        ["1.0.0b1", "1.0.0-beta.1"],
        ["1.0.0rc1", "1.0.0-rc.1"],
        ["1.0.0", "1.0.0"],
        ["202503.1", "202503.1.0"],
        ["202512.1", "202512.1.0"],
        ["1.4.12.dev0", "1.4.12-dev.0"],
        ["1.4.12.dev3", "1.4.12-dev.3"],
        ["2.0.0b2.dev0", "2.0.0-beta.2.dev.0"],
    ],
)
def test_convert_python_node_version(python_version: str, expected: str):
    func = versions.convert_python_node_version
    result = func(python_version)
    assert result == expected


@pytest.mark.parametrize(
    "python_version,expected",
    [
        ["1.0.0-alpha.0", "1.0.0a0"],
        ["1.0.0-beta.1", "1.0.0b1"],
        ["1.0.0-rc.1", "1.0.0rc1"],
        ["1.0.0", "1.0.0"],
        ["202503.1.0", "202503.1.0"],
        ["202512.1.0", "202512.1.0"],
        ["1.4.12-dev.0", "1.4.12.dev0"],
        ["2.0.0-beta.2.dev.0", "2.0.0b2.dev0"],
    ],
)
def test_convert_node_version(python_version: str, expected: str):
    func = versions.convert_node_python_version
    result = func(python_version)
    assert result == expected


def test_repository_version(test_public_project, bust_path_cache, settings):
    func = versions.get_repository_version
    result = func(settings)
    assert result == "1.0.0a0"


def test_get_backend_version(test_public_project, bust_path_cache):
    backend_path = _path.get_cwd_path() / "backend"
    func = versions.get_backend_version
    result = func(backend_path)
    assert result == "1.0.0a0"


def test_get_frontend_version(test_public_project, bust_path_cache):
    package_path = _path.get_cwd_path() / "frontend" / "packages" / "fake-distribution"
    func = versions.get_frontend_version
    result = func(package_path)
    assert result == "1.0.0-alpha.0"


@pytest.mark.parametrize(
    "version,expected",
    [
        ["1.0.0a1", "1.0.0a1"],
        ["1.0.0b1", "1.0.0b1"],
        ["1.0.0rc1", "1.0.0rc1"],
        ["1.0.0", "1.0.0"],
    ],
)
def test_update_backend_version(
    test_public_project, bust_path_cache, version: str, expected: str
):
    backend_path = _path.get_cwd_path() / "backend"
    func = versions.update_backend_version
    result = func(backend_path, version)
    assert result == expected


@pytest.mark.parametrize(
    "desired_version,original_version,expected",
    [
        ["a", "1.0.0a0", "1.0.0a1"],
        ["b", "1.0.0a0", "1.0.0b0"],
        ["rc", "1.0.0a0", "1.0.0rc0"],
        ["major", "1.0.0a0", "2.0.0"],
        ["minor", "1.0.0a0", "1.1.0"],
        ["minor,a", "1.0.0a0", "1.1.0a0"],
        ["major,a", "1.0.0a0", "2.0.0a0"],
        ["1.0.0a1", "1.0.0a0", "1.0.0a1"],
        ["calver", f"{TODAY}.1", f"{TODAY}.2"],
        ["calver", "20250605.1", f"{TODAY}.1"],
    ],
)
def test_next_version(desired_version: str, original_version: str, expected: str):
    result = versions.next_version(desired_version, original_version)
    assert result == expected


@pytest.mark.parametrize(
    "desired_version,original_version",
    [
        ["1.0.0a1", "1.0.0a2"],
        ["1.0.0a1", "2.0.0"],
    ],
)
def test_next_version_raise_value_error(desired_version: str, original_version: str):
    with pytest.raises(ValueError) as exc:
        versions.next_version(desired_version, original_version)
    expected = (
        f"Version `{desired_version}` is not higher than "
        f"the original version `{original_version}`"
    )
    assert expected in str(exc)


@pytest.mark.parametrize(
    "title,name,version",
    [
        ["Backend", "kitconcept.intranet", "1.0.0a17"],
        ["Frontend", "@kitconcept/volto-intranet", "1.0.0-alpha.17"],
        ["Frontend", "@plone/volto", "18.14.1"],
    ],
)
def test_report_deps_versions(
    test_internal_project_from_distribution,
    bust_path_cache,
    title: str,
    name: str,
    version: str,
):
    from repoplone.settings import get_settings

    func = versions.report_deps_versions
    result = func(get_settings())
    raw_sections = result.get("sections", [])
    sections = [(i["title"], i["name"], i["version"]) for i in raw_sections]
    assert (title, name, version) in sections


@pytest.mark.parametrize(
    "current_version,idx,key,value",
    [
        ["1.0.0a17", 0, "a", "1.0.0a18"],
        ["1.0.0a17", 1, "b", "1.0.0b0"],
        ["1.0.0a17", 2, "release", "1.0.0"],
        ["1.0.0b1", 0, "b", "1.0.0b2"],
        ["1.0.0b1", 1, "rc", "1.0.0rc0"],
        ["1.0.0b1", 2, "release", "1.0.0"],
        ["1.0.0rc1", 0, "rc", "1.0.0rc2"],
        ["1.0.0rc1", 1, "release", "1.0.0"],
        ["1.0.0", 0, "micro", "1.0.1"],
        ["1.0.0", 1, "minor", "1.1.0"],
        ["1.0.0", 2, "major", "2.0.0"],
        ["1.0.0", 3, "minor,a", "1.1.0a0"],
        ["1.0.0", 4, "major,a", "2.0.0a0"],
        ["1.4.12.dev0", 0, "1.4.12", "1.4.12"],
        ["1.4.12.dev0", 1, "micro", "1.4.13"],
        ["2.0.0b2.dev0", 0, "2.0.0b2", "2.0.0b2"],
        ["2.0.0b2.dev0", 1, "b", "2.0.0b3"],
        ["2.0.0b2.dev0", 3, "release", "2.0.0"],
    ],
)
def test_suggested_next_versions(
    current_version: str,
    idx: int,
    key: str,
    value: str,
):
    func = versions.suggested_next_versions
    result = func(current_version)
    assert result[idx][key] == value


@pytest.mark.parametrize(
    "version,expected",
    [
        ["1.4.11", "1.4.12.dev0"],
        ["1.0.0.post1", "1.0.1.dev0"],
        ["1.0.0a3", "1.0.0a4.dev0"],
        ["2.0.0b1", "2.0.0b2.dev0"],
        ["1.0.0rc1", "1.0.0rc2.dev0"],
    ],
)
def test_development_version(version: str, expected: str):
    assert versions.development_version(version) == expected


@pytest.mark.parametrize(
    "version,expected",
    [
        ["1.4.12.dev0", True],
        ["2.0.0b2.dev1", True],
        ["1.4.12", False],
        ["20260101.1", False],
        ["not a version", False],
    ],
)
def test_is_dev_release(version: str, expected: bool):
    assert versions.is_dev_release(version) is expected
