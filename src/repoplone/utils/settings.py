from dataclasses import asdict
from dataclasses import is_dataclass
from pathlib import Path
from pathlib import PosixPath
from repoplone import _types as t
from typing import Any

import json


def _serialize_value(value: Any) -> Any:
    if is_dataclass(value):
        value = _serialize_dict(asdict(value))  # type: ignore[arg-type]
    elif isinstance(value, dict):
        value = _serialize_dict(value)
    elif isinstance(value, tuple | set):
        value = list[value]
    elif isinstance(value, list):
        value = [_serialize_value(v) for v in value]
    elif isinstance(value, Path | PosixPath):
        value = str(value)
    elif callable(value):
        module = getattr(value, "__module__", "")
        qualname = getattr(value, "__qualname__", repr(value))
        value = f"{module}.{qualname}" if module else qualname
    return value


def _serialize_dict(data: dict) -> dict:
    for key, value in data.items():
        data[key] = _serialize_value(value)
    return data


#: Package keys that only have an effect without ``[[component]]`` tables.
_IMPLICIT_ONLY_PACKAGE_KEYS = ("primary", "base_package")


def _explicit_package(settings: t.RepositorySettings, package: t.Package) -> dict:
    """Return a package as dumped by a file that declares components.

    ``primary`` and ``base_package`` have no effect there: the base package
    comes from the component. Membership is listed on the package instead.

    :param settings: Repository settings.
    :param package: The package to dump.
    :returns: The package as a dictionary.
    """
    entry = asdict(package)
    for key in _IMPLICIT_ONLY_PACKAGE_KEYS:
        entry.pop(key, None)
    entry["components"] = [
        component.name for component in settings.components_of(package.name)
    ]
    return entry


def settings_to_dict(settings: t.RepositorySettings) -> dict[str, Any]:
    """Recursevely convert the settings object to a dictionary.

    In a file with ``[[component]]`` tables, each package lists its components
    and drops the keys that no longer apply to it.

    :param settings: Repository settings.
    :returns: The settings as a dictionary.
    """
    data = asdict(settings)
    if settings.explicit_components:
        data["packages"] = [
            _explicit_package(settings, package) for package in settings.packages
        ]
    return _serialize_dict(data)


#: Delimiter of the multi-line ``paths-filter`` output, in GitHub's
#: ``name<<DELIMITER`` syntax for ``$GITHUB_OUTPUT``.
GITHUB_OUTPUT_DELIMITER = "REPOPLONE_PATHS_FILTER"


def _relative(settings: t.RepositorySettings, path: Path) -> str:
    """Return a path relative to the repository root, in POSIX form."""
    try:
        return path.relative_to(settings.root_path).as_posix() or "."
    except ValueError:
        return path.as_posix()


def components_summary(settings: t.RepositorySettings) -> list[dict[str, Any]]:
    """Return what CI needs to know about each component.

    :param settings: Repository settings.
    :returns: One entry per component, with paths relative to the root.
    """
    return [
        {
            "name": component.name,
            "type": component.type,
            "path": _relative(settings, component.path),
            "base_package": component.base_package,
            "base_package_version": component.base_package_version,
            "volto_version": component.volto_version,
            "image_name": component.image_name,
            "packages": list(component.packages),
            "watch_paths": list(component.watch_paths),
        }
        for component in settings.components
    ]


def packages_summary(settings: t.RepositorySettings) -> list[dict[str, Any]]:
    """Return what CI needs to know about each package.

    :param settings: Repository settings.
    :returns: One entry per package, with paths relative to the root.
    """
    return [
        {
            "name": package.name,
            "type": package.type,
            "family": package.family,
            "path": _relative(settings, package.path),
            "version": package.version,
            # No ``publish``: false for a trusted package read as "never
            # published". The mode tells how the package is published.
            "mode": package.publishing_mode,
            "index": package.publishing_index,
            "changelog": _relative(settings, package.changelog),
            "towncrier": _relative(settings, package.towncrier),
            "components": [
                component.name for component in settings.components_of(package.name)
            ],
        }
        for package in settings.packages
        if package.enabled
    ]


