"""Cover ``repoplone settings migrate``.

The command rewrites a spec 1 ``repository.toml`` into spec 2 through tomlkit,
so the comments and formatting of a file people read survive the migration.
"""

from pathlib import Path
from repoplone.cli import app
from repoplone.settings import migrate
from typer.testing import CliRunner

import json
import pytest
import tomlkit


runner = CliRunner()


COMMENTED_SPEC1 = """# The repository this project releases.
[repository]
name = "fake-project"
changelog = "CHANGELOG.md"
version = "version.txt"
# A single compose file, written the deprecated way.
compose = "docker-compose.yml"
managed_by_uv = true

[backend]
path = "backend"

[backend.package]
name = "fake.project"  # the distribution package
path = "backend"
changelog = "backend/CHANGELOG.md"
towncrier_settings = "backend/pyproject.toml"
publish = false

[frontend]
path = "frontend"

[frontend.package]
name = "fake-project"
path = "frontend/packages/fake-project"
changelog = "frontend/packages/fake-project/CHANGELOG.md"
towncrier_settings = "frontend/packages/fake-project/towncrier.toml"
publish = false

# cookieplone wrote this and repoplone never reads it.
[cookieplone]
template = "monorepo_addon"
"""


@pytest.fixture
def spec1_file(tmp_path) -> Path:
    path = tmp_path / "repository.toml"
    path.write_text(COMMENTED_SPEC1)
    return path


@pytest.fixture
def migrated(spec1_file) -> str:
    text, _ = migrate.migrate_file(spec1_file)
    return text


@pytest.fixture
def migrated_data(migrated) -> dict:
    return tomlkit.parse(migrated).unwrap()


def test_spec_version_comes_first(migrated: str):
    assert migrated.startswith('spec_version = "2"')


def test_component_tables_are_gone(migrated_data: dict):
    assert "backend" not in migrated_data
    assert "frontend" not in migrated_data


def test_packages_become_an_array(migrated_data: dict):
    assert [entry["type"] for entry in migrated_data["package"]] == [
        "python-plone",
        "node-volto",
    ]
    assert [entry["name"] for entry in migrated_data["package"]] == [
        "fake.project",
        "fake-project",
    ]


def test_each_family_gets_one_primary(migrated_data: dict):
    assert all(entry["primary"] for entry in migrated_data["package"])


def test_deprecated_keys_are_dropped(migrated_data: dict):
    assert "managed_by_uv" not in migrated_data["repository"]


def test_compose_becomes_a_list(migrated_data: dict):
    assert migrated_data["repository"]["compose"] == ["docker-compose.yml"]


def test_unknown_tables_are_left_alone(migrated_data: dict):
    """cookieplone's table is none of repoplone's business."""
    assert migrated_data["cookieplone"]["template"] == "monorepo_addon"


def test_comments_survive(migrated: str):
    assert "# The repository this project releases." in migrated
    assert "# A single compose file, written the deprecated way." in migrated
    assert "# the distribution package" in migrated


def test_a_comment_trailing_a_removed_table_is_reported(spec1_file):
    """TOML nests such a comment inside the table being removed.

    tomlkit cannot place an unkeyed item at a chosen position, and appending
    it would put the comment below whatever it introduced. Reporting it lets
    the author put it back where they meant it.
    """
    _, notes = migrate.migrate_file(spec1_file)
    joined = "\n".join(notes)
    assert "Dropped a comment that followed [frontend]" in joined
    assert "# cookieplone wrote this" in joined


def test_result_matches_the_spec2_schema(migrated: str):
    migrate.validate_migrated(migrated)


def test_notes_report_every_change(spec1_file):
    _, notes = migrate.migrate_file(spec1_file)
    joined = "\n".join(notes)
    assert "managed_by_uv" in joined
    assert "compose" in joined
    assert "python-plone" in joined


def test_notes_report_the_changelog_heading_change(spec1_file):
    """Migrating is when section titles become package names, so say so."""
    _, notes = migrate.migrate_file(spec1_file)
    joined = "\n".join(notes)
    assert "Changelog sections" in joined
    assert 'Add `towncrier.section = "Backend"` to a package' in joined


def test_no_section_keys_are_written(migrated_data: dict):
    """Preserving the old headings would pin spec 1 behaviour into the file."""
    for entry in migrated_data["package"]:
        assert "section" not in entry
        assert "section" not in entry["towncrier"]


def test_towncrier_settings_become_a_table(migrated_data: dict):
    assert [entry["towncrier"] for entry in migrated_data["package"]] == [
        {"settings": "backend/pyproject.toml"},
        {"settings": "frontend/packages/fake-project/towncrier.toml"},
    ]
    for entry in migrated_data["package"]:
        assert "towncrier_settings" not in entry


def test_towncrier_keys_are_written_dotted(migrated: str):
    """Dotted keys keep the setting among the package's other keys."""
    assert 'towncrier.settings = "backend/pyproject.toml"' in migrated
    assert "[package.towncrier]" not in migrated
    assert "towncrier_settings" not in migrated


