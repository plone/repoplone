"""Cover the ``[package.publishing]`` table and its deprecated ``publish`` key.

A package is published by ``local`` (repoplone uploads it to its ``index``),
``trusted`` (a CI workflow publishes it; repoplone only reports the index) or
``none``. ``publish`` still reads as ``local`` (true) or ``none`` (false), and
setting both spellings does not load.
"""

from pathlib import Path
from repoplone import settings as settings_utils
from repoplone.exceptions import RepoPloneException
from repoplone.settings import migrate as migrate_utils
from repoplone.utils import settings as dump_utils

import pytest
import shutil
import tomlkit


def _project(test_resources_dir: Path, tmp_path: Path, monkeypatch, name: str) -> Path:
    """Copy the multi-package project, with a publishing variant as its file."""
    dst = tmp_path / "fake-multi-package"
    shutil.copytree(test_resources_dir / "fake-multi-package", dst)
    if name:
        shutil.copy(test_resources_dir / "publishing" / name, dst / "repository.toml")
    monkeypatch.chdir(dst)
    return dst


@pytest.fixture
def table_project(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    return _project(test_resources_dir, tmp_path, monkeypatch, "table.toml")


@pytest.fixture
def plain_project(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    return _project(test_resources_dir, tmp_path, monkeypatch, "")


def _by_name(settings) -> dict:
    return {package.name: package for package in settings.packages}


def test_table_sets_the_mode_and_index_of_each_package(table_project):
    packages = _by_name(settings_utils.get_settings())
    core = packages["acme.core"]
    assert core.publishing_mode == "local"
    assert core.publishing_index == "https://test.pypi.org/legacy/"
    assert core.publish is True
    theme = packages["acme.theme"]
    assert theme.publishing_mode == "trusted"
    assert theme.publish is False


def test_a_none_mode_is_never_published(table_project):
    packages = _by_name(settings_utils.get_settings())
    volto = packages["@acme/volto-core"]
    assert volto.publishing_mode == "none"
    assert volto.publishing_index == "https://registry.npmjs.org/"


def test_a_package_without_publishing_defaults_to_local_on_its_family_index(
    table_project,
):
    packages = _by_name(settings_utils.get_settings())
    theme = packages["@acme/volto-theme"]
    assert theme.publishing_mode == "local"
    assert theme.publishing_index == "https://registry.npmjs.org/"
    python = packages["acme.theme"]
    assert python.publishing_mode == "trusted"
    assert python.publishing_index == "https://upload.pypi.org/legacy/"


def test_publish_true_reads_as_local(plain_project):
    for package in settings_utils.get_settings().packages:
        assert package.publishing_mode == "local"
        assert package.publishing_index


def test_publish_false_reads_as_none(plain_project):
    target = plain_project / "repository.toml"
    text = target.read_text().replace("publish = true", "publish = false", 1)
    target.write_text(text)
    packages = _by_name(settings_utils.get_settings())
    assert packages["acme.core"].publishing_mode == "none"
    assert packages["acme.core"].publish is False


def test_publish_is_deprecated_but_still_loads(plain_project):
    with pytest.warns(UserWarning, match="publish is deprecated"):
        settings_utils.get_settings()


def test_setting_both_publish_and_publishing_is_a_load_error(
    test_resources_dir, tmp_path, monkeypatch, bust_path_cache
):
    _project(test_resources_dir, tmp_path, monkeypatch, "both.toml")
    with pytest.raises(RepoPloneException, match="sets both publish and publishing"):
        settings_utils.get_settings()


def test_an_unknown_mode_is_a_load_error(
    test_resources_dir, tmp_path, monkeypatch, bust_path_cache
):
    _project(test_resources_dir, tmp_path, monkeypatch, "bad_mode.toml")
    with pytest.raises(RepoPloneException, match="publishing mode 'sometimes'"):
        settings_utils.get_settings()


def test_an_index_that_is_not_a_url_is_a_load_error(
    test_resources_dir, tmp_path, monkeypatch, bust_path_cache
):
    _project(test_resources_dir, tmp_path, monkeypatch, "bad_index.toml")
    with pytest.raises(RepoPloneException, match="http or https URL"):
        settings_utils.get_settings()


def test_packages_summary_shows_mode_and_index(table_project):
    settings = settings_utils.get_settings()
    rows = {row["name"]: row for row in dump_utils.packages_summary(settings)}
    assert rows["acme.core"]["mode"] == "local"
    assert rows["acme.core"]["index"] == "https://test.pypi.org/legacy/"
    assert rows["acme.theme"]["mode"] == "trusted"


def test_packages_summary_has_no_publish_key(table_project):
    """``publish`` read false for a trusted package, which contradicted its mode."""
    settings = settings_utils.get_settings()
    rows = dump_utils.packages_summary(settings)
    assert rows, "population guard"
    assert all("publish" not in row for row in rows)


def test_migrate_rewrites_publish_false_as_none_with_a_trusted_note(plain_project):
    target = plain_project / "repository.toml"
    target.write_text(
        target.read_text().replace("publish = true", "publish = false", 1)
    )
    text, notes = migrate_utils.migrate_file(target)
    data = tomlkit.parse(text).unwrap()
    assert data["package"][0]["publishing"] == {"mode": "none"}
    assert "publish" not in data["package"][0]
    assert any('mode = "none"' in note and "trusted" in note for note in notes)


def test_migrate_rewrites_publish_true_as_local(plain_project):
    text, notes = migrate_utils.migrate_file(plain_project / "repository.toml")
    data = tomlkit.parse(text).unwrap()
    assert all(entry["publishing"] == {"mode": "local"} for entry in data["package"])
    assert len(notes) == len(data["package"])


@pytest.fixture
def commented_project(test_resources_dir, tmp_path, monkeypatch, bust_path_cache):
    return _project(test_resources_dir, tmp_path, monkeypatch, "commented.toml")


def test_migrate_moves_the_comment_above_publish_into_the_table(commented_project):
    text, _ = migrate_utils.migrate_file(commented_project / "repository.toml")
    lines = text.splitlines()
    header = lines.index("[package.publishing]")
    assert lines[header + 1] == "# Use trusted publishing for this package"
    assert lines[header + 2] == 'mode = "none"'
    assert text.count("# Use trusted publishing for this package") == 1


def test_migrate_keeps_a_blank_line_before_each_package(commented_project):
    text, _ = migrate_utils.migrate_file(commented_project / "repository.toml")
    lines = text.splitlines()
    headers = [index for index, line in enumerate(lines) if line == "[[package]]"]
    assert len(headers) == 4, "population guard"
    assert all(lines[index - 1] == "" for index in headers)


def test_migrate_keeps_the_other_keys_of_a_package(commented_project):
    text, _ = migrate_utils.migrate_file(commented_project / "repository.toml")
    data = tomlkit.parse(text).unwrap()
    core = data["package"][0]
    assert core["towncrier"] == {"settings": "backend/pyproject.toml"}
    assert core["publishing"] == {"mode": "none"}
    assert [entry["name"] for entry in data["package"]] == [
        "acme.core",
        "acme.theme",
        "@acme/volto-core",
        "@acme/volto-theme",
    ]


@pytest.mark.parametrize(
    "index, api",
    [
        ("https://upload.pypi.org/legacy/", "https://pypi.org/pypi"),
        ("https://pypi.org/legacy/", "https://pypi.org/pypi"),
        ("https://test.pypi.org/legacy/", "https://test.pypi.org/pypi"),
        ("https://devpi.example.com/root/pypi/", None),
    ],
)
def test_pypi_json_api_is_derived_only_for_pypi_hosts(index, api):
    from repoplone.utils.dependencies import versions

    assert versions.pypi_json_api(index) == api
