"""Cover apps: the places a repository's packages are developed in.

A file declares them with ``[[app]]`` tables (explicit mode); without them,
repoplone derives a ``backend`` and a ``frontend`` app from the primary
package of each family (implicit mode), as it always did. ``[[component]]``
and ``components``, the deprecated names, are read the same way until 2.x.
"""

from pathlib import Path
from repoplone import _types as t
from repoplone import settings
from repoplone.settings import migrate as migrate_utils
from repoplone.settings import spec
from repoplone.utils import _apps as apps_utils

import pytest
import tomlkit
import warnings


@pytest.fixture
def load(repository_toml_factory, bust_path_cache):
    """Return a callable loading a ``repository_toml`` fixture on its own.

    Only for files rejected while the tables are checked, which happens
    before any package path is read.
    """

    def func(filename: str):
        path = repository_toml_factory(f"repository_toml/{filename}")
        (path / "version.txt").write_text("1.0.0\n")
        (path / "CHANGELOG.md").write_text("# Changelog\n")
        return settings._get_settings(path)

    return func


@pytest.fixture
def apps_settings(test_apps_project, bust_path_cache):
    return settings.get_settings()


def _by_name(result) -> dict[str, t.App]:
    return {app.name: app for app in result.apps}


# ------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "filename,message",
    [
        ["spec2_invalid_component_unknown_key.toml", r"unknown key 'base_pakage'"],
        [
            "spec2_invalid_component_bad_name.toml",
            r"name 'Volto App' must be lowercase",
        ],
        ["spec2_invalid_component_missing_path.toml", r"needs a path"],
        [
            "spec2_invalid_component_unknown_type.toml",
            r"\[\[app\]\] #1 has an unknown type 'node-react'",
        ],
        [
            "spec2_invalid_component_base_package_on_generic.toml",
            r"a node app builds on no ecosystem",
        ],
        [
            "spec2_invalid_component_version_file_on_node.toml",
            r"base_package_version_file only applies to python apps",
        ],
        [
            "spec2_invalid_component_not_an_array.toml",
            r"component must be an array of tables",
        ],
        [
            "spec2_invalid_component_empty_list.toml",
            r"apps must be a non-empty list",
        ],
        [
            "spec2_components_reject_duplicate_name.toml",
            r"app 'volto' is declared more than once",
        ],
        [
            "spec2_components_reject_duplicate_path.toml",
            r"more than one app declares the path 'volto'",
        ],
        [
            "spec2_components_reject_undeclared.toml",
            r"lists the app 'vlto', which is not declared\. Declared: 'volto'",
        ],
        [
            "spec2_components_reject_family_mismatch.toml",
            r"is a python package, so it cannot be part of the node app",
        ],
        [
            "spec2_components_reject_changelog_package.toml",
            r"changelog_package '@acme/other' must name a package",
        ],
        [
            "spec2_components_reject_without_tables.toml",
            r"lists apps, but the file declares no \[\[app\]\] tables",
        ],
    ],
)
def test_invalid_apps_are_rejected(load, filename: str, message: str):
    with pytest.raises(spec.RepositorySpecError, match=message):
        load(filename)


def test_app_tables_need_spec_2():
    raw = {"component": [{"name": "volto"}]}
    with pytest.raises(spec.RepositorySpecError, match='requires spec_version = "2"'):
        spec.app_tables(raw, 1)  # type: ignore[arg-type]


def test_app_tables_absent():
    assert spec.app_tables({}, 2) == []  # type: ignore[arg-type]


@pytest.mark.parametrize("key", ["app", "component"])
def test_app_tables_read_both_names(key: str):
    """``[[component]]`` is read as ``[[app]]`` until repoplone 2.x."""
    raw = {key: [{"name": "volto"}]}
    assert spec.app_tables(raw, 2) == [{"name": "volto"}]  # type: ignore[arg-type]


def test_app_tables_reject_both_names():
    raw = {"app": [{"name": "volto"}], "component": [{"name": "aurora"}]}
    with pytest.raises(spec.RepositorySpecError, match="sets both"):
        spec.app_tables(raw, 2)  # type: ignore[arg-type]


