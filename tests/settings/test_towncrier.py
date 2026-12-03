"""Cover the ``towncrier`` table of a specification 2 ``repository.toml``.

The same table is accepted in ``[repository.towncrier]`` and in each
``[[package]]``, with different defaults. These tests pin the table's rules
(:mod:`repoplone.utils._towncrier`), how a loaded repository resolves it, and
that specification 1 files keep reading their flat keys.
"""

from pathlib import Path
from repoplone import settings
from repoplone.settings import spec
from repoplone.utils import _towncrier as towncrier

import pytest


@pytest.fixture
def project(test_multi_package_project, get_resource_file, bust_path_cache):
    """Return a callable putting a ``repository_toml`` fixture on a real tree.

    Loading a file reads each package's version from disk, so the fixture
    replaces the ``repository.toml`` of the multi-package project, whose
    ``backend``, ``volto-core`` and ``volto-theme`` packages the towncrier
    fixtures point at. ``backend`` ships a ``pyproject.toml`` and each node
    package a ``towncrier.toml``, which is what the default lookup finds.
    """
    root = test_multi_package_project

    def func(filename: str) -> Path:
        source = get_resource_file(f"repository_toml/{filename}")
        (root / "repository.toml").write_text(source.read_text())
        return root

    return func


@pytest.fixture
def load(project):
    """Return a callable loading the settings of a ``repository_toml`` fixture."""

    def func(filename: str):
        return settings._get_settings(project(filename))

    return func


def _touch(root: Path, *paths: str) -> None:
    """Create empty files below a project root.

    :param root: Project root.
    :param paths: File paths, relative to the root.
    """
    for relative in paths:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")


def _sections(result) -> dict[str, tuple[str, Path]]:
    """Return the towncrier sections of loaded settings, keyed by id.

    :param result: Loaded repository settings.
    :returns: ``{section_id: (heading, settings file)}``.
    """
    return {
        section.section_id: (section.name, section.path)
        for section in result.towncrier.sections
    }


# ---------------------------------------------------------------- table rules


@pytest.mark.parametrize(
    "raw",
    [
        {},
        {"settings": "towncrier.toml"},
        {"section": "Project"},
        {"settings": "news/towncrier.toml", "section": "Project"},
    ],
)
def test_table_errors_accepts_valid_tables(raw: dict):
    assert towncrier.table_errors(raw, "[repository]") == []


@pytest.mark.parametrize("raw", ["towncrier.toml", 1, True, ["settings"], None])
def test_table_errors_rejects_a_value_that_is_not_a_table(raw):
    errors = towncrier.table_errors(raw, "[repository]")
    assert len(errors) == 1
    assert "must be a table" in errors[0]


def test_table_errors_rejects_enabled_with_its_own_message():
    errors = towncrier.table_errors({"enabled": True}, "[repository]")
    assert len(errors) == 1
    assert "towncrier.enabled is not part of spec 2" in errors[0]
    assert "table being present turns it on" in errors[0]


@pytest.mark.parametrize("key", ["setting", "Settings", "sections", "path"])
def test_table_errors_rejects_unknown_keys(key: str):
    errors = towncrier.table_errors({key: "x"}, "[[package]] #1 (acme.core)")
    assert errors == [
        f"[[package]] #1 (acme.core) towncrier has an unknown key {key!r}. "
        "Use settings or section."
    ]


@pytest.mark.parametrize("key", towncrier.KEYS)
@pytest.mark.parametrize("value", ["", "   ", 0, False, ["a"], {"a": "b"}])
def test_table_errors_rejects_empty_or_non_string_values(key: str, value):
    errors = towncrier.table_errors({key: value}, "[repository]")
    assert errors == [
        f"[repository] towncrier.{key} must be a non-empty string, not {value!r}."
    ]


def test_table_errors_reports_every_problem():
    raw = {"enabled": False, "setings": "x", "section": ""}
    assert len(towncrier.table_errors(raw, "[repository]")) == 3


# ------------------------------------------------------- package defaults


@pytest.mark.parametrize(
    "existing,expected",
    [
        [("towncrier.toml",), "towncrier.toml"],
        [("pyproject.toml",), "pyproject.toml"],
        [("towncrier.toml", "pyproject.toml"), "towncrier.toml"],
        [(), "towncrier.toml"],
    ],
    ids=["towncrier-only", "pyproject-only", "both", "neither"],
)
def test_default_package_settings_follows_towncrier(
    tmp_path: Path, existing: tuple[str, ...], expected: str
):
    """towncrier.toml wins over pyproject.toml, as in towncrier itself."""
    _touch(tmp_path, *existing)
    assert towncrier.default_package_settings(tmp_path) == tmp_path / expected


@pytest.mark.parametrize("raw", [None, {}, {"section": "Backend"}])
def test_package_settings_defaults_without_a_settings_key(tmp_path: Path, raw):
    package_path = tmp_path / "backend"
    _touch(tmp_path, "backend/pyproject.toml")
    result = towncrier.package_settings(tmp_path, package_path, raw)
    assert result == package_path / "pyproject.toml"


