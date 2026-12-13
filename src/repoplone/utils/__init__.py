from collections.abc import Callable
from dynaconf import Dynaconf
from dynaconf.utils.boxing import DynaBox
from pathlib import Path
from repoplone import _types as t
from repoplone import defaults
from repoplone.exceptions import RepoPloneException
from repoplone.utils import _towncrier as towncrier_utils
from repoplone.utils import versions
from repoplone.utils._path import frontend_root
from repoplone.utils.dependencies import frontend as frontend_utils
from repoplone.utils.dependencies import pyproject as pyproject_utils
from typing import Any

import tomlkit


PYPROJECT_TOML = "pyproject.toml"


def get_changelogs(
    root_changelog: Path, backend: t.Package, frontend: t.Package
) -> t.Changelogs:
    backend_changelog = backend.changelog if backend.enabled else root_changelog
    frontend_changelog = frontend.changelog if frontend.enabled else root_changelog
    return t.Changelogs(root_changelog, backend_changelog, frontend_changelog)


#: Headings spec 1 gives the two family sections. Spec 2 uses the package name.
LEGACY_SECTION_NAMES: dict[str, str] = {
    t.FAMILY_PYTHON: "Backend",
    t.FAMILY_NODE: "Frontend",
}


def _section_id(package: t.Package) -> str:
    """Return the towncrier section id of a package.

    The primary package of a family keeps the family's own id, so
    ``settings.towncrier.backend`` resolves the way it always has.

    :param package: The package.
    :returns: The section id.
    """
    if package.primary:
        return package.family
    return f"{package.family}:{package.name}"


def _section_name(package: t.Package, spec_version: int) -> str:
    """Return the heading a package gets in the repository changelog.

    An explicit ``section`` always wins. Otherwise spec 2 uses the package
    name, which is the only thing that reads well once a family holds several
    packages, while spec 1 keeps ``Backend`` and ``Frontend`` so upgrading
    repoplone never rewrites a project's changelog headings.

    :param package: The package.
    :param spec_version: Spec version of the file.
    :returns: The heading.
    """
    if package.section:
        return package.section
    if spec_version == 1:
        return LEGACY_SECTION_NAMES.get(package.family, package.name)
    return package.name


def get_towncrier_settings(
    root_path: Path,
    packages: list[t.Package],
    repository: dict | None,
    spec_version: int = 1,
) -> t.TowncrierSettings:
    """Return the towncrier sections of a repository, in document order.

    :param root_path: Repository root.
    :param packages: Every package declared in the file.
    :param repository: The ``[repository.towncrier]`` table, or ``None`` when
        the file has none.
    :param spec_version: Spec version of the file.
    :returns: The towncrier settings.
    """
    sections = [
        t.TowncrierSection(
            _section_id(package),
            _section_name(package, spec_version),
            package.towncrier,
            package.changelog,
        )
        for package in packages
        if package.enabled
    ]
    if spec_version == 1:
        if repository and (towncrier := repository.get("settings", "")):
            path: Path = root_path / towncrier
            sections.append(
                t.TowncrierSection("repository", repository["section"], path.resolve())
            )
    elif resolved := towncrier_utils.repository_section(root_path, repository):
        settings_path, section = resolved
        sections.append(t.TowncrierSection("repository", section, settings_path))
    return t.TowncrierSettings(sections=sections)


def get_pyproject(settings: t.RepositorySettings) -> Path | None:
    """Return the pyproject.toml for a monorepo."""
    paths = [
        settings.root_path,
        settings.backend.path,
    ]
    for base_path in paths:
        path = base_path / PYPROJECT_TOML
        if path.exists():
            return path
    return None


def get_next_version(settings: t.RepositorySettings) -> str:
    version_file = settings.version_path
    cur_version = version_file.read_text().strip()
    next_version = cur_version.replace(".dev", "")
    return next_version