def slug_of(name: str) -> str:
    """Return a package name usable as an artifact name.

    :param name: Package name, such as ``@acme/volto-core``.
    :returns: The name without ``@``, with ``/`` replaced by ``-``.
    """
    return name.removeprefix("@").replace("/", "-")


def _workspace(settings: t.RepositorySettings, package: t.Package) -> dict | None:
    """Return the component whose workspace packs a package, or ``None``.

    :param settings: Repository settings.
    :param package: Package to look up.
    :returns: The name, path and type of the package's first component.
    """
    components = settings.components_of(package.name)
    if not components:
        return None
    first = components[0]
    return {
        "name": first.name,
        "path": _relative(settings, first.path),
        "type": first.type,
    }


def package_listing(
    settings: t.RepositorySettings,
    types: list[str] | None = None,
    families: list[str] | None = None,
    components: list[str] | None = None,
    publishing: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Return the enabled packages that match every filter given.

    A filter given values keeps any package matching one of them. Filters
    combine: a package must match each filter that is set.

    :param settings: Repository settings.
    :param types: Canonical package types to keep.
    :param families: Families to keep.
    :param components: Component names to keep.
    :param publishing: Publishing modes to keep.
    :returns: One entry per package, in document order.
    """
    rows = []
    for package in settings.packages:
        if not package.enabled:
            continue
        names = [component.name for component in settings.components_of(package.name)]
        if types and package.type not in types:
            continue
        if families and package.family not in families:
            continue
        if components and not set(names) & set(components):
            continue
        if publishing and package.publishing_mode not in publishing:
            continue
        rows.append({
            "name": package.name,
            "type": package.type,
            "family": package.family,
            "path": _relative(settings, package.path),
            "version": package.version,
            "mode": package.publishing_mode,
            "index": package.publishing_index,
            "components": names,
            "workspace": _workspace(settings, package),
            "slug": slug_of(package.name),
        })
    return rows


def component_listing(
    settings: t.RepositorySettings,
    types: list[str] | None = None,
    families: list[str] | None = None,
    components: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Return the components that match every filter given.

    :param settings: Repository settings.
    :param types: Canonical component types to keep.
    :param families: Families to keep, by the family of the component type.
    :param components: Component names to keep.
    :returns: One entry per component, in document order.
    """
    rows = []
    for row in components_summary(settings):
        family = t.PACKAGE_FAMILIES.get(row["type"], "")
        if types and row["type"] not in types:
            continue
        if families and family not in families:
            continue
        if components and row["name"] not in components:
            continue
        rows.append({**row, "family": family})
    return rows


def paths_filter(settings: t.RepositorySettings) -> str:
    """Return a ``dorny/paths-filter`` filter with one entry per component.

    :param settings: Repository settings.
    :returns: The filters, as YAML.
    """
    lines = []
    for component in settings.components:
        lines.append(f"{component.name}:")
        lines.extend(f"  - '{pattern}'" for pattern in component.watch_paths)
    return "\n".join(lines)


def github_outputs(settings: t.RepositorySettings) -> list[str]:
    """Return the lines to append to ``$GITHUB_OUTPUT``.

    :param settings: Repository settings.
    :returns: ``key=value`` lines, and the multi-line ``paths-filter``.
    """
    compact = (",", ":")
    components = json.dumps(components_summary(settings), separators=compact)
    packages = json.dumps(packages_summary(settings), separators=compact)
    lines = [
        f"components={components}",
        f"packages={packages}",
        f"image-name-prefix={settings.container_images_prefix}",
    ]
    for component in settings.components:
        lines.append(f"{component.name}-version={component.base_package_version}")
        if component.type == "node-volto":
            lines.append(f"{component.name}-volto-version={component.volto_version}")
    lines.append(f"paths-filter<<{GITHUB_OUTPUT_DELIMITER}")
    lines.append(paths_filter(settings))
    lines.append(GITHUB_OUTPUT_DELIMITER)
    return lines
