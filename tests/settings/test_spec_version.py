from repoplone import settings
from repoplone.exceptions import RepoPloneException

import pytest


@pytest.mark.parametrize(
    "path,spec",
    [
        ["repository_toml/spec-version-2.toml", "2"],
        ["repository_toml/spec-version-int-2.toml", "2"],
        ["repository_toml/spec-version-3.toml", "3"],
    ],
)
def test_unsupported_spec_version_is_refused(repository_toml_factory, path, spec):
    root_path = repository_toml_factory(path)
    with pytest.raises(RepoPloneException) as exc:
        settings._get_raw_settings(root_path)
    assert f"uses specification {spec}, which needs repoplone 2" in exc.value.message
    assert "uvx --from" in exc.value.message


@pytest.mark.parametrize(
    "path",
    [
        "repository_toml/spec-version-1.toml",
        "repository_toml/spec-version-int-1.toml",
        "repository_toml/updated.toml",
    ],
)
def test_supported_spec_version_loads(repository_toml_factory, path):
    root_path = repository_toml_factory(path)
    raw_settings = settings._get_raw_settings(root_path)
    assert raw_settings.repository.name == "fake-project"