def test_package_settings_is_relative_to_the_repository_root(tmp_path: Path):
    """Like every other path in the file, not relative to the package."""
    package_path = tmp_path / "backend"
    raw = {"settings": "backend/news.toml"}
    result = towncrier.package_settings(tmp_path, package_path, raw)
    assert result == (tmp_path / "backend" / "news.toml").resolve()


def test_package_settings_explicit_wins_over_existing_defaults(tmp_path: Path):
    package_path = tmp_path / "backend"
    _touch(tmp_path, "backend/towncrier.toml", "backend/pyproject.toml")
    raw = {"settings": "news.toml"}
    result = towncrier.package_settings(tmp_path, package_path, raw)
    assert result == (tmp_path / "news.toml").resolve()


@pytest.mark.parametrize(
    "raw,expected",
    [
        [None, ""],
        [{}, ""],
        [{"settings": "x.toml"}, ""],
        [{"section": "Backend"}, "Backend"],
    ],
)
def test_package_section(raw, expected: str):
    assert towncrier.package_section(raw) == expected


# --------------------------------------------------- repository defaults


def test_repository_section_absent_table(tmp_path: Path):
    assert towncrier.repository_section(tmp_path, None) is None


@pytest.mark.parametrize(
    "raw,settings_file,heading",
    [
        [{}, "towncrier.toml", "Project"],
        [{"settings": "news/towncrier.toml"}, "news/towncrier.toml", "Project"],
        [{"section": "Monorepo"}, "towncrier.toml", "Monorepo"],
        [
            {"settings": "news/towncrier.toml", "section": "Monorepo"},
            "news/towncrier.toml",
            "Monorepo",
        ],
    ],
    ids=["empty", "settings-only", "section-only", "both"],
)
def test_repository_section_defaults(
    tmp_path: Path, raw: dict, settings_file: str, heading: str
):
    result = towncrier.repository_section(tmp_path, raw)
    assert result == ((tmp_path / settings_file).resolve(), heading)


def test_repository_defaults_are_the_generated_values():
    """Every generated repository writes these two values today."""
    assert towncrier.REPOSITORY_SETTINGS == "towncrier.toml"
    assert towncrier.REPOSITORY_SECTION == "Project"


# ------------------------------------------------ loading a spec 2 file


def test_no_table_anywhere(project):
    """Each package finds its own settings; the repository has no section."""
    root = project("spec2_towncrier_defaults.toml")
    result = settings._get_settings(root)
    assert _sections(result) == {
        "python": ("acme.core", (root / "backend/pyproject.toml").resolve()),
        "node": (
            "@acme/volto-core",
            (root / "frontend/packages/volto-core/towncrier.toml").resolve(),
        ),
    }


def test_no_table_prefers_towncrier_toml(project):
    root = project("spec2_towncrier_defaults.toml")
    _touch(root, "backend/towncrier.toml")
    result = settings._get_settings(root)
    assert _sections(result)["python"][1] == (root / "backend/towncrier.toml").resolve()


def test_no_table_and_no_file_names_towncrier_toml(project):
    """The sanity check then reports the file the lookup expected."""
    root = project("spec2_towncrier_defaults.toml")
    (root / "frontend/packages/volto-core/towncrier.toml").unlink()
    result = settings._get_settings(root)
    node = result.packages_for("node")[0]
    expected = (root / "frontend/packages/volto-core/towncrier.toml").resolve()
    assert node.towncrier == expected
    assert not node.towncrier.exists()
    assert node.sanity() is False


def test_package_section_defaults_to_the_package_name(load):
    result = load("spec2_towncrier_defaults.toml")
    assert [package.section for package in result.packages] == ["", ""]
    assert [section.name for section in result.towncrier.sections] == [
        "acme.core",
        "@acme/volto-core",
    ]


def test_three_spellings_of_the_package_table(project):
    """Dotted keys, an inline table and a sub-table all read the same."""
    root = project("spec2_towncrier_package_forms.toml")
    result = settings._get_settings(root)
    assert _sections(result) == {
        "python": ("Dotted", (root / "backend/pyproject.toml").resolve()),
        "node": (
            "Inline",
            (root / "frontend/packages/volto-core/towncrier.toml").resolve(),
        ),
        "node:@acme/volto-theme": (
            "Sub-table",
            (root / "frontend/packages/volto-theme/towncrier.toml").resolve(),
        ),
    }


def test_package_section_only(project):
    root = project("spec2_towncrier_package_section_only.toml")
    result = settings._get_settings(root)
    assert _sections(result) == {
        "python": ("Backend", (root / "backend/pyproject.toml").resolve()),
    }


def test_package_settings_only(project):
    root = project("spec2_towncrier_package_settings_only.toml")
    result = settings._get_settings(root)
    assert _sections(result) == {
        "python": ("acme.core", (root / "backend/news.toml").resolve()),
    }


def test_existing_section_override_fixture(load):
    """The fixture that set headings with the flat key, now in the table."""
    result = load("spec2_section_override.toml")
    assert [section.name for section in result.towncrier.sections] == [
        "Backend",
        "Frontend",
    ]