def test_app_tables_name_the_array_the_file_uses():
    raw = {"component": {"name": "volto"}}
    with pytest.raises(spec.RepositorySpecError, match=r"Write \[\[component\]\]"):
        spec.app_tables(raw, 2)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "table,expected",
    [
        [{"name": "a", "apps": ["volto"]}, ["volto"]],
        [{"name": "a", "components": ["volto"]}, ["volto"]],
        [{"name": "a"}, None],
    ],
)
def test_package_app_names(table: dict, expected):
    assert spec.package_app_names(table, 0) == expected


def test_package_app_names_reject_both_names():
    table = {"name": "a", "apps": ["volto"], "components": ["volto"]}
    with pytest.raises(spec.RepositorySpecError, match=r"\(a\) sets both apps"):
        spec.package_app_names(table, 0)


@pytest.mark.parametrize("name", ["backend", "volto", "aurora-2", "app.v2", "my_app"])
def test_app_names_accepted(name: str):
    assert spec.APP_NAME.match(name)


@pytest.mark.parametrize("name", ["Volto", "volto app", "-volto", "", "vol/to"])
def test_app_names_rejected(name: str):
    assert not spec.APP_NAME.match(name)


def test_app_warnings():
    tables = [
        {"name": "a", "primary": True},
        {"name": "b", "base_package": "@plone/volto"},
        {"name": "c"},
    ]
    warnings_ = spec.app_warnings(tables)
    assert len(warnings_) == 2
    assert "(a) sets primary, which has no effect" in warnings_[0]
    assert "(b) sets base_package, which has no effect" in warnings_[1]


# -------------------------------------------------------- explicit mode


def test_explicit_apps(apps_settings):
    result = apps_settings
    root = result.root_path
    assert result.explicit_apps is True
    apps = _by_name(result)
    assert list(apps) == ["backend", "volto", "aurora"]
    backend, volto, aurora = apps.values()
    assert (backend.type, backend.path) == ("python-plone", root / "backend")
    assert (volto.type, volto.path) == ("node-volto", root / "volto")
    assert (aurora.type, aurora.path) == ("node-aurora", root / "aurora")
    assert not any(app.implicit for app in apps.values())


def test_explicit_base_packages(apps_settings):
    apps = _by_name(apps_settings)
    assert apps["backend"].base_package == "Products.CMFPlone"
    assert apps["volto"].base_package == "@plone/volto"
    assert apps["aurora"].base_package == "@plone/aurora"


def test_explicit_versions(apps_settings):
    """Each app reads its own pin: version.txt, mrs.developer.json, pnpm."""
    apps = _by_name(apps_settings)
    assert apps["backend"].base_package_version == "6.2.3"
    assert apps["volto"].base_package_version == "19.0.0-alpha.6"
    assert apps["volto"].volto_version == "19.0.0-alpha.6"
    assert apps["aurora"].base_package_version == "1.0.0-alpha.30"
    assert apps["aurora"].volto_version == ""


def test_explicit_package_membership(apps_settings):
    apps = _by_name(apps_settings)
    assert apps["backend"].packages == ["acme.videos"]
    assert apps["volto"].packages == ["@acme/volto-videos", "@acme/videos-core"]
    assert apps["aurora"].packages == [
        "@acme/aurora-videos",
        "@acme/videos-core",
    ]
    assert [c.name for c in apps_settings.apps_of("@acme/videos-core")] == [
        "volto",
        "aurora",
    ]


def test_explicit_changelog_packages(apps_settings):
    apps = _by_name(apps_settings)
    assert apps["backend"].changelog_package == ""
    assert apps["volto"].changelog_package == "@acme/volto-videos"
    assert apps["aurora"].changelog_package == "@acme/aurora-videos"


def test_explicit_image_names(apps_settings):
    apps = _by_name(apps_settings)
    prefix = "ghcr.io/organization/fake-components"
    assert [c.image_name for c in apps.values()] == [
        f"{prefix}-backend",
        f"{prefix}-volto",
        f"{prefix}-aurora",
    ]


def test_explicit_watch_paths(apps_settings):
    """A change to the shared package triggers both frontend apps."""
    apps = _by_name(apps_settings)
    assert apps["backend"].watch_paths == [
        "backend/**",
        "packages/acme-videos/**",
    ]
    assert apps["volto"].watch_paths == [
        "volto/**",
        "packages/volto-videos/**",
        "packages/videos-core/**",
    ]
    assert apps["aurora"].watch_paths == [
        "aurora/**",
        "packages/aurora-videos/**",
        "packages/videos-core/**",
    ]