def _read_package_version(
    version_func: Callable, package_name: str, relative: DynaBox | str, path: Path
) -> str:
    """Return the version a package reports, naming the package when it cannot.

    :param version_func: Callable reading the version from the package folder.
    :param package_name: Name of the package, for the message.
    :param relative: Path of the package as written in ``repository.toml``.
    :param path: Absolute path of the package folder.
    :returns: The version.
    :raises RepoPloneException: If the version cannot be read.
    """
    try:
        return version_func(path)
    except (OSError, KeyError, RuntimeError, ValueError) as exc:
        raise RepoPloneException(
            f"Cannot read the version of package {package_name!r} at {relative}: {exc}"
        ) from exc


def _publishing(package_settings: DynaBox, package_type: str) -> tuple[str, str]:
    """Return the publishing mode and index of a package table.

    ``publish`` is the deprecated spelling: ``true`` reads as ``local`` and
    ``false`` as ``none``. A table that sets both spellings does not load.

    :param package_settings: Raw package table read from ``repository.toml``.
    :param package_type: Canonical package type, which decides the family.
    :returns: The mode, one of ``local``, ``trusted`` and ``none``, and the
        registry URL the package is published to.
    :raises RepoPloneException: If both spellings are set, the mode is unknown,
        or the index is not an http(s) URL.
    """
    name = package_settings.get("name", "")
    has_publish = "publish" in package_settings
    table = package_settings.get("publishing", None)
    if has_publish and table is not None:
        raise RepoPloneException(
            f"Package {name!r} sets both publish and publishing. Remove publish: "
            "publishing replaces it."
        )
    if has_publish:
        mode = t.PUBLISH_LOCAL if package_settings.get("publish") else t.PUBLISH_NONE
        index = ""
    else:
        settings = dict(table or {})
        mode = str(settings.get("mode", t.PUBLISH_LOCAL))
        index = str(settings.get("index", "") or "")
    if mode not in t.PUBLISH_MODES:
        raise RepoPloneException(
            f"Package {name!r} has publishing mode {mode!r}. Choose one of: "
            + ", ".join(t.PUBLISH_MODES)
            + "."
        )
    family = t.PACKAGE_FAMILIES.get(package_type, "")
    index = index or t.DEFAULT_PUBLISH_INDEXES.get(family, "")
    if not index.startswith(("https://", "http://")):
        raise RepoPloneException(
            f"Package {name!r} has publishing index {index!r}. "
            "The index must be an http or https URL."
        )
    return mode, index


def _get_package_info(
    root_path: Path,
    package_settings: DynaBox,
    package_type: str,
    version_func: Callable,
    spec_version: int = 1,
) -> dict:
    """Return the fields shared by every package, whatever its type.

    :param root_path: Repository root.
    :param package_settings: Raw package table read from ``repository.toml``.
    :param package_type: Canonical package type.
    :param version_func: Callable reading the current version from the package.
    :param spec_version: Spec version of the file. Spec 2 reads the towncrier
        settings from the package's ``towncrier`` table; spec 1 from its flat
        ``towncrier_settings`` and ``section`` keys.
    :returns: Keyword arguments for the package dataclass.
    """
    path = (root_path / str(package_settings.path)).resolve()
    changelog = (root_path / str(package_settings.changelog)).resolve()
    if spec_version == 1:
        towncrier = (root_path / str(package_settings.towncrier_settings)).resolve()
        section = str(package_settings.get("section", "") or "")
    else:
        raw_towncrier = package_settings.get("towncrier", None)
        towncrier = towncrier_utils.package_settings(root_path, path, raw_towncrier)
        section = towncrier_utils.package_section(raw_towncrier)
    raw_code_path = package_settings.get("code_path", "src")
    code_path = (path / str(raw_code_path)).resolve()
    package_name = package_settings.name
    enabled = bool(package_name)
    version = (
        _read_package_version(version_func, package_name, package_settings.path, path)
        if enabled
        else ""
    )
    publishing_mode, publishing_index = _publishing(package_settings, package_type)
    default_base_package = t.DEFAULT_BASE_PACKAGES.get(package_type, "")
    base_package = package_settings.get("base_package", default_base_package)
    payload = {
        "enabled": enabled,
        "name": package_name,
        "path": path,
        "code_path": code_path,
        "base_package": base_package,
        "version": version,
        "publishing_mode": publishing_mode,
        "publishing_index": publishing_index,
        "changelog": changelog,
        "towncrier": towncrier,
        "type": package_type,
        "primary": bool(package_settings.get("primary", False)),
        "section": section,
        **listing_keys(package_settings),
        "media": _media(package_settings.get("media", None)),
    }
    return payload


