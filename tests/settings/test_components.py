"""Cover components: the apps a repository's packages are developed in.

A file declares them with ``[[component]]`` tables (explicit mode); without
them, repoplone derives a ``backend`` and a ``frontend`` component from the
primary package of each family (implicit mode), as it always did.
"""

from pathlib import Path
from repoplone import _types as t
from repoplone import settings
from repoplone.settings import spec
from repoplone.utils import _components as components_utils

import pytest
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
def components_settings(test_components_project, bust_path_cache):
    return settings.get_settings()


def _by_name(result) -> dict[str, t.Component]:
    return {component.name: component for component in result.components}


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
            r"\[\[component\]\] #1 has an unknown type 'node-react'",
        ],
        [
            "spec2_invalid_component_base_package_on_generic.toml",
            r"a node component builds on no ecosystem",
        ],
        [
            "spec2_invalid_component_version_file_on_node.toml",
            r"base_package_version_file only applies to python components",
        ],
        [
            "spec2_invalid_component_not_an_array.toml",
            r"component must be an array of tables",
        ],
        [
            "spec2_invalid_component_empty_list.toml",
            r"components must be a non-empty list",
        ],
        [
            "spec2_components_reject_duplicate_name.toml",
            r"component 'volto' is declared more than once",
        ],
        [
            "spec2_components_reject_duplicate_path.toml",
            r"more than one component declares the path 'volto'",
        ],
        [
            "spec2_components_reject_undeclared.toml",
            r"lists the component 'vlto', which is not declared\. Declared: 'volto'",
        ],
        [
            "spec2_components_reject_family_mismatch.toml",
            r"is a python package, so it cannot be part of the node component",
        ],
        [
            "spec2_components_reject_changelog_package.toml",
            r"changelog_package '@acme/other' must name a package",
        ],
        [
            "spec2_components_reject_without_tables.toml",
            r"lists components, but the file declares no \[\[component\]\] tables",
        ],
    ],
)
def test_invalid_components_are_rejected(load, filename: str, message: str):
    with pytest.raises(spec.RepositorySpecError, match=message):
        load(filename)


def test_component_tables_need_spec_2():
    raw = {"component": [{"name": "volto"}]}
    with pytest.raises(spec.RepositorySpecError, match='requires spec_version = "2"'):
        spec.component_tables(raw, 1)  # type: ignore[arg-type]


def test_component_tables_absent():
    assert spec.component_tables({}, 2) == []  # type: ignore[arg-type]


@pytest.mark.parametrize("name", ["backend", "volto", "aurora-2", "app.v2", "my_app"])
def test_component_names_accepted(name: str):
    assert spec.COMPONENT_NAME.match(name)


@pytest.mark.parametrize("name", ["Volto", "volto app", "-volto", "", "vol/to"])
def test_component_names_rejected(name: str):
    assert not spec.COMPONENT_NAME.match(name)


def test_component_warnings():
    tables = [
        {"name": "a", "primary": True},
        {"name": "b", "base_package": "@plone/volto"},
        {"name": "c"},
    ]
    warnings_ = spec.component_warnings(tables)
    assert len(warnings_) == 2
    assert "(a) sets primary, which has no effect" in warnings_[0]
    assert "(b) sets base_package, which has no effect" in warnings_[1]


# -------------------------------------------------------- explicit mode


def test_explicit_components(components_settings):
    result = components_settings
    root = result.root_path
    assert result.explicit_components is True
    components = _by_name(result)
    assert list(components) == ["backend", "volto", "aurora"]
    backend, volto, aurora = components.values()
    assert (backend.type, backend.path) == ("python-plone", root / "backend")
    assert (volto.type, volto.path) == ("node-volto", root / "volto")
    assert (aurora.type, aurora.path) == ("node-aurora", root / "aurora")
    assert not any(component.implicit for component in components.values())


def test_explicit_base_packages(components_settings):
    components = _by_name(components_settings)
    assert components["backend"].base_package == "Products.CMFPlone"
    assert components["volto"].base_package == "@plone/volto"
    assert components["aurora"].base_package == "@plone/aurora"