@pytest.mark.parametrize(
    "filename,settings_file,heading",
    [
        ["spec2_towncrier_repository_defaults.toml", "towncrier.toml", "Project"],
        [
            "spec2_towncrier_repository_settings_only.toml",
            "news/towncrier.toml",
            "Project",
        ],
        [
            "spec2_towncrier_repository_section_only.toml",
            "towncrier.toml",
            "Monorepo",
        ],
    ],
)
def test_repository_table(project, filename, settings_file, heading):
    root = project(filename)
    result = settings._get_settings(root)
    repository = result.towncrier.get("repository")
    assert repository is not None
    assert repository.name == heading
    assert repository.path == (root / settings_file).resolve()


def test_repository_section_comes_last(load):
    result = load("spec2_towncrier_repository_defaults.toml")
    assert [section.section_id for section in result.towncrier.sections] == [
        "python",
        "repository",
    ]


@pytest.mark.parametrize(
    "filename",
    [
        "spec2_towncrier_defaults.toml",
        "spec2_towncrier_package_forms.toml",
        "spec2_towncrier_package_settings_only.toml",
    ],
)
def test_no_repository_table_means_no_repository_section(load, filename: str):
    result = load(filename)
    assert result.towncrier.get("repository") is None


# ------------------------------------------------ rejecting a spec 2 file


@pytest.mark.parametrize(
    "filename,message",
    [
        [
            "spec2_invalid_towncrier_flat_settings.toml",
            r"\[\[package\]\] #1 \(acme.core\) towncrier_settings is not part of "
            r"spec 2\. Write towncrier.settings = 'backend/pyproject.toml' instead\.",
        ],
        [
            "spec2_invalid_towncrier_flat_section.toml",
            r"\[\[package\]\] #1 \(acme.core\) section is not part of spec 2\. "
            r"Write towncrier.section = 'Backend' instead\.",
        ],
        [
            "spec2_invalid_towncrier_empty_settings.toml",
            r"towncrier.settings must be a non-empty string",
        ],
        [
            "spec2_invalid_towncrier_empty_section.toml",
            r"towncrier.section must be a non-empty string",
        ],
        [
            "spec2_invalid_towncrier_package_unknown_key.toml",
            r"\(acme.core\) towncrier has an unknown key 'setings'",
        ],
        [
            "spec2_invalid_towncrier_not_a_table.toml",
            r"\(acme.core\) towncrier must be a table",
        ],
        [
            "spec2_invalid_towncrier_repository_enabled.toml",
            r"\[repository\] towncrier.enabled is not part of spec 2",
        ],
        [
            "spec2_invalid_towncrier_repository_unknown_key.toml",
            r"\[repository\] towncrier has an unknown key 'setting'",
        ],
    ],
)
def test_invalid_table_is_rejected_on_load(load, filename: str, message: str):
    with pytest.raises(spec.RepositorySpecError, match=message):
        load(filename)


def test_rejection_names_the_file(load):
    with pytest.raises(spec.RepositorySpecError, match=r"^repository\.toml: "):
        load("spec2_invalid_towncrier_flat_settings.toml")


def test_package_label_without_a_name():
    assert spec._package_label({}, 2) == "[[package]] #3"
    assert spec._package_label({"name": "acme"}, 0) == "[[package]] #1 (acme)"


# ------------------------------------------------------------ spec 1 is unchanged


def test_spec1_reads_the_flat_keys(test_public_project, bust_path_cache):
    result = settings.get_settings()
    assert result.spec_version == 1
    assert _sections(result) == {
        "python": (
            "Backend",
            (test_public_project / "backend/pyproject.toml").resolve(),
        ),
        "node": (
            "Frontend",
            (
                test_public_project
                / "frontend/packages/fake-distribution/towncrier.toml"
            ).resolve(),
        ),
    }


def test_spec1_repository_section(test_project_root_changelog, bust_path_cache):
    result = settings.get_settings()
    assert result.spec_version == 1
    assert _sections(result)["repository"] == (
        "Project",
        (test_project_root_changelog / "towncrier.toml").resolve(),
    )


@pytest.mark.parametrize(
    "replacement,present",
    [
        ['settings = ""', False],
        ['settings = "towncrier.toml"\nenabled = false', True],
        ['settings = "towncrier.toml"\nenabled = true', True],
    ],
    ids=["empty-settings-is-off", "enabled-false-is-ignored", "enabled-true"],
)
def test_spec1_repository_section_depends_on_settings_only(
    test_project_root_changelog, bust_path_cache, replacement: str, present: bool
):
    """Spec 1 turns the section on by naming a file; enabled is never read."""
    path = test_project_root_changelog / "repository.toml"
    text = path.read_text()
    assert text.count('settings = "towncrier.toml"') == 1
    path.write_text(text.replace('settings = "towncrier.toml"', replacement))
    result = settings.get_settings()
    assert (result.towncrier.get("repository") is not None) is present
