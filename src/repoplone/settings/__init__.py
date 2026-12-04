from . import schema_check
from . import spec
from .parser import find_settings_file
from .parser import parse_config
from dynaconf.base import LazySettings
from pathlib import Path
from repoplone import _types as t
from repoplone import utils
from repoplone.exceptions import RepoPloneException
from repoplone.release.config import build_release_steps
from repoplone.utils import _components as components_utils
from repoplone.utils import _git as git_utils
from repoplone.utils._github import derive_issues_url
from repoplone.utils._path import get_cwd_path
from typing import Any

import dataclasses
import warnings


#: Files a ``[repository]`` table falls back to when it leaves them out. The
#: table replaces the shipped defaults as a whole, so these are repeated here.
DEFAULT_CHANGELOG = "CHANGELOG.md"
DEFAULT_VERSION = "version.txt"

DEPRECATIONS: dict[str, dict] = {
    "repository.managed_by_uv": {
        "path": ("REPOSITORY", "managed_by_uv"),
    },
    "backend.path": {
        "path": ("BACKEND", "path"),
    },
    "frontend.path": {
        "path": ("FRONTEND", "path"),
    },
    "repository.compose": {
        "path": ("REPOSITORY", "compose"),
        "data_type": str,
    },
}

DEPRECATION_HINT = (
    "is deprecated and not supported in spec 2. "
    "Run `repoplone settings migrate` to convert this file."
)


def _check_deprecations(raw_settings: LazySettings) -> list[str]:
    """List deprecations found in repository.toml."""
    deprecations = []
    as_dict: dict = raw_settings.as_dict()
    for key, info in DEPRECATIONS.items():
        value: Any = as_dict
        for item in info["path"]:
            value = value.get(item, None)
            if value is None:
                break
        data_type = info.get("data_type")
        if data_type and isinstance(value, data_type):
            deprecations.append(
                f"Setting {key} as `{data_type.__name__}` {DEPRECATION_HINT}"
            )
        elif value and not data_type:
            deprecations.append(f"Setting {key} {DEPRECATION_HINT}")
    return deprecations


def _get_compose_path(root_path: Path, raw_settings: LazySettings) -> list[Path]:
    paths = []
    # A repository need not ship compose files at all -- a plain Python package
    # has none. Declaring [repository] replaces the shipped defaults wholesale,
    # so the key can genuinely be absent rather than falling back to them.
    raw_compose = raw_settings.repository.get("compose", []) or []
    if isinstance(raw_compose, str):
        raw_compose = [raw_compose]
    for compose_file in raw_compose:
        paths.append(root_path / compose_file)
    return paths


def _get_raw_settings(cwd_path: Path) -> tuple[LazySettings, int]:
    raw_settings = parse_config(cwd_path)
    spec.check_repository_name(raw_settings)
    spec_version = spec.resolve_spec_version(raw_settings)
    if spec_version == 1:
        # Spec 2 carries no legacy keys: there they are errors, raised while
        # the packages are read, not deprecation warnings.
        for deprecation in _check_deprecations(raw_settings):
            warnings.warn(deprecation, UserWarning, 1)
    else:
        settings_path = find_settings_file(cwd_path)
        if settings_path is not None:
            for problem in schema_check.problems(settings_path):
                warnings.warn(problem, UserWarning, 1)
            for deprecation in schema_check.deprecations(settings_path):
                warnings.warn(deprecation, UserWarning, 1)
    return raw_settings, spec_version


def _get_packages(
    root_path: Path,
    raw_settings: LazySettings,
    spec_version: int,
    component_tables: list | None = None,
) -> list[t.Package]:
    """Return every package declared in a file, in document order.

    A spec 1 file declares at most one package per family, so it is normalized
    into the same list: everything downstream then works the same for both
    specs.

    In a file that declares components, the base package and the primary flag
    belong to the components: packages read neither, and the first package of
    each family stands in as primary for the changelog section ids.

    :param root_path: Repository root.
    :param raw_settings: Parsed settings.
    :param spec_version: Spec version the file selected.
    :param component_tables: The raw ``[[component]]`` entries, if any.
    :returns: The enabled packages.
    """
    tables = spec.package_tables(raw_settings, spec_version)
    explicit = bool(component_tables)
    if spec_version == 2:
        spec.check_components(component_tables or [], tables)
    packages: list[t.Package] = []
    declared_base_package: set[str] = set()
    if spec_version == 1:
        backend = utils.get_backend(root_path, raw_settings)
        frontend = utils.get_frontend(root_path, raw_settings)
        packages = [package for package in (backend, frontend) if package.enabled]
    else:
        for position, table in enumerate(tables):
            package_type = spec.normalize_type(table.get("type", ""), position)
            package = utils.build_package(
                root_path, table, package_type, read_base_versions=not explicit
            )
            if table.get("base_package", ""):
                declared_base_package.add(package.name)
            packages.append(package)
    if explicit:
        spec.check_packages(packages, check_primaries=False)
        for package in packages:
            package.primary = False
        spec.normalize_primaries(packages)
        for warning in spec.component_warnings(tables):
            warnings.warn(warning, UserWarning, 1)
        return packages
    spec.check_packages(packages)
    spec.normalize_primaries(packages)
    for warning in spec.base_package_warnings(packages, declared_base_package):
        warnings.warn(warning, UserWarning, 1)
    return packages


