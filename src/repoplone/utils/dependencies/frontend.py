from functools import cache
from pathlib import Path
from repoplone import _types as t
from repoplone.utils import versions as v_utils
from repoplone.utils._path import frontend_root
from typing import Any

import json
import re
import yaml


_PATTERN = re.compile(r"^(?P<package>@?[^@]*)@(?P<version>.*)$")

PNPM_WORKSPACE = "pnpm-workspace.yaml"


def _load_mrs_developer(frontend_path: Path) -> dict[str, t.MrsDeveloperEntry]:
    """Load mrs.developer.json file."""
    mrs_developer_path = frontend_path / "mrs.developer.json"
    data = _load_json_file(mrs_developer_path)
    return data


def _save_mrs_developer(frontend_path: Path, data: dict[str, t.MrsDeveloperEntry]):
    """Save mrs.developer.json file."""
    mrs_developer_path = frontend_path / "mrs.developer.json"
    _save_json_file(data, mrs_developer_path)


def _get_entry_mrs_developer(
    data: dict[str, t.MrsDeveloperEntry], package_name: str
) -> t.MrsDeveloperEntry:
    """Get package entry from mrs.developer.json data."""
    for entry in data.values():
        if entry.get("package") == package_name:
            return entry
    raise ValueError(
        f"No entry found in mrs.developer.json for package '{package_name}'"
    )


def _parse_dependencies(data: dict) -> dict[str, str]:
    """Return the current package dependencies."""
    dependencies = {}
    raw_dependencies = data.get("packages", {})
    for key in raw_dependencies:
        match = re.match(_PATTERN, key)
        if match:
            package = match.groupdict()["package"]
            version = match.groupdict()["version"]
            dependencies[package] = version
    return dependencies


def _load_lockfile(lock_path: Path) -> list[dict]:
    """Return every YAML document of a ``pnpm-lock.yaml``.

    When a workspace has ``configDependencies``, pnpm writes the lockfile as
    two documents: the first records the config dependencies, the second is
    the usual lockfile. A single-document lockfile is a list of one.

    :param lock_path: Path to ``pnpm-lock.yaml``.
    :returns: The documents, skipping empty ones.
    """
    documents = yaml.safe_load_all(lock_path.read_text())
    return [document for document in documents if isinstance(document, dict)]


@cache
def __get_project_dependencies(lock_path: Path) -> dict[str, str]:
    deps: dict[str, str] = {}
    for document in _load_lockfile(lock_path):
        deps.update(_parse_dependencies(document))
    return deps


def _parse_version_from_mrs_developer(
    checkout_entry: t.MrsDeveloperEntry, transform: bool = True
) -> str | None:
    """Parse version from mrs.developer.json."""
    version: str | None = checkout_entry.get("tag")
    if transform and version:
        version = v_utils.semver_from_tag(version)
    return version


def _get_version_from_mrs_developer(
    frontend_path: Path, package_name: str = "@plone/volto", transform: bool = True
) -> str | None:
    """Get package version from mrs.developer.json."""
    data = _load_mrs_developer(frontend_path=frontend_path)
    checkout_entry: t.MrsDeveloperEntry = _get_entry_mrs_developer(data, package_name)
    return _parse_version_from_mrs_developer(checkout_entry, transform=transform)


def get_core_tag(frontend_path: Path) -> str | None:
    """Return the raw ``@plone/volto`` checkout tag from mrs.developer.json.

    Unlike :func:`package_version`, the tag is returned verbatim (no semver
    normalization), as it is meant to be recorded as-is.
    """
    try:
        return _get_version_from_mrs_developer(
            frontend_path, package_name="@plone/volto", transform=False
        )
    except ValueError:
        return None


def package_version(frontend_path: Path, package_name: str) -> str | None:
    """Return the version of a package."""
    has_mrs_developer = (frontend_path / "mrs.developer.json").exists()
    if package_name == "@plone/volto":
        if not has_mrs_developer:
            return None
        return _get_version_from_mrs_developer(frontend_path, package_name=package_name)
    pnpm_lock = frontend_path / "pnpm-lock.yaml"
    if not pnpm_lock.exists():
        return None
    deps = __get_project_dependencies(pnpm_lock)
    if version := deps.get(package_name):
        return version
    if not has_mrs_developer:
        return None
    # Check if package is in mrs_developer.json
    version = _get_version_from_mrs_developer(frontend_path, package_name=package_name)
    return version