#: A spec 1 file for the towncrier rewrites, filled in per test.
TOWNCRIER_SPEC1 = """[repository]
name = "fake-project"
changelog = "CHANGELOG.md"
version = "version.txt"
{repository}
[backend.package]
name = "fake.project"
path = "backend"
changelog = "backend/CHANGELOG.md"
{package}
"""


def _migrate_text(tmp_path: Path, repository: str = "", package: str = ""):
    """Migrate a spec 1 file built from :data:`TOWNCRIER_SPEC1`.

    :param tmp_path: Directory to write the file to.
    :param repository: Lines inserted after the ``[repository]`` keys.
    :param package: Lines inserted inside ``[backend.package]``.
    :returns: The migrated text, its parsed data and the notes.
    """
    path = tmp_path / "repository.toml"
    path.write_text(TOWNCRIER_SPEC1.format(repository=repository, package=package))
    text, notes = migrate.migrate_file(path)
    migrate.validate_migrated(text)
    return text, tomlkit.parse(text).unwrap(), notes


@pytest.mark.parametrize(
    "package,expected",
    [
        [
            'towncrier_settings = "backend/pyproject.toml"\nsection = "Backend"',
            {"settings": "backend/pyproject.toml", "section": "Backend"},
        ],
        [
            'section = "Backend"\ntowncrier_settings = "backend/pyproject.toml"',
            {"section": "Backend", "settings": "backend/pyproject.toml"},
        ],
        ['section = "Backend"', {"section": "Backend"}],
        ['towncrier_settings = "backend/news.toml"', {"settings": "backend/news.toml"}],
    ],
    ids=["settings-then-section", "section-then-settings", "section", "settings"],
)
def test_package_towncrier_keys_move_into_the_table(
    tmp_path, package: str, expected: dict
):
    _, data, _ = _migrate_text(tmp_path, package=package)
    assert data["package"][0]["towncrier"] == expected
    assert list(data["package"][0]["towncrier"]) == list(expected)


@pytest.mark.parametrize("package", ["", 'towncrier_settings = ""', 'section = ""'])
def test_empty_or_missing_towncrier_keys_leave_the_default(tmp_path, package: str):
    """An empty spec 1 value meant "unset"; spec 2 then applies its default."""
    text, data, _ = _migrate_text(tmp_path, package=package)
    assert "towncrier" not in data["package"][0]
    assert "towncrier" not in text


def test_heading_note_skips_packages_that_keep_a_section(tmp_path):
    _, _, notes = _migrate_text(tmp_path, package='section = "Backend"')
    assert not any("Changelog sections" in note for note in notes)


def test_heading_note_lists_packages_without_a_section(tmp_path):
    _, _, notes = _migrate_text(
        tmp_path, package='towncrier_settings = "backend/pyproject.toml"'
    )
    assert any("Changelog sections will now be titled fake.project" in n for n in notes)


def test_repository_towncrier_with_settings_is_kept(tmp_path):
    repository = (
        '\n[repository.towncrier]\nsection = "Project"\nsettings = "towncrier.toml"\n'
    )
    _, data, notes = _migrate_text(tmp_path, repository=repository)
    assert data["repository"]["towncrier"] == {
        "section": "Project",
        "settings": "towncrier.toml",
    }
    assert not any("repository.towncrier" in note for note in notes)


@pytest.mark.parametrize("enabled", ["true", "false"])
def test_repository_towncrier_enabled_is_dropped(tmp_path, enabled: str):
    """Spec 1 never read enabled: naming a settings file was what turned it on."""
    repository = (
        "\n[repository.towncrier]\n"
        f'enabled = {enabled}\nsection = "Project"\nsettings = "towncrier.toml"\n'
    )
    _, data, notes = _migrate_text(tmp_path, repository=repository)
    assert data["repository"]["towncrier"] == {
        "section": "Project",
        "settings": "towncrier.toml",
    }
    assert "Removed repository.towncrier.enabled" in notes


@pytest.mark.parametrize(
    "table",
    [
        '[repository.towncrier]\nsection = "Project"\n',
        '[repository.towncrier]\nsection = "Project"\nsettings = ""\n',
        "[repository.towncrier]\nenabled = true\n",
        "[repository.towncrier]\n",
    ],
    ids=["no-settings", "empty-settings", "enabled-only", "empty"],
)
def test_repository_towncrier_that_was_off_is_removed(tmp_path, table: str):
    """Kept as is, spec 2 would turn on a section spec 1 had off."""
    _, data, notes = _migrate_text(tmp_path, repository=f"\n{table}")
    assert "towncrier" not in data["repository"]
    assert any("Removed [repository.towncrier]" in note for note in notes)


def test_repository_without_towncrier_is_left_alone(tmp_path):
    _, data, notes = _migrate_text(tmp_path)
    assert "towncrier" not in data["repository"]
    assert not any("repository.towncrier" in note for note in notes)