def test_explicit_versions(components_settings):
    """Each app reads its own pin: version.txt, mrs.developer.json, pnpm."""
    components = _by_name(components_settings)
    assert components["backend"].base_package_version == "6.2.3"
    assert components["volto"].base_package_version == "19.0.0-alpha.6"
    assert components["volto"].volto_version == "19.0.0-alpha.6"
    assert components["aurora"].base_package_version == "1.0.0-alpha.30"
    assert components["aurora"].volto_version == ""


def test_explicit_package_membership(components_settings):
    components = _by_name(components_settings)
    assert components["backend"].packages == ["acme.videos"]
    assert components["volto"].packages == ["@acme/volto-videos", "@acme/videos-core"]
    assert components["aurora"].packages == [
        "@acme/aurora-videos",
        "@acme/videos-core",
    ]
    assert [c.name for c in components_settings.components_of("@acme/videos-core")] == [
        "volto",
        "aurora",
    ]


def test_explicit_changelog_packages(components_settings):
    components = _by_name(components_settings)
    assert components["backend"].changelog_package == ""
    assert components["volto"].changelog_package == "@acme/volto-videos"
    assert components["aurora"].changelog_package == "@acme/aurora-videos"


def test_explicit_image_names(components_settings):
    components = _by_name(components_settings)
    prefix = "ghcr.io/organization/fake-components"
    assert [c.image_name for c in components.values()] == [
        f"{prefix}-backend",
        f"{prefix}-volto",
        f"{prefix}-aurora",
    ]


def test_explicit_watch_paths(components_settings):
    """A change to the shared package triggers both frontend apps."""
    components = _by_name(components_settings)
    assert components["backend"].watch_paths == [
        "backend/**",
        "packages/acme-videos/**",
    ]
    assert components["volto"].watch_paths == [
        "volto/**",
        "packages/volto-videos/**",
        "packages/videos-core/**",
    ]
    assert components["aurora"].watch_paths == [
        "aurora/**",
        "packages/aurora-videos/**",
        "packages/videos-core/**",
    ]


def test_explicit_python_component_files(components_settings):
    backend = _by_name(components_settings)["backend"]
    root = components_settings.root_path
    assert backend.pyproject == root / "backend" / "pyproject.toml"
    assert backend.base_package_version_file == root / "backend" / "version.txt"
    assert backend.managed_by_uv is True


def test_explicit_packages_read_no_base_version(components_settings):
    """The component owns the base package; packages do not read it."""
    for package in components_settings.packages:
        assert package.base_package_version == ""


def test_explicit_mode_primary_is_the_first_of_each_family(components_settings):
    primaries = [p.name for p in components_settings.packages if p.primary]
    assert primaries == ["acme.videos", "@acme/volto-videos"]


def test_backend_alias(components_settings):
    """Today's CI reads .backend.base_package_version: it keeps working."""
    backend = components_settings.backend
    assert isinstance(backend, t.BackendPackage)
    assert backend.name == "acme.videos"
    assert backend.base_package == "Products.CMFPlone"
    assert backend.base_package_version == "6.2.3"
    assert backend.managed_by_uv is True


def test_frontend_alias(components_settings):
    """Today's CI reads .frontend.volto_version: it keeps working."""
    frontend = components_settings.frontend
    assert isinstance(frontend, t.FrontendPackage)
    assert frontend.name == "@acme/volto-videos"
    assert frontend.base_package == "@plone/volto"
    assert frontend.base_package_version == "19.0.0-alpha.6"
    assert frontend.volto_version == "19.0.0-alpha.6"


def test_explicit_sanity(components_settings):
    assert components_settings.sanity() is True


def test_explicit_sanity_reports_a_missing_component_path(test_components_project):
    import shutil

    shutil.rmtree(test_components_project / "aurora")
    result = settings._get_settings(test_components_project)
    assert _by_name(result)["aurora"].sanity() is False
    assert result.sanity() is False


def test_component_lookup_ignores_case(components_settings):
    assert components_settings.component("VOLTO").name == "volto"
    assert components_settings.component("nope") is None


def test_components_for_family(components_settings):
    assert [c.name for c in components_settings.components_for(t.FAMILY_NODE)] == [
        "volto",
        "aurora",
    ]