#: A config dependency is written as ``<version>``, or by some pnpm releases as
#: ``<version>+<integrity>``.
_CONFIG_DEPENDENCY_INTEGRITY = re.compile(r"\+sha\d+-.*$")


def _strip_integrity(value: Any) -> str:
    """Return the version of a ``configDependencies`` value.

    :param value: The value pnpm wrote.
    :returns: The version, without an integrity suffix.
    """
    return _CONFIG_DEPENDENCY_INTEGRITY.sub("", str(value or "")).strip()


def config_dependency_version(workspace: Path, package_name: str) -> str | None:
    """Return the version of a pnpm config dependency, such as ``@plone/aurora``.

    The pin in ``pnpm-workspace.yaml`` comes first: it is what
    ``pnpm add --config`` writes and what ``deps upgrade`` edits. The first
    document of ``pnpm-lock.yaml`` records the same dependency once installed,
    and is read when the workspace file has none.

    :param workspace: The workspace root.
    :param package_name: Name of the config dependency.
    :returns: The version, or ``None`` when neither file records it.
    """
    workspace_file = workspace / PNPM_WORKSPACE
    if workspace_file.exists():
        data = yaml.safe_load(workspace_file.read_text()) or {}
        pinned = (data.get("configDependencies") or {}).get(package_name)
        if version := _strip_integrity(pinned):
            return version
    lock_path = workspace / "pnpm-lock.yaml"
    if lock_path.exists():
        for document in _load_lockfile(lock_path):
            importer = (document.get("importers") or {}).get(".") or {}
            entry = (importer.get("configDependencies") or {}).get(package_name)
            if isinstance(entry, dict) and (locked := entry.get("version")):
                return _strip_integrity(locked)
    return None


def update_config_dependency(workspace: Path, package_name: str, version: str) -> bool:
    """Pin a pnpm config dependency in ``pnpm-workspace.yaml``.

    Does what ``pnpm add --config <package>@<version>`` does to the file,
    without running pnpm: the ``make <component>-install`` that follows an
    upgrade installs it. The line is edited in place, so the comments a
    workspace file carries survive. An integrity suffix is dropped, as pnpm
    accepts a plain version and recomputes it.

    :param workspace: The workspace root.
    :param package_name: Name of the config dependency.
    :param version: Version to pin.
    :returns: Whether the file changed.
    :raises ValueError: If the file does not pin the package.
    """
    workspace_file = workspace / PNPM_WORKSPACE
    if not workspace_file.exists():
        raise ValueError(f"No {PNPM_WORKSPACE} found in {workspace}")
    lines = workspace_file.read_text().splitlines(keepends=True)
    key = re.compile(
        r"^(?P<indent>\s+)(?P<quote>['\"]?)"
        + re.escape(package_name)
        + r"(?P=quote)\s*:\s*(?P<value>[^#\s]*)(?P<comment>[ \t]+#.*?)?[ \t]*"
        + r"(?P<eol>\r?\n?)$"
    )
    in_section = False
    for position, line in enumerate(lines):
        if not line.startswith((" ", "\t")) and line.strip():
            in_section = line.split("#", 1)[0].strip() == "configDependencies:"
            continue
        match = key.match(line) if in_section else None
        if not match:
            continue
        value = match["value"]
        quote = value[0] if value[:1] in ("'", '"') else ""
        current = _strip_integrity(value.strip("'\""))
        if current == version:
            return False
        lines[position] = (
            f"{match['indent']}{match['quote']}{package_name}{match['quote']}: "
            f"{quote}{version}{quote}{match['comment'] or ''}{match['eol']}"
        )
        workspace_file.write_text("".join(lines))
        return True
    raise ValueError(
        f"No configDependencies entry for {package_name!r} in {workspace_file}"
    )


def _load_json_file(path: Path) -> dict[str, Any]:
    """Load a JSON file and return its content as a dictionary."""
    return json.loads(path.read_text())


def _save_json_file(data: dict[str, Any], path: Path) -> None:
    """Write a dictionary to a JSON file, ending with a newline."""
    path.write_text(f"{json.dumps(data, indent=2)}\n")


