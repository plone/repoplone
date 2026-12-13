from repoplone import _types as t
from repoplone.utils import settings as utils

import pytest


@pytest.fixture
def get_settings():
    def func() -> t.RepositorySettings:
        from repoplone import settings

        return settings.get_settings()

    return func


def test_internal_project_settings(
    bust_path_cache, test_internal_project, get_settings
):
    settings = get_settings()
    func = utils.settings_to_dict
    result = func(settings)
    assert isinstance(result, dict)
    assert result["name"] == "fake-project"
    assert result["container_images_prefix"] == "ghcr.io/organization/fake-project"
    assert result["version_format"] == "semver"


def test_internal_project_calver_settings(
    bust_path_cache, test_internal_project_calver, get_settings
):
    settings = get_settings()
    func = utils.settings_to_dict
    result = func(settings)
    assert isinstance(result, dict)
    assert result["name"] == "fake-project"
    assert result["container_images_prefix"] == ""
    assert result["version_format"] == "calver"


def test_internal_project_from_distribution_settings(
    bust_path_cache, test_internal_project_from_distribution, get_settings
):
    settings = get_settings()
    func = utils.settings_to_dict
    result = func(settings)
    assert isinstance(result, dict)
    assert result["name"] == "fake-project"
    assert result["container_images_prefix"] == "ghcr.io/organization/fake-project"
    assert result["version_format"] == "calver"


def test_addon_settings(bust_path_cache, test_addon, get_settings):
    settings = get_settings()
    func = utils.settings_to_dict
    result = func(settings)
    assert isinstance(result, dict)
    assert result["name"] == "fake-addon"
    assert result["container_images_prefix"] == "ghcr.io/organization/fake-addon"
    assert result["version_format"] == "semver"
    assert result["backend"]["base_package_version"] == "6.1.0"


def test_addon_settings_python_versions(bust_path_cache, test_addon, get_settings):
    settings = get_settings()
    func = utils.settings_to_dict
    result = func(settings)
    assert result["backend"]["python_version"] == "3.12"
    assert result["backend"]["python_versions"] == ["3.10", "3.11", "3.12"]
    assert result["backend"]["plone_versions"] == ["6.1"]


def test_apps_settings_dump_packages_without_derived_keys(
    bust_path_cache, test_apps_project, get_settings
):
    """With components, primary and base_package have no effect: not dumped."""
    settings = get_settings()
    result = utils.settings_to_dict(settings)
    assert result["packages"]
    for package in result["packages"]:
        assert "primary" not in package
        assert "base_package" not in package


def test_apps_settings_dump_lists_apps_of_each_package(
    bust_path_cache, test_apps_project, get_settings
):
    settings = get_settings()
    result = utils.settings_to_dict(settings)
    membership = {p["name"]: p["apps"] for p in result["packages"]}
    assert membership["acme.videos"] == ["backend"]
    assert membership["@acme/videos-core"] == ["volto", "aurora"]
    assert membership["@acme/aurora-videos"] == ["aurora"]
    # The deprecated name repeats the same value until repoplone 2.0.
    assert all(p["components"] == p["apps"] for p in result["packages"])
    assert result["components"] == result["apps"]
    assert [app["name"] for app in result["apps"]] == ["backend", "volto", "aurora"]