#: Listing metadata keys a ``[repository]`` table and a ``[[package]]`` share.
LISTING_KEYS: tuple[str, ...] = ("description", "documentation_url", "keywords")


def listing_keys(
    table: Any, keys: tuple[str, ...] = (*LISTING_KEYS, "issues_url")
) -> dict:
    """Return the listing metadata a table declares, empty where it has none.

    :param table: Raw ``[repository]`` or ``[[package]]`` table.
    :param keys: The keys to read.
    :returns: Each key, as a string, or as a list of strings for ``keywords``.
    """
    values: dict[str, Any] = {}
    for key in keys:
        raw = table.get(key, None) if table else None
        if key == "keywords":
            values[key] = [str(item) for item in (raw or []) if str(item)]
        else:
            values[key] = str(raw or "")
    return values


def _media(raw: Any) -> list[t.Media]:
    """Return the media a ``[[package]]`` table lists.

    The schema check reports a malformed entry, so an entry is read as it is.

    :param raw: The ``media`` array, or ``None``.
    :returns: One item per entry, in document order.
    """
    items = []
    for entry in raw or []:
        if not hasattr(entry, "get"):
            continue
        items.append(
            t.Media(
                url=str(entry.get("url", "") or ""),
                type=str(entry.get("type", "") or t.MEDIA_IMAGE),
                caption=str(entry.get("caption", "") or ""),
            )
        )
    return items


def _get_python_version(package_settings: DynaBox, data: tomlkit.TOMLDocument) -> str:
    default = defaults.PYTHON_VERSION
    versions = package_settings.get("python_version")
    if not versions:
        versions = pyproject_utils.python_versions(data)
        versions = versions[0] if versions else default
    return versions


def _get_python_versions(
    package_settings: DynaBox, data: tomlkit.TOMLDocument
) -> list[str]:
    default = defaults.PYTHON_VERSIONS
    versions = package_settings.get("python_versions")
    if not versions:
        versions = pyproject_utils.python_versions(data) or default
    return versions


def _get_plone_versions(
    package_settings: DynaBox, data: tomlkit.TOMLDocument
) -> list[str]:
    default = defaults.PLONE_VERSIONS
    versions = package_settings.get("plone_versions")
    if not versions:
        versions = pyproject_utils.plone_versions(data) or default
    return versions


