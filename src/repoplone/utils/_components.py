"""Build the components of a repository: the apps its packages are developed in.

A file can declare components with ``[[component]]`` tables (*explicit*
mode). Without them, repoplone derives *implicit* components named
``backend`` and ``frontend`` from the primary package of each family, which
reproduces what every repository did before components existed.
"""

from collections.abc import Iterable
from pathlib import Path
from repoplone import _types as t
from repoplone.utils._path import frontend_root
from repoplone.utils.dependencies import frontend as frontend_utils
from repoplone.utils.dependencies import pyproject as pyproject_utils
from typing import Any


PYPROJECT_TOML = "pyproject.toml"

#: File holding a python component's base package version, relative to its
#: path, when its ``pyproject.toml`` does not pin it.
DEFAULT_BASE_PACKAGE_VERSION_FILE = "version.txt"

#: Names of the implicit components, by family.
IMPLICIT_NAMES: dict[str, str] = {
    t.FAMILY_PYTHON: "backend",
    t.FAMILY_NODE: "frontend",
}


def image_name(prefix: str, name: str) -> str:
    """Return the container image name of a component.

    :param prefix: ``[repository] container_images_prefix``.
    :param name: Component name.
    :returns: ``<prefix>-<name>``, or an empty string without a prefix.
    """
    return f"{prefix}-{name}" if prefix else ""


def _relative(root_path: Path, path: Path) -> str:
    """Return a path relative to the repository root, in POSIX form.

    :param root_path: Repository root.
    :param path: Absolute path inside the repository.
    :returns: The relative path, ``.`` for the root itself.
    """
    try:
        return path.relative_to(root_path).as_posix() or "."
    except ValueError:
        return path.as_posix()


def watch_paths(root_path: Path, paths: Iterable[Path]) -> list[str]:
    """Return the glob patterns a change to a component is detected with.

    A package inside the component's path is already covered by its pattern,
    so only paths outside every earlier one get their own.

    :param root_path: Repository root.
    :param paths: The component path, then the paths of its packages.
    :returns: One ``<path>/**`` pattern per path not already covered, in order.
    """
    kept: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if any(resolved.is_relative_to(earlier) for earlier in kept):
            continue
        kept.append(resolved)
    patterns = []
    for path in kept:
        relative = _relative(root_path.resolve(), path)
        patterns.append("**" if relative == "." else f"{relative}/**")
    return patterns


def _pyproject(path: Path) -> Path | None:
    candidate = path / PYPROJECT_TOML
    return candidate if candidate.exists() else None


def python_base_package_version(
    pyproject: Path | None, base_package: str, version_file: Path | None
) -> str:
    """Return the version a python component pins its base package to.

    :param pyproject: The component's ``pyproject.toml``, if it has one.
    :param base_package: Name of the base package.
    :param version_file: File holding the version when ``pyproject.toml``
        does not pin it.
    :returns: The version, or an empty string when neither pins it.
    """
    version = ""
    if pyproject and base_package:
        version = pyproject_utils.current_base_package(pyproject, base_package) or ""
    if not version and version_file and version_file.exists():
        version = version_file.read_text().strip()
    return version


def node_base_package_version(
    component_type: str, path: Path, base_package: str
) -> str:
    """Return the version a node component uses of its base package.

    :param component_type: Canonical component type.
    :param path: Workspace root of the component.
    :param base_package: Name of the base package.
    :returns: The version, or an empty string when nothing records it.
    """
    if not base_package:
        return ""
    if component_type == "node-aurora":
        version = frontend_utils.config_dependency_version(path, base_package)
        if version:
            return version
    return frontend_utils.package_version(path, base_package) or ""


def _members(package_tables: list, name: str) -> list[str]:
    """Return the names of the packages that list a component.

    :param package_tables: The raw ``[[package]]`` entries.
    :param name: Component name.
    :returns: Package names, in document order.
    """
    return [
        str(table.get("name", ""))
        for table in package_tables
        if name in (table.get("components", None) or [])
    ]