def test_explicit_mode_warns_about_package_keys(test_components_project):
    path = test_components_project / "repository.toml"
    text = path.read_text()
    anchor = 'name = "@acme/volto-videos"\n'
    assert text.count(anchor) == 1
    path.write_text(text.replace(anchor, anchor + "primary = true\n"))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        settings._get_settings(test_components_project)
    messages = [str(warning.message) for warning in caught]
    assert any("sets primary, which has no effect" in m for m in messages)


def test_explicit_mode_ignores_several_primaries(test_components_project):
    """One primary per family is a rule of implicit mode only."""
    path = test_components_project / "repository.toml"
    text = path.read_text()
    for name in ("@acme/volto-videos", "@acme/aurora-videos"):
        anchor = f'name = "{name}"\n'
        assert text.count(anchor) == 1
        text = text.replace(anchor, anchor + "primary = true\n")
    path.write_text(text)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = settings._get_settings(test_components_project)
    assert result.frontend.name == "@acme/volto-videos"


def test_base_package_version_file(test_components_project, bust_path_cache):
    path = test_components_project / "repository.toml"
    text = path.read_text()
    anchor = 'name = "backend"\ntype = "python-plone"\npath = "backend"\n'
    assert text.count(anchor) == 1
    path.write_text(
        text.replace(anchor, anchor + 'base_package_version_file = "plone.txt"\n')
    )
    (test_components_project / "backend" / "plone.txt").write_text("6.1.4\n")
    result = settings._get_settings(test_components_project)
    assert _by_name(result)["backend"].base_package_version == "6.1.4"


def test_pyproject_pin_wins_over_the_version_file(
    test_components_project, bust_path_cache
):
    pyproject = test_components_project / "backend" / "pyproject.toml"
    text = pyproject.read_text()
    assert text.count('"Products.CMFPlone",') == 1
    pyproject.write_text(
        text.replace('"Products.CMFPlone",', '"Products.CMFPlone==6.1.3",')
    )
    result = settings._get_settings(test_components_project)
    assert _by_name(result)["backend"].base_package_version == "6.1.3"


def test_aurora_version_falls_back_to_the_lockfile(
    test_components_project, bust_path_cache
):
    (test_components_project / "aurora" / "pnpm-workspace.yaml").unlink()
    result = settings._get_settings(test_components_project)
    assert _by_name(result)["aurora"].base_package_version == "1.0.0-alpha.30"


def test_volto_component_without_mrs_developer(
    test_components_project, bust_path_cache
):
    """A missing mrs.developer.json reads as no version, not a crash."""
    (test_components_project / "volto" / "mrs.developer.json").unlink()
    result = settings._get_settings(test_components_project)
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
def test_implicit_component_names(request, bust_path_cache, fixture, expected):
    request.getfixturevalue(fixture)
    result = settings.get_settings()
    assert [c.name for c in result.components] == expected
    assert all(c.implicit for c in result.components)
    assert result.explicit_components is False


def test_implicit_components_mirror_the_primaries(
    test_multi_package_project, bust_path_cache
):
    result = settings.get_settings()
    backend, frontend = result.components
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
    found = components_utils.implicit_pyproject(tmp_path, tmp_path / "backend")
    assert found == tmp_path / "pyproject.toml"


def test_frontend_package_at_the_root(
    test_frontend_root_package_project, bust_path_cache
):
    """The add-on is the repository: its workspace is the root itself."""
    result = settings.get_settings()
    (frontend,) = result.components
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
    result = components_utils.watch_paths(tmp_path, [tmp_path / p for p in paths])
    assert result == expected


@pytest.mark.parametrize(
    "prefix,expected",
    [["ghcr.io/acme/site", "ghcr.io/acme/site-volto"], ["", ""]],
)
def test_image_name(prefix: str, expected: str):
    assert components_utils.image_name(prefix, "volto") == expected


def test_alias_component_prefers_the_conventional_names():
    def component(name: str, type_: str) -> t.Component:
        return t.Component(name=name, type=type_, path=Path(name))

    components = [
        component("aurora", "node-aurora"),
        component("volto", "node-volto"),
        component("api", "python"),
        component("backend", "python-plone"),
    ]
    alias = components_utils.alias_component
    assert alias(components, t.FAMILY_PYTHON).name == "backend"
    assert alias(components, t.FAMILY_NODE).name == "volto"
    assert alias(components[:1], t.FAMILY_NODE).name == "aurora"
    assert alias([], t.FAMILY_NODE) is None