def _build_backend_package(
    root_path: Path,
    package_settings: DynaBox,
    package_type: str = "python-plone",
    spec_version: int = 1,
    read_base_versions: bool = True,
) -> t.BackendPackage:
    """Build a package of the python family from one raw package table.

    :param root_path: Repository root.
    :param package_settings: Raw ``package`` table read from ``repository.toml``.
    :param package_type: Canonical package type.
    :param spec_version: Spec version of the file.
    :param read_base_versions: Whether to read the base package version from
        the package. A file with ``[[app]]`` tables reads it from the
        app instead.
    :returns: The package.
    """
    version_func = versions.get_backend_version
    package_info = _get_package_info(
        root_path, package_settings, package_type, version_func, spec_version
    )
    if package_info["enabled"]:
        package_path = package_info["path"]
        version_txt = package_path / "version.txt"
        pyproject_toml = package_path / "pyproject.toml"
        pyproject_data = pyproject_utils.parse_pyproject(pyproject_toml)
        package_info["managed_by_uv"] = pyproject_utils.managed_by_uv(pyproject_toml)
        # Python and Plone versions
        package_info["python_versions"] = _get_python_versions(
            package_settings, pyproject_data
        )
        package_info["python_version"] = _get_python_version(
            package_settings, pyproject_data
        )
        package_info["plone_versions"] = _get_plone_versions(
            package_settings, pyproject_data
        )
        base_package_version: str | None = ""
        if read_base_versions:
            base_package_version = pyproject_utils.current_base_package(
                pyproject_toml,
                package_info["base_package"],
            )
            if not base_package_version and version_txt.exists():
                # Get the version from the `version.txt` file as a fallback
                base_package_version = version_txt.read_text().strip()
        package_info["base_package_version"] = base_package_version
    else:
        package_info["managed_by_uv"] = False
        package_info["python_versions"] = []
        package_info["python_version"] = ""
        package_info["plone_versions"] = []
        package_info["base_package_version"] = ""

    return t.BackendPackage(**package_info)


def get_backend(root_path: Path, raw_settings: Dynaconf) -> t.BackendPackage:
    """Return package information for the backend."""
    return _build_backend_package(root_path, raw_settings.backend.package)


def _build_frontend_package(
    root_path: Path,
    package_settings: DynaBox,
    package_type: str = "node-volto",
    spec_version: int = 1,
    read_base_versions: bool = True,
) -> t.FrontendPackage:
    """Build a package of the node family from one raw package table.

    :param root_path: Repository root.
    :param package_settings: Raw ``package`` table read from ``repository.toml``.
    :param package_type: Canonical package type.
    :param spec_version: Spec version of the file.
    :param read_base_versions: Whether to read the base package and Volto
        versions from the package's workspace. A file with ``[[app]]``
        tables reads them from the app instead.
    :returns: The package.
    """
    version_func = versions.get_frontend_version
    package_info = _get_package_info(
        root_path, package_settings, package_type, version_func, spec_version
    )
    if package_info["enabled"] and read_base_versions:
        path = frontend_root(root_path, package_info["path"])
        package_info["base_package_version"] = frontend_utils.package_version(
            path,
            package_info["base_package"],
        )
        package_info["volto_version"] = frontend_utils.package_version(
            path,
            "@plone/volto",
        )
    else:
        package_info["base_package_version"] = ""
        package_info["volto_version"] = ""

    return t.FrontendPackage(**package_info)


def get_frontend(root_path: Path, raw_settings: Dynaconf) -> t.FrontendPackage:
    """Return package information for the frontend."""
    return _build_frontend_package(root_path, raw_settings.frontend.package)


#: One builder per family. The language prefix of a package type decides how a
#: package is read, so the family is what selects the builder.
PACKAGE_BUILDERS: dict[str, Callable] = {
    t.FAMILY_PYTHON: _build_backend_package,
    t.FAMILY_NODE: _build_frontend_package,
}


def build_package(
    root_path: Path,
    package_settings: DynaBox,
    package_type: str,
    read_base_versions: bool = True,
) -> t.Package:
    """Build a package of any type from one raw ``[[package]]`` table.

    Only specification 2 declares ``[[package]]`` tables.

    :param root_path: Repository root.
    :param package_settings: Raw ``[[package]]`` entry.
    :param package_type: Canonical package type.
    :param read_base_versions: Whether the package reads its own base package
        version; ``False`` when the file declares apps.
    :returns: The package.
    """
    family = t.PACKAGE_FAMILIES[package_type]
    builder = PACKAGE_BUILDERS[family]
    return builder(
        root_path,
        package_settings,
        package_type,
        spec_version=2,
        read_base_versions=read_base_versions,
    )
