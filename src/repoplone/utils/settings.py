from dataclasses import asdict
from dataclasses import is_dataclass
from pathlib import Path
from pathlib import PosixPath
from repoplone import _types as t
from repoplone.utils import _order as order_utils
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


#: Package keys that only have an effect without ``[[app]]`` tables.
_IMPLICIT_ONLY_PACKAGE_KEYS = ("primary", "base_package")


def package_apps(settings: t.RepositorySettings, package: t.Package) -> dict:
    """Return the apps of a package, under both of their names.

    ``components`` is the deprecated name of ``apps``. Workflows written for
    the first 2.0 pre-releases read it, so every output that lists the apps
    of a package repeats them under it until repoplone 2.0 is released.

    :param settings: Repository settings.
    :param package: The package.
    :returns: ``apps`` and ``components``, the same list of app names.
    """
    names = [app.name for app in settings.apps_of(package.name)]
    return {"apps": names, "components": list(names)}


def _explicit_package(settings: t.RepositorySettings, package: t.Package) -> dict:
    """Return a package as dumped by a file that declares apps.

    ``primary`` and ``base_package`` have no effect there: the base package
    comes from the app. Membership is listed on the package instead.

    :param settings: Repository settings.
    :param package: The package to dump.
    :returns: The package as a dictionary.
    """
    entry = asdict(package)
    for key in _IMPLICIT_ONLY_PACKAGE_KEYS:
        entry.pop(key, None)
    entry.update(package_apps(settings, package))
    return entry


def settings_to_dict(settings: t.RepositorySettings) -> dict[str, Any]:
    """Recursevely convert the settings object to a dictionary.

    In a file with ``[[app]]`` tables, each package lists its apps
    and drops the keys that no longer apply to it.

    :param settings: Repository settings.
    :returns: The settings as a dictionary.
    """
    data = asdict(settings)
    if settings.explicit_apps:
        data["packages"] = [
            _explicit_package(settings, package) for package in settings.packages
        ]
    # Deprecated name of ``apps``, kept until repoplone 2.0 is released.
    data["components"] = data["apps"]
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


def apps_summary(settings: t.RepositorySettings) -> list[dict[str, Any]]:
    """Return what CI needs to know about each app.

    :param settings: Repository settings.
    :returns: One entry per app, with paths relative to the root.
    """
    return [
        {
            "name": app.name,
            "type": app.type,
            "path": _relative(settings, app.path),
            "base_package": app.base_package,
            "base_package_version": app.base_package_version,
            "volto_version": app.volto_version,
            "image_name": app.image_name,
            "packages": list(app.packages),
            "watch_paths": list(app.watch_paths),
        }
        for app in settings.apps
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
            **package_apps(settings, package),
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
    """Return the app whose workspace packs a package, or ``None``.

    :param settings: Repository settings.
    :param package: Package to look up.
    :returns: The name, path and type of the package's first app.
    """
    apps = settings.apps_of(package.name)
    if not apps:
        return None
    first = apps[0]
    return {
        "name": first.name,
        "path": _relative(settings, first.path),
        "type": first.type,
    }


def package_listing(
    settings: t.RepositorySettings,
    types: list[str] | None = None,
    families: list[str] | None = None,
    apps: list[str] | None = None,
    publishing: list[str] | None = None,
    order: str = order_utils.ORDER_DOCUMENT,
) -> list[dict[str, Any]]:
    """Return the enabled packages that match every filter given.

    A filter given values keeps any package matching one of them. Filters
    combine: a package must match each filter that is set.

    The order applies to every enabled package before the filters, so a
    package still comes after one it depends on through a package the filters
    leave out.

    :param settings: Repository settings.
    :param types: Canonical package types to keep.
    :param families: Families to keep.
    :param apps: App names to keep.
    :param publishing: Publishing modes to keep.
    :param order: ``document``, or ``dependencies`` to put each package after
        the repository packages it depends on.
    :returns: One entry per package, in the order asked for.
    :raises DependencyCycleError: If ``dependencies`` order meets a cycle.
    """
    packages = [package for package in settings.packages if package.enabled]
    if order == order_utils.ORDER_DEPENDENCIES:
        packages = order_utils.dependency_order(packages)
    rows = []
    for package in packages:
        memberships = package_apps(settings, package)
        names = memberships["apps"]
        if types and package.type not in types:
            continue
        if families and package.family not in families:
            continue
        if apps and not set(names) & set(apps):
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
            **memberships,
            "workspace": _workspace(settings, package),
            "slug": slug_of(package.name),
        })
    return rows


def app_listing(
    settings: t.RepositorySettings,
    types: list[str] | None = None,
    families: list[str] | None = None,
    apps: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Return the apps that match every filter given.

    :param settings: Repository settings.
    :param types: Canonical app types to keep.
    :param families: Families to keep, by the family of the app type.
    :param apps: App names to keep.
    :returns: One entry per app, in document order.
    """
    rows = []
    for row in apps_summary(settings):
        family = t.PACKAGE_FAMILIES.get(row["type"], "")
        if types and row["type"] not in types:
            continue
        if families and family not in families:
            continue
        if apps and row["name"] not in apps:
            continue
        rows.append({**row, "family": family})
    return rows


def paths_filter(settings: t.RepositorySettings) -> str:
    """Return a ``dorny/paths-filter`` filter with one entry per app.

    :param settings: Repository settings.
    :returns: The filters, as YAML.
    """
    lines = []
    for app in settings.apps:
        lines.append(f"{app.name}:")
        lines.extend(f"  - '{pattern}'" for pattern in app.watch_paths)
    return "\n".join(lines)


def github_outputs(settings: t.RepositorySettings) -> list[str]:
    """Return the lines to append to ``$GITHUB_OUTPUT``.

    :param settings: Repository settings.
    :returns: ``key=value`` lines, and the multi-line ``paths-filter``.
    """
    compact = (",", ":")
    summary = apps_summary(settings)
    apps = json.dumps(summary, separators=compact)
    # The same entries keyed by name, so a workflow reads one app without
    # knowing its position: ``fromJSON(...).backend.base_package_version``.
    by_name = json.dumps({row["name"]: row for row in summary}, separators=compact)
    packages = json.dumps(packages_summary(settings), separators=compact)
    lines = [
        f"apps={apps}",
        f"apps-by-name={by_name}",
        # Deprecated name of ``apps``, kept until repoplone 2.x is released.
        f"components={apps}",
        f"packages={packages}",
        f"image-name-prefix={settings.container_images_prefix}",
    ]
    for app in settings.apps:
        lines.append(f"{app.name}-version={app.base_package_version}")
        if app.type == "node-volto":
            lines.append(f"{app.name}-volto-version={app.volto_version}")
    lines.append(f"paths-filter<<{GITHUB_OUTPUT_DELIMITER}")
    lines.append(paths_filter(settings))
    lines.append(GITHUB_OUTPUT_DELIMITER)
    return lines