def _update_version_mrs_developer(
    frontend_root_path: Path, package_name: str, version: str
) -> bool:
    """Update package version in mrs.developer.json.

    :param frontend_root_path: Workspace root holding ``mrs.developer.json``.
    :param package_name: Package whose checkout tag to update.
    :param version: New version.
    :returns: Whether the file changed.
    """
    data = _load_mrs_developer(frontend_path=frontend_root_path)
    checkout_entry: t.MrsDeveloperEntry = _get_entry_mrs_developer(data, package_name)
    current_version_raw = _parse_version_from_mrs_developer(
        checkout_entry, transform=False
    )
    current_version = _parse_version_from_mrs_developer(checkout_entry, transform=True)
    if current_version != version:
        if current_version_raw != current_version:
            # Use Python version format
            version = v_utils.convert_node_python_version(version)
        checkout_entry["tag"] = version
        _save_mrs_developer(frontend_root_path, data)
        return True
    return False


def update_core_tag_mrs_developer(frontend_root: Path, volto_version: str) -> bool:
    """Update the ``@plone/volto`` checkout tag in mrs.developer.json.

    Used to keep the Volto core checked out by mrs-developer aligned with the
    ``volto_version`` enforced by the distribution. Returns True when the file
    was changed.
    """
    data = _load_mrs_developer(frontend_path=frontend_root)
    try:
        entry = _get_entry_mrs_developer(data, "@plone/volto")
    except ValueError:
        return False
    if entry.get("tag") != volto_version:
        entry["tag"] = volto_version
        _save_mrs_developer(frontend_root, data)
        return True
    return False


def _lists_dependency(package_json_path: Path, package_name: str) -> bool:
    if not package_json_path.exists():
        return False
    return package_name in _load_json_file(package_json_path).get("dependencies", {})


def _update_version_package_json(
    package_json_paths: list[Path], package_name: str, version: str
) -> bool:
    """Pin a dependency in every ``package.json`` that lists it.

    :param package_json_paths: Files to update, in order.
    :param package_name: Dependency to pin.
    :param version: New version.
    :returns: Whether any file changed.
    :raises ValueError: If none of the files lists the dependency.
    """
    listing = [
        path for path in package_json_paths if _lists_dependency(path, package_name)
    ]
    if not listing:
        raise ValueError(f"No '{package_name}' entry found in package.json")
    changed = False
    for package_json_path in listing:
        data = _load_json_file(package_json_path)
        dependencies = data["dependencies"]
        if dependencies.get(package_name) != version:
            dependencies[package_name] = version
            _save_json_file(data, package_json_path)
            changed = True
    return changed


def _has_mrs_developer_entry(frontend_root_path: Path, package_name: str) -> bool:
    if not (frontend_root_path / "mrs.developer.json").exists():
        return False
    try:
        _get_version_from_mrs_developer(frontend_root_path, package_name=package_name)
    except ValueError:
        return False
    return True


def _has_config_dependency(workspace: Path, package_name: str) -> bool:
    workspace_file = workspace / PNPM_WORKSPACE
    if not workspace_file.exists():
        return False
    data = yaml.safe_load(workspace_file.read_text()) or {}
    return package_name in (data.get("configDependencies") or {})


def update_base_package(
    settings: t.RepositorySettings,
    package_name: str,
    version: str,
    component: t.Component | None = None,
) -> bool:
    """Pin a node component's base package to a version.

    The pin lives in one of three places, tried in order: a pnpm config
    dependency in ``pnpm-workspace.yaml`` (Aurora), the checkout tag in
    ``mrs.developer.json`` (Volto), or the ``dependencies`` of ``package.json``.

    For an implicit component, the ``package.json`` is the primary package's,
    as it always was. A declared component looks in its own ``package.json``
    and in those of its packages.

    :param settings: Repository settings.
    :param package_name: The base package.
    :param version: Version to pin.
    :param component: The component; the implicit frontend when unset.
    :returns: Whether a file changed.
    :raises ValueError: If no file pins the base package.
    """
    if component is None or component.implicit:
        workspace = (
            component.path
            if component is not None
            else frontend_root(settings.root_path, settings.frontend.path)
        )
        package_jsons = [settings.frontend.path / "package.json"]
    else:
        workspace = component.path
        members = [settings.package(name) for name in component.packages]
        package_jsons = [
            workspace / "package.json",
            *(member.path / "package.json" for member in members if member),
        ]
    if _has_config_dependency(workspace, package_name):
        return update_config_dependency(workspace, package_name, version)
    if _has_mrs_developer_entry(workspace, package_name):
        return _update_version_mrs_developer(workspace, package_name, version)
    return _update_version_package_json(package_jsons, package_name, version)