def build_explicit(
    root_path: Path,
    component_tables: list,
    package_tables: list,
    packages: list[t.Package],
    prefix: str,
) -> list[t.Component]:
    """Build the components a file declares.

    :param root_path: Repository root.
    :param component_tables: The raw ``[[component]]`` entries, already checked.
    :param package_tables: The raw ``[[package]]`` entries.
    :param packages: The packages built from those entries.
    :param prefix: ``[repository] container_images_prefix``.
    :returns: The components, in document order.
    """
    by_name = {package.name: package for package in packages}
    components = []
    for table in component_tables:
        name = str(table["name"])
        component_type = t.PACKAGE_TYPE_ALIASES.get(str(table["type"]), table["type"])
        path = (root_path / str(table["path"])).resolve()
        base_package = str(
            table.get("base_package", "")
            or t.DEFAULT_BASE_PACKAGES.get(component_type, "")
        )
        members = _members(package_tables, name)
        member_paths = [by_name[member].path for member in members if member in by_name]
        component: dict[str, Any] = {
            "name": name,
            "type": component_type,
            "path": path,
            "base_package": base_package,
            "packages": members,
            "changelog_package": str(table.get("changelog_package", "") or ""),
            "image_name": image_name(prefix, name),
            "watch_paths": watch_paths(root_path, [path, *member_paths]),
        }
        if t.PACKAGE_FAMILIES[component_type] == t.FAMILY_PYTHON:
            pyproject = _pyproject(path)
            version_file = path / str(
                table.get("base_package_version_file", "")
                or DEFAULT_BASE_PACKAGE_VERSION_FILE
            )
            component["pyproject"] = pyproject
            component["base_package_version_file"] = version_file
            component["managed_by_uv"] = bool(
                pyproject and pyproject_utils.managed_by_uv(pyproject)
            )
            component["base_package_version"] = python_base_package_version(
                pyproject, base_package, version_file
            )
        else:
            component["base_package_version"] = node_base_package_version(
                component_type, path, base_package
            )
            if component_type == "node-volto":
                component["volto_version"] = (
                    frontend_utils.package_version(path, "@plone/volto") or ""
                )
        components.append(t.Component(**component))
    return components


def implicit_pyproject(root_path: Path, package_path: Path) -> Path | None:
    """Return the ``pyproject.toml`` an implicit backend component edits.

    The repository root is tried first, then the package path: the lookup
    ``deps`` commands have always made.

    :param root_path: Repository root.
    :param package_path: Path of the primary python package.
    :returns: The file, or ``None`` when neither place has one.
    """
    return _pyproject(root_path) or _pyproject(package_path)


def derive_implicit(
    root_path: Path,
    packages: list[t.Package],
    backend: t.BackendPackage,
    frontend: t.FrontendPackage,
    prefix: str,
) -> list[t.Component]:
    """Derive the components of a file that declares none.

    :param root_path: Repository root.
    :param packages: Every package of the file.
    :param backend: The primary python package, or its disabled placeholder.
    :param frontend: The primary node package, or its disabled placeholder.
    :param prefix: ``[repository] container_images_prefix``.
    :returns: ``backend`` and ``frontend``, for each family that has a package.
    """
    components = []
    if backend.enabled:
        name = IMPLICIT_NAMES[t.FAMILY_PYTHON]
        members = [p for p in packages if p.family == t.FAMILY_PYTHON and p.enabled]
        components.append(
            t.Component(
                name=name,
                type=backend.type or "python-plone",
                path=backend.path,
                base_package=backend.base_package,
                base_package_version=backend.base_package_version or "",
                packages=[member.name for member in members],
                image_name=image_name(prefix, name),
                watch_paths=watch_paths(
                    root_path, [backend.path, *(m.path for m in members)]
                ),
                implicit=True,
                managed_by_uv=backend.managed_by_uv,
                pyproject=implicit_pyproject(root_path, backend.path),
                base_package_version_file=(
                    backend.path / DEFAULT_BASE_PACKAGE_VERSION_FILE
                ),
            )
        )
    if frontend.enabled:
        name = IMPLICIT_NAMES[t.FAMILY_NODE]
        members = [p for p in packages if p.family == t.FAMILY_NODE and p.enabled]
        path = frontend_root(root_path, frontend.path)
        components.append(
            t.Component(
                name=name,
                type=frontend.type or "node-volto",
                path=path,
                base_package=frontend.base_package,
                base_package_version=frontend.base_package_version or "",
                volto_version=frontend.volto_version or "",
                packages=[member.name for member in members],
                changelog_package=frontend.name,
                image_name=image_name(prefix, name),
                watch_paths=watch_paths(root_path, [path, *(m.path for m in members)]),
                implicit=True,
            )
        )
    return components


def alias_component(components: list[t.Component], family: str) -> t.Component | None:
    """Return the component ``settings.backend`` or ``settings.frontend`` reports.

    :param components: The repository's components.
    :param family: Family of the alias.
    :returns: The component named ``backend`` / ``frontend``; else the first
        python component, or the first ``node-volto`` one, then the first node
        one; ``None`` when the family has no component.
    """
    name = IMPLICIT_NAMES[family]
    for component in components:
        if component.name == name and component.family == family:
            return component
    if family == t.FAMILY_NODE:
        for component in components:
            if component.type == "node-volto":
                return component
    for component in components:
        if component.family == family:
            return component
    return None