def test_explicit_python_app_files(apps_settings):
    backend = _by_name(apps_settings)["backend"]
    root = apps_settings.root_path
    assert backend.pyproject == root / "backend" / "pyproject.toml"
    assert backend.base_package_version_file == root / "backend" / "version.txt"
    assert backend.managed_by_uv is True


def test_explicit_packages_read_no_base_version(apps_settings):
    """The component owns the base package; packages do not read it."""
    for package in apps_settings.packages:
        assert package.base_package_version == ""


def test_explicit_mode_primary_is_the_first_of_each_family(apps_settings):
    primaries = [p.name for p in apps_settings.packages if p.primary]
    assert primaries == ["acme.videos", "@acme/volto-videos"]


def test_backend_alias(apps_settings):
    """Today's CI reads .backend.base_package_version: it keeps working."""
    backend = apps_settings.backend
    assert isinstance(backend, t.BackendPackage)
    assert backend.name == "acme.videos"
    assert backend.base_package == "Products.CMFPlone"
    assert backend.base_package_version == "6.2.3"
    assert backend.managed_by_uv is True


def test_frontend_alias(apps_settings):
    """Today's CI reads .frontend.volto_version: it keeps working."""
    frontend = apps_settings.frontend
    assert isinstance(frontend, t.FrontendPackage)
    assert frontend.name == "@acme/volto-videos"
    assert frontend.base_package == "@plone/volto"
    assert frontend.base_package_version == "19.0.0-alpha.6"
    assert frontend.volto_version == "19.0.0-alpha.6"


def test_explicit_sanity(apps_settings):
    assert apps_settings.sanity() is True


def test_explicit_sanity_reports_a_missing_app_path(test_apps_project):
    import shutil

    shutil.rmtree(test_apps_project / "aurora")
    result = settings._get_settings(test_apps_project)
    assert _by_name(result)["aurora"].sanity() is False
    assert result.sanity() is False


def test_app_lookup_ignores_case(apps_settings):
    assert apps_settings.app("VOLTO").name == "volto"
    assert apps_settings.app("nope") is None


def test_apps_for_family(apps_settings):
    assert [c.name for c in apps_settings.apps_for(t.FAMILY_NODE)] == [
        "volto",
        "aurora",
    ]


def test_explicit_mode_warns_about_package_keys(test_apps_project):
    path = test_apps_project / "repository.toml"
    text = path.read_text()
    anchor = 'name = "@acme/volto-videos"\n'
    assert text.count(anchor) == 1
    path.write_text(text.replace(anchor, anchor + "primary = true\n"))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        settings._get_settings(test_apps_project)
    messages = [str(warning.message) for warning in caught]
    assert any("sets primary, which has no effect" in m for m in messages)


def _load_with_warnings(path: Path) -> tuple[t.RepositorySettings, list[str]]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = settings._get_settings(path)
    return result, [str(warning.message) for warning in caught]


def _app_view(result: t.RepositorySettings) -> list[tuple]:
    return [
        (app.name, app.type, app.path, app.base_package, app.packages)
        for app in result.apps
    ]


def test_deprecated_names_warn(test_apps_project, bust_path_cache):
    """The fixture still uses ``[[component]]`` and ``components``."""
    _, messages = _load_with_warnings(test_apps_project)
    assert any(m.startswith("[[component]] is deprecated") for m in messages)
    renamed = [m for m in messages if "components is deprecated" in m]
    assert len(renamed) == 4
    assert renamed[0].startswith("[[package]] #1 (acme.videos)")


def test_new_names_read_like_the_deprecated_ones(test_apps_project, bust_path_cache):
    before, _ = _load_with_warnings(test_apps_project)
    path = test_apps_project / "repository.toml"
    text = path.read_text()
    assert text.count("[[component]]\n") == 3
    assert text.count("\ncomponents = ") == 4
    text = text.replace("[[component]]\n", "[[app]]\n")
    path.write_text(text.replace("\ncomponents = ", "\napps = "))
    after, messages = _load_with_warnings(test_apps_project)
    # The fixture also sets the deprecated publish key: only the renames count.
    assert not [m for m in messages if "component" in m]
    assert after.explicit_apps is True
    assert _app_view(after) == _app_view(before)