def _get_components(
    root_path: Path,
    raw_settings: LazySettings,
    spec_version: int,
    component_tables: list,
    packages: list[t.Package],
    backend: t.BackendPackage,
    frontend: t.FrontendPackage,
) -> list[t.Component]:
    """Return the components of a repository, declared or implicit.

    :param root_path: Repository root.
    :param raw_settings: Parsed settings.
    :param spec_version: Spec version the file selected.
    :param component_tables: The raw ``[[component]]`` entries, if any.
    :param packages: Every package of the file.
    :param backend: The primary python package, or its placeholder.
    :param frontend: The primary node package, or its placeholder.
    :returns: The components, in document order.
    """
    prefix = raw_settings.repository.get("container_images_prefix", "") or ""
    if component_tables:
        tables = spec.package_tables(raw_settings, spec_version)
        return components_utils.build_explicit(
            root_path, component_tables, tables, packages, prefix
        )
    return components_utils.derive_implicit(
        root_path, packages, backend, frontend, prefix
    )


def _with_component(package: Any, component: t.Component | None) -> Any:
    """Return an alias package carrying its component's base package versions.

    ``settings.backend`` and ``settings.frontend`` keep their package shape,
    since project release hooks and CI read them. In a file with components,
    the base package and its versions come from the component.

    :param package: The family's primary package, or its placeholder.
    :param component: The component the alias reports, if any.
    :returns: The package, updated from the component.
    """
    if component is None or component.implicit:
        return package
    changes: dict[str, Any] = {
        "base_package": component.base_package,
        "base_package_version": component.base_package_version,
    }
    if isinstance(package, t.BackendPackage):
        changes["managed_by_uv"] = component.managed_by_uv
    if isinstance(package, t.FrontendPackage):
        changes["volto_version"] = component.volto_version
    return dataclasses.replace(package, **changes)


def _family_primary(
    root_path: Path,
    raw_settings: LazySettings,
    packages: list[t.Package],
    family: str,
) -> Any:
    """Return the primary package of a family, or its disabled placeholder.

    ``settings.backend`` and ``settings.frontend`` are read by project release
    hooks and appear in ``settings dump``, so they keep answering for every
    repository -- with the placeholder built from the shipped defaults when a
    family declares no package, exactly as a disabled component does today.

    :param root_path: Repository root.
    :param raw_settings: Parsed settings.
    :param packages: Every package declared in the file.
    :param family: Family name.
    :returns: The family's primary package.
    """
    primary = t.resolve_primary(packages, family)
    if primary is not None:
        return primary
    builder = utils.get_backend if family == t.FAMILY_PYTHON else utils.get_frontend
    return builder(root_path, raw_settings)


def _read_version(version_path: Path, relative: str) -> str:
    """Return the repository version, read from its version file.

    :param version_path: Absolute path of the version file.
    :param relative: The file as written in ``repository.toml``, for the message.
    :returns: The version, without surrounding whitespace.
    :raises RepoPloneException: If the file does not exist.
    """
    if not version_path.is_file():
        raise RepoPloneException(
            f"The version file {relative!r} does not exist. Create it, or set "
            "version in [repository] to the file that holds the version."
        )
    return version_path.read_text().strip()


def _get_settings(cwd_path: Path) -> t.RepositorySettings:
    """Given a path to a repository root or repository.toml

    return repository settings."""
    raw_settings, spec_version = _get_raw_settings(cwd_path)
    repository = raw_settings.repository
    root_path: Path = repository.__root__
    name: str = repository.name
    container_images_prefix: str = repository.get("container_images_prefix", "") or ""
    root_changelog: Path = root_path / repository.get("changelog", DEFAULT_CHANGELOG)
    version_file: str = repository.get("version", DEFAULT_VERSION)
    version_path: Path = root_path / version_file
    version: str = _read_version(version_path, version_file)
    version_format: str = repository.get("version_format", "semver")
    compose_path: list[Path] = _get_compose_path(root_path, raw_settings)
    repository_towncrier: dict | None = repository.get("towncrier", None)
    component_tables = spec.component_tables(raw_settings, spec_version)
    packages = _get_packages(root_path, raw_settings, spec_version, component_tables)
    backend = _family_primary(root_path, raw_settings, packages, t.FAMILY_PYTHON)
    frontend = _family_primary(root_path, raw_settings, packages, t.FAMILY_NODE)
    components = _get_components(
        root_path,
        raw_settings,
        spec_version,
        component_tables,
        packages,
        backend,
        frontend,
    )
    backend = _with_component(
        backend, components_utils.alias_component(components, t.FAMILY_PYTHON)
    )
    frontend = _with_component(
        frontend, components_utils.alias_component(components, t.FAMILY_NODE)
    )
    managed_by_uv = backend.managed_by_uv
    towncrier = utils.get_towncrier_settings(
        root_path, packages, repository_towncrier, spec_version
    )
    changelogs = utils.get_changelogs(root_changelog, backend, frontend)
    remote_origin = git_utils.remote_origin(root_path)
    issues_url: str = repository.get("issues_url", "") or ""
    if not issues_url:
        issues_url = derive_issues_url(remote_origin)
    raw_release = repository.get("release", None)
    if isinstance(raw_release, dict):
        raw_release = dict(raw_release)
    release_steps = build_release_steps(raw_release, spec_version)
    return t.RepositorySettings(
        name=name,
        managed_by_uv=managed_by_uv,
        root_path=root_path,
        version=version,
        version_format=version_format,
        container_images_prefix=container_images_prefix,
        backend=backend,
        frontend=frontend,
        version_path=version_path,
        compose_path=compose_path,
        towncrier=towncrier,
        changelogs=changelogs,
        release_steps=release_steps,
        remote_origin=remote_origin,
        issues_url=issues_url,
        spec_version=spec_version,
        packages=packages,
        components=components,
    )


def get_settings() -> t.RepositorySettings:
    """Return base settings."""
    cwd_path = get_cwd_path()
    return _get_settings(cwd_path)