def test_migrated_file_loads_with_the_same_towncrier_sections(
    test_project_root_changelog, bust_path_cache
):
    """Same settings files before and after; only the headings may change."""
    from repoplone import settings

    before = settings.get_settings()
    path = test_project_root_changelog / "repository.toml"
    text, _ = migrate.migrate_file(path)
    path.write_text(text)
    after = settings.get_settings()
    assert after.spec_version == 2
    assert [(s.section_id, s.path) for s in after.towncrier.sections] == [
        (s.section_id, s.path) for s in before.towncrier.sections
    ]
    repository_before = before.towncrier.get("repository")
    repository_after = after.towncrier.get("repository")
    assert repository_before is not None and repository_after is not None
    assert repository_after.name == repository_before.name


def test_release_steps_are_renamed(tmp_path):
    path = tmp_path / "repository.toml"
    path.write_text(
        '[repository]\nname = "x"\n\n'
        "[repository.release]\n"
        'steps = ["changelog", "release_backend", "release_frontend", "bye"]\n\n'
        "[repository.release.registry.extra]\n"
        'function = "release_backend"\n'
    )
    text, notes = migrate.migrate_file(path)
    data = tomlkit.parse(text).unwrap()
    assert data["repository"]["release"]["steps"] == [
        "changelog",
        "release_python",
        "release_node",
        "bye",
    ]
    assert data["repository"]["release"]["registry"]["extra"]["function"] == (
        "release_python"
    )
    assert any("release_backend -> release_python" in note for note in notes)


def test_a_spec2_file_is_refused(tmp_path):
    path = tmp_path / "repository.toml"
    path.write_text('spec_version = "2"\n\n[repository]\nname = "x"\n')
    with pytest.raises(migrate.MigrationError, match="already declares"):
        migrate.migrate_file(path)


def test_a_missing_file_is_refused(tmp_path):
    with pytest.raises(migrate.MigrationError, match=r"No repository\.toml"):
        migrate.migrate_file(tmp_path / "nope.toml")


# --- Through the CLI ------------------------------------------------------


def test_cli_migrate(test_public_project, bust_path_cache):
    result = runner.invoke(app, ["settings", "migrate"])
    assert result.exit_code == 0
    assert "specification 2" in result.stdout
    text = (test_public_project / "repository.toml").read_text()
    assert text.startswith('spec_version = "2"')
    assert "[[package]]" in text

    # The migrated file is what repoplone reads next.
    from repoplone import settings as settings_utils

    settings_utils.get_cwd_path.cache_clear()
    result = settings_utils.get_settings()
    assert result.spec_version == 2
    assert [package.name for package in result.packages] == [
        "fake.distribution",
        "fake-distribution",
    ]


def test_cli_migrate_dry_run_writes_nothing(test_public_project, bust_path_cache):
    original = (test_public_project / "repository.toml").read_text()
    result = runner.invoke(app, ["settings", "migrate", "--dry-run"])
    assert result.exit_code == 0
    assert "was not modified" in result.stdout
    assert (test_public_project / "repository.toml").read_text() == original


def test_cli_migrate_dry_run_prints_the_table_headers(
    test_public_project, bust_path_cache
):
    """Rich would read [[package]] as markup and swallow it."""
    result = runner.invoke(app, ["settings", "migrate", "--dry-run"])
    assert "[[package]]" in result.stdout
    assert "[repository]" in result.stdout


def test_cli_migrate_refuses_a_spec2_project_with_nothing_to_migrate(
    test_multi_package_project, bust_path_cache
):
    """No ``publish`` key left: the file is spec 2 and there is no rewrite."""
    target = test_multi_package_project / "repository.toml"
    kept = list(target.read_text().splitlines(True))
    kept = [line for line in kept if not line.startswith("publish")]
    target.write_text("".join(kept))
    result = runner.invoke(app, ["settings", "migrate"])
    assert result.exit_code != 0
    assert "nothing to migrate" in result.stdout


def test_cli_migrate_rewrites_publish_as_a_publishing_table(
    test_multi_package_project, bust_path_cache
):
    """``publish = true`` becomes mode local, and ``publish = false`` mode none."""
    target = test_multi_package_project / "repository.toml"
    result = runner.invoke(app, ["settings", "migrate"])
    assert result.exit_code == 0, result.stdout
    data = tomlkit.parse(target.read_text()).unwrap()
    assert all("publish" not in entry for entry in data["package"])
    assert [entry["publishing"]["mode"] for entry in data["package"]] == [
        "local",
        "local",
        "local",
        "local",
    ]


def test_cli_dump_reports_the_new_keys(test_multi_package_project, bust_path_cache):
    result = runner.invoke(app, ["settings", "dump"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["spec_version"] == 2
    assert [package["name"] for package in data["packages"]] == [
        "acme.core",
        "acme.theme",
        "@acme/volto-core",
        "@acme/volto-theme",
    ]
    # The spec 1 keys are still there, holding each family's primary package.
    assert data["backend"]["name"] == "acme.core"
    assert data["frontend"]["name"] == "@acme/volto-core"