def test_both_names_are_rejected_on_load(test_apps_project, bust_path_cache):
    path = test_apps_project / "repository.toml"
    text = path.read_text()
    anchor = "[[component]]\n"
    path.write_text(text.replace(anchor, "[[app]]\n", 1))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(spec.RepositorySpecError, match="sets both"):
            settings._get_settings(test_apps_project)


def test_migrate_renames_the_deprecated_names(test_apps_project, bust_path_cache):
    path = test_apps_project / "repository.toml"
    anchor = 'components = ["backend"]\n'
    text = path.read_text()
    assert text.count(anchor) == 1
    path.write_text(text.replace(anchor, "# Installed in the backend.\n" + anchor))
    migrated, notes = migrate_utils.migrate_file(path)
    migrate_utils.validate_migrated(migrated)
    assert "Renamed [[component]] to [[app]]" in notes
    assert len([note for note in notes if note.startswith("Renamed components")]) == 4
    assert "[[component]]" not in migrated
    assert "\ncomponents = " not in migrated
    assert migrated.count("[[app]]\n") == 3
    # The comment stays right above the renamed key.
    assert '# Installed in the backend.\napps = ["backend"]\n' in migrated
    data = tomlkit.parse(migrated).unwrap()
    assert [app["name"] for app in data["app"]] == ["backend", "volto", "aurora"]
    assert data["package"][3]["apps"] == ["volto", "aurora"]


def test_migrate_refuses_both_names(test_apps_project, bust_path_cache):
    path = test_apps_project / "repository.toml"
    path.write_text(path.read_text().replace("[[component]]\n", "[[app]]\n", 1))
    with pytest.raises(migrate_utils.MigrationError, match="sets both"):
        migrate_utils.migrate_file(path)


def test_explicit_mode_ignores_several_primaries(test_apps_project):
    """One primary per family is a rule of implicit mode only."""
    path = test_apps_project / "repository.toml"
    text = path.read_text()
    for name in ("@acme/volto-videos", "@acme/aurora-videos"):
        anchor = f'name = "{name}"\n'
        assert text.count(anchor) == 1
        text = text.replace(anchor, anchor + "primary = true\n")
    path.write_text(text)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = settings._get_settings(test_apps_project)
    assert result.frontend.name == "@acme/volto-videos"


def test_base_package_version_file(test_apps_project, bust_path_cache):
    path = test_apps_project / "repository.toml"
    text = path.read_text()
    anchor = 'name = "backend"\ntype = "python-plone"\npath = "backend"\n'
    assert text.count(anchor) == 1
    path.write_text(
        text.replace(anchor, anchor + 'base_package_version_file = "plone.txt"\n')
    )
    (test_apps_project / "backend" / "plone.txt").write_text("6.1.4\n")
    result = settings._get_settings(test_apps_project)
    assert _by_name(result)["backend"].base_package_version == "6.1.4"


def test_pyproject_pin_wins_over_the_version_file(test_apps_project, bust_path_cache):
    pyproject = test_apps_project / "backend" / "pyproject.toml"
    text = pyproject.read_text()
    assert text.count('"Products.CMFPlone",') == 1
    pyproject.write_text(
        text.replace('"Products.CMFPlone",', '"Products.CMFPlone==6.1.3",')
    )
    result = settings._get_settings(test_apps_project)
    assert _by_name(result)["backend"].base_package_version == "6.1.3"


def test_aurora_version_falls_back_to_the_lockfile(test_apps_project, bust_path_cache):
    (test_apps_project / "aurora" / "pnpm-workspace.yaml").unlink()
    result = settings._get_settings(test_apps_project)
    assert _by_name(result)["aurora"].base_package_version == "1.0.0-alpha.30"


def test_volto_app_without_mrs_developer(test_apps_project, bust_path_cache):
    """A missing mrs.developer.json reads as no version, not a crash."""
    (test_apps_project / "volto" / "mrs.developer.json").unlink()
    result = settings._get_settings(test_apps_project)
    volto = _by_name(result)["volto"]
    assert volto.base_package_version == ""
    assert volto.volto_version == ""


# -------------------------------------------------------- implicit mode


