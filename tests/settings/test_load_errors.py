"""Cover what loading settings reports as an error, and what defaults it fills in.

Each case here is a ``repository.toml`` that used to crash the loader with a
traceback, or to print the missing-file message. The command-line behaviour
for the same files is covered in ``tests/commands/test_cli_errors.py``.
"""

from repoplone import settings
from repoplone.exceptions import RepoPloneException
from repoplone.release.config import RepositoryConfigError
from repoplone.settings import spec

import pytest


@pytest.fixture
def load(repository_toml_factory, bust_path_cache):
    """Return a callable loading settings from a ``repository_toml`` fixture.

    The version and the changelog are written alongside the fixture, as in
    ``test_spec.py``, unless a test asks for them to be left out.
    """

    def func(filename: str, version: bool = True):
        path = repository_toml_factory(f"repository_toml/{filename}")
        if version:
            (path / "version.txt").write_text("1.0.0a0\n")
        (path / "CHANGELOG.md").write_text(
            "# Changelog\n\n<!-- towncrier release notes start -->\n"
        )
        return settings._get_settings(path)

    return func


def test_repository_without_name_is_a_spec_error(load):
    with pytest.raises(spec.RepositorySpecError, match=r"\[repository\] has no name"):
        load("spec2_invalid_missing_name.toml")


def test_repository_without_changelog_and_version_uses_defaults(load):
    result = load("spec2_repository_defaults.toml")
    assert result.name == "acme-site"
    assert result.version == "1.0.0a0"
    assert result.version_path == result.root_path / "version.txt"
    assert result.changelogs.root == result.root_path / "CHANGELOG.md"


def test_repository_without_version_file_is_an_error(load):
    with pytest.raises(RepoPloneException, match=r"version\.txt"):
        load("spec2_repository_defaults.toml", version=False)


def test_package_without_changelog_names_the_package(load):
    with pytest.raises(
        spec.RepositorySpecError,
        match=r"\[\[package\]\] #1 \(acme\.core\) needs a changelog",
    ):
        load("spec2_invalid_missing_changelog.toml")


def test_unreadable_package_version_names_the_package(
    repository_toml_factory, bust_path_cache, get_resource_file
):
    root = repository_toml_factory("repository_toml/spec2_unreadable_version.toml")
    (root / "version.txt").write_text("1.0.0a0\n")
    (root / "CHANGELOG.md").write_text("# Changelog\n")
    backend = root / "backend"
    backend.mkdir()
    (backend / "pyproject.toml").write_text(
        get_resource_file("pyproject/no_version.toml").read_text()
    )
    with pytest.raises(RepoPloneException) as exc:
        settings._get_settings(root)
    message = exc.value.message
    assert "acme.core" in message
    assert "backend" in message
    assert "Error getting backend version" in message


def test_invalid_release_steps_raise_a_repoplone_error(load):
    with pytest.raises(RepositoryConfigError, match="renamed") as exc:
        load("spec2_invalid_old_step_id.toml")
    assert isinstance(exc.value, RepoPloneException)
    assert isinstance(exc.value, ValueError)
