"""Resolve the listing metadata of a repository and of each of its packages.

An external service builds add-on listings from this metadata. A package's
value comes from its ``[[package]]`` table in ``repository.toml``, else from
its manifest (``pyproject.toml`` or ``package.json``), else from
``[repository]``. ``media`` has no fallback. The ``repository.toml`` values
only override the manifest for the listing: the manifest stays the source for
PyPI and npm.
"""

from pathlib import Path
from repoplone import _types as t
from typing import Any

import json
import re
import tomllib


#: ``[project.urls]`` labels read as the documentation URL, normalized.
DOCUMENTATION_LABELS: tuple[str, ...] = ("documentation", "docs", "doc")

#: ``[project.urls]`` labels read as the issue tracker URL, normalized.
ISSUES_LABELS: tuple[str, ...] = (
    "issues",
    "issuetracker",
    "bugtracker",
    "bugs",
    "bugreports",
    "tracker",
)

#: Keys whose package value falls back to the manifest, then to the repository.
METADATA_KEYS: tuple[str, ...] = (
    "description",
    "documentation_url",
    "issues_url",
    "keywords",
)


def _label(label: str) -> str:
    """Return a ``[project.urls]`` label normalized for comparison.

    The labels are free text, so ``Bug Tracker`` and ``bug-tracker`` are the
    same label: lowercase, without spaces or punctuation.

    :param label: The label as written.
    :returns: The normalized label.
    """
    return re.sub(r"[^a-z0-9]", "", label.lower())


def _url(urls: dict, labels: tuple[str, ...]) -> str:
    """Return the first URL whose label is one of the given labels.

    :param urls: The ``[project.urls]`` table.
    :param labels: Normalized labels, in order of preference.
    :returns: The URL, or an empty string.
    """
    by_label = {_label(str(key)): str(value) for key, value in urls.items()}
    for label in labels:
        if by_label.get(label):
            return by_label[label]
    return ""


def _strings(value: Any) -> list[str]:
    """Return a list of non-empty strings, or an empty list.

    :param value: A value read from a manifest.
    :returns: The strings it holds.
    """
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item)]


def python_manifest(path: Path) -> dict[str, Any]:
    """Return the listing metadata a ``pyproject.toml`` declares.

    :param path: The ``pyproject.toml`` file.
    :returns: The metadata keys it sets; empty when the file is missing.
    """
    if not path.is_file():
        return {}
    project = tomllib.loads(path.read_text()).get("project", {}) or {}
    urls = project.get("urls", {}) or {}
    return {
        "description": str(project.get("description", "") or ""),
        "documentation_url": _url(urls, DOCUMENTATION_LABELS),
        "issues_url": _url(urls, ISSUES_LABELS),
        "keywords": _strings(project.get("keywords", [])),
    }


def node_manifest(path: Path) -> dict[str, Any]:
    """Return the listing metadata a ``package.json`` declares.

    :param path: The ``package.json`` file.
    :returns: The metadata keys it sets; empty when the file is missing.
    """
    if not path.is_file():
        return {}
    data = json.loads(path.read_text())
    bugs = data.get("bugs", "")
    issues_url = bugs.get("url", "") if isinstance(bugs, dict) else bugs
    return {
        "description": str(data.get("description", "") or ""),
        "documentation_url": str(data.get("homepage", "") or ""),
        "issues_url": str(issues_url or ""),
        "keywords": _strings(data.get("keywords", [])),
    }


def manifest_metadata(package: t.Package) -> dict[str, Any]:
    """Return the listing metadata of a package's manifest.

    :param package: The package.
    :returns: The metadata keys the manifest sets; empty without a manifest.
    """
    if package.family == t.FAMILY_PYTHON:
        return python_manifest(package.path / "pyproject.toml")
    return node_manifest(package.path / "package.json")


def repository_metadata(settings: t.RepositorySettings) -> dict[str, Any]:
    """Return the listing metadata of the repository.

    :param settings: Repository settings.
    :returns: The name, and the metadata ``[repository]`` declares. The issue
        tracker falls back to the one derived from the git remote.
    """
    return {
        "name": settings.name,
        "description": settings.description,
        "documentation_url": settings.documentation_url,
        "issues_url": settings.issues_url,
        "keywords": list(settings.keywords),
    }


def _resolve(
    key: str, package: t.Package, manifest: dict, repository: dict
) -> str | list[str]:
    """Return a package's value for one key, after the fallbacks.

    :param key: One of :data:`METADATA_KEYS`.
    :param package: The package.
    :param manifest: The metadata of its manifest.
    :param repository: The metadata of the repository.
    :returns: The first value that is set. Keywords are replaced, not merged.
    """
    for value in (getattr(package, key), manifest.get(key), repository.get(key)):
        if value:
            return list(value) if key == "keywords" else str(value)
    return [] if key == "keywords" else ""


def package_metadata(
    settings: t.RepositorySettings, package: t.Package
) -> dict[str, Any]:
    """Return the resolved listing metadata of one package.

    :param settings: Repository settings.
    :param package: The package.
    :returns: Its identity, apps, publishing mode, and the resolved metadata.
    """
    manifest = manifest_metadata(package)
    repository = repository_metadata(settings)
    entry: dict[str, Any] = {
        "name": package.name,
        "type": package.type,
        "family": package.family,
        "version": package.version,
        "mode": package.publishing_mode,
        "index": package.publishing_index,
        "apps": [app.name for app in settings.apps_of(package.name)],
    }
    for key in METADATA_KEYS:
        entry[key] = _resolve(key, package, manifest, repository)
    entry["media"] = [
        {"url": item.url, "type": item.type, "caption": item.caption}
        for item in package.media
    ]
    return entry


def listing(
    settings: t.RepositorySettings, names: list[str] | None = None
) -> dict[str, Any]:
    """Return the listing metadata of the repository and of its packages.

    :param settings: Repository settings.
    :param names: Package names to keep; every enabled package when empty.
    :returns: ``repository`` and ``packages``, the packages in document order.
    """
    return {
        "repository": repository_metadata(settings),
        "packages": [
            package_metadata(settings, package)
            for package in settings.packages
            if package.enabled and (not names or package.name in names)
        ],
    }