@pytest.mark.parametrize(
    "fixture,expected",
    [
        ["test_public_project", ["backend", "frontend"]],
        ["test_multi_package_project", ["backend", "frontend"]],
        ["test_backend_only_project", ["backend"]],
        ["test_frontend_only_project", ["frontend"]],
        ["test_root_package_project", ["backend"]],
        ["test_frontend_root_package_project", ["frontend"]],
    ],
)
def test_implicit_app_names(request, bust_path_cache, fixture, expected):
    request.getfixturevalue(fixture)
    result = settings.get_settings()
    assert [c.name for c in result.apps] == expected
    assert all(c.implicit for c in result.apps)
    assert result.explicit_apps is False


def test_implicit_apps_mirror_the_primaries(
    test_multi_package_project, bust_path_cache
):
    result = settings.get_settings()
    backend, frontend = result.apps
    root = test_multi_package_project
    assert backend.path == result.backend.path
    assert backend.base_package == result.backend.base_package
    assert backend.packages == ["acme.core", "acme.theme"]
    assert backend.changelog_package == ""
    assert frontend.path == root / "frontend"
    assert frontend.base_package_version == result.frontend.base_package_version
    assert frontend.volto_version == result.frontend.volto_version
    assert frontend.packages == ["@acme/volto-core", "@acme/volto-theme"]
    assert frontend.changelog_package == "@acme/volto-core"
    assert frontend.watch_paths == ["frontend/**"]


def test_implicit_aliases_are_the_primaries(
    test_multi_package_project, bust_path_cache
):
    """In implicit mode, .backend and .frontend are untouched packages."""
    result = settings.get_settings()
    assert result.backend is result.primary(t.FAMILY_PYTHON)
    assert result.frontend is result.primary(t.FAMILY_NODE)


def test_implicit_backend_pyproject_prefers_the_root(tmp_path: Path):
    (tmp_path / "backend").mkdir()
    (tmp_path / "pyproject.toml").write_text("")
    (tmp_path / "backend" / "pyproject.toml").write_text("")
    found = apps_utils.implicit_pyproject(tmp_path, tmp_path / "backend")
    assert found == tmp_path / "pyproject.toml"


def test_frontend_package_at_the_root(
    test_frontend_root_package_project, bust_path_cache
):
    """The add-on is the repository: its workspace is the root itself."""
    result = settings.get_settings()
    (frontend,) = result.apps
    assert frontend.path == test_frontend_root_package_project
    assert frontend.base_package_version == "18.14.1"
    assert frontend.watch_paths == ["**"]


# ------------------------------------------------------------ helpers


@pytest.mark.parametrize(
    "paths,expected",
    [
        [["volto"], ["volto/**"]],
        [
            ["volto", "packages/a", "packages/b"],
            ["volto/**", "packages/a/**", "packages/b/**"],
        ],
        [["frontend", "frontend/packages/a"], ["frontend/**"]],
        [
            ["frontend/packages/a", "frontend"],
            ["frontend/packages/a/**", "frontend/**"],
        ],
        [[".", "packages/a"], ["**"]],
        [["volto", "volto"], ["volto/**"]],
    ],
)
def test_watch_paths(tmp_path: Path, paths: list[str], expected: list[str]):
    result = apps_utils.watch_paths(tmp_path, [tmp_path / p for p in paths])
    assert result == expected


@pytest.mark.parametrize(
    "prefix,expected",
    [["ghcr.io/acme/site", "ghcr.io/acme/site-volto"], ["", ""]],
)
def test_image_name(prefix: str, expected: str):
    assert apps_utils.image_name(prefix, "volto") == expected


def test_alias_app_prefers_the_conventional_names():
    def app(name: str, type_: str) -> t.App:
        return t.App(name=name, type=type_, path=Path(name))

    apps = [
        app("aurora", "node-aurora"),
        app("volto", "node-volto"),
        app("api", "python"),
        app("backend", "python-plone"),
    ]
    alias = apps_utils.alias_app
    assert alias(apps, t.FAMILY_PYTHON).name == "backend"
    assert alias(apps, t.FAMILY_NODE).name == "volto"
    assert alias(apps[:1], t.FAMILY_NODE).name == "aurora"
    assert alias([], t.FAMILY_NODE) is None
