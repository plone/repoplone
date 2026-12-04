from pathlib import Path
from repoplone.cli import app
from typer.testing import CliRunner

import pytest
import shutil
import tomlkit
import warnings


runner = CliRunner()

NO_FILE_MESSAGE = "Did not find a repository.toml file."


@pytest.fixture
def copy_project(tmp_path, monkeypatch):
    """Return a callable copying a fixture folder, and entering the copy.

    The copy is named after the folder it is given, which is also the name the
    repository takes from it.
    """

    def func(src: Path, name: str | None = None) -> Path:
        dst = tmp_path / (name or src.name)
        shutil.copytree(src, dst)
        monkeypatch.chdir(dst)
        return dst

    return func


@pytest.fixture
def without_repository_toml(copy_project, test_resources_dir):
    """Return a callable copying a project that has no repository.toml yet."""

    def func(name: str) -> Path:
        dst = copy_project(test_resources_dir / name)
        (dst / "repository.toml").unlink(missing_ok=True)
        return dst

    return func


def _packages(text: str) -> list[dict]:
    return tomlkit.parse(text).unwrap()["package"]


def test_init_writes_the_cookieplone_layout(
    without_repository_toml, test_resources_dir
):
    dst = without_repository_toml("fake-project")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, result.output
    assert NO_FILE_MESSAGE not in result.output
    assert "Note:" not in result.output
    written = (dst / "repository.toml").read_text()
    expected = test_resources_dir / "settings-init/expected/fake-project.toml"
    assert written == expected.read_text()
    assert len(_packages(written)) == 2


def test_init_writes_a_single_python_package_at_the_root(
    without_repository_toml, test_resources_dir
):
    dst = without_repository_toml("settings-init/single-python")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, result.output
    data = tomlkit.parse((dst / "repository.toml").read_text()).unwrap()
    assert data["repository"] == {
        "name": "single-python",
        "changelog": "CHANGELOG.md",
        "version": "version.txt",
    }
    assert data["package"] == [
        {
            "type": "python",
            "name": "acme.tool",
            "path": ".",
            "changelog": "CHANGELOG.md",
            "publishing": {"mode": "none"},
        }
    ]
    assert "repository.towncrier" not in data


def test_init_notes_the_version_file_that_is_missing(
    without_repository_toml,
):
    dst = without_repository_toml("settings-init/single-python")
    (dst / "version.txt").unlink()
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, result.output
    assert 'version = "version.txt"' in (dst / "repository.toml").read_text()
    assert "Note: Create version.txt" in result.output


def test_init_writes_the_towncrier_table_when_the_root_has_a_towncrier_file(
    without_repository_toml,
):
    dst = without_repository_toml("fake-project-from-distribution")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, result.output
    data = tomlkit.parse((dst / "repository.toml").read_text()).unwrap()
    assert data["repository"]["towncrier"] == {"settings": "towncrier.toml"}
    assert len(data["package"]) >= 1


def test_init_skips_folders_that_hold_no_package_of_their_own(
    without_repository_toml,
):
    dst = without_repository_toml("settings-init/skipped")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, result.output
    packages = _packages((dst / "repository.toml").read_text())
    assert [(p["type"], p["name"], p["path"]) for p in packages] == [
        ("python-plone", "acme.site", "backend"),
        ("node-volto", "volto-acme", "frontend/packages/volto-acme"),
    ]


def test_init_refuses_to_overwrite_an_existing_file(copy_project, test_resources_dir):
    dst = copy_project(test_resources_dir / "fake-project")
    before = (dst / "repository.toml").read_text()
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 1
    assert "already exists" in result.output
    assert (dst / "repository.toml").read_text() == before


def test_init_dry_run_prints_the_file_and_writes_nothing(
    without_repository_toml,
):
    dst = without_repository_toml("settings-init/single-python")
    result = runner.invoke(app, ["settings", "init", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert 'spec_version = "2"' in result.output
    assert 'name = "acme.tool"' in result.output
    assert "Dry run" in result.output
    assert not (dst / "repository.toml").exists()


def test_init_refuses_a_folder_holding_two_manifests(
    without_repository_toml,
):
    dst = without_repository_toml("settings-init/same-folder")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 1
    assert "holds both a Python and a Node package" in result.output
    assert not (dst / "repository.toml").exists()


@pytest.mark.parametrize(
    "fixture",
    ["fake-project", "settings-init/single-python"],
)
def test_init_output_passes_sanity_check_without_warnings(
    without_repository_toml, bust_path_cache, fixture
):
    dst = without_repository_toml(fixture)
    assert runner.invoke(app, ["settings", "init"]).exit_code == 0
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = runner.invoke(app, ["settings", "sanity-check"])
    assert result.exit_code == 0, result.output
    assert "Settings OK" in result.output
    user_warnings = [w for w in caught if issubclass(w.category, UserWarning)]
    assert user_warnings == []
    assert (dst / "repository.toml").is_file()
