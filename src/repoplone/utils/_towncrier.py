"""Resolve the ``towncrier`` table of a specification 2 ``repository.toml``.

The same table is accepted in two places: ``[repository.towncrier]``, for the
news fragments of the repository as a whole, and inside each ``[[package]]``.
Both take ``settings`` and ``section``. Only the defaults differ:

- In a package, the whole table is optional. ``settings`` defaults to the
  file towncrier itself would pick in the package path, and ``section`` to the
  package name.
- In the repository, the table is opt-in: present means enabled. Its
  ``settings`` defaults to ``towncrier.toml`` and its ``section`` to
  ``Project``, the values every generated repository writes.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any


#: Keys a ``towncrier`` table accepts, in either location.
KEYS: tuple[str, ...] = ("settings", "section")

#: Files towncrier looks for in a directory, in the order it tries them.
CONFIG_FILENAMES: tuple[str, ...] = ("towncrier.toml", "pyproject.toml")

#: Default settings file of ``[repository.towncrier]``.
REPOSITORY_SETTINGS = "towncrier.toml"

#: Default changelog heading of ``[repository.towncrier]``.
REPOSITORY_SECTION = "Project"

#: Spec 1 keys that the ``towncrier`` table replaces, with their new spelling.
LEGACY_PACKAGE_KEYS: dict[str, str] = {
    "towncrier_settings": "towncrier.settings",
    "section": "towncrier.section",
}


def table_errors(raw: Any, location: str) -> list[str]:
    """Return what is wrong with a ``towncrier`` table, if anything.

    :param raw: The value found under the ``towncrier`` key.
    :param location: Where the table was found, for the messages.
    :returns: One message per problem; empty when the table is valid.
    """
    if not isinstance(raw, Mapping):
        return [
            f"{location} towncrier must be a table, with the keys {' and '.join(KEYS)}."
        ]
    errors: list[str] = []
    for key in raw:
        if key == "enabled":
            errors.append(
                f"{location} towncrier.enabled is not part of spec 2: the "
                "table being present turns it on. Remove the key, or the "
                "whole table to turn it off."
            )
        elif key not in KEYS:
            errors.append(
                f"{location} towncrier has an unknown key {key!r}. "
                f"Use {' or '.join(KEYS)}."
            )
    for key in KEYS:
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, str) or not value.strip():
            errors.append(
                f"{location} towncrier.{key} must be a non-empty string, not {value!r}."
            )
    return errors


def default_package_settings(package_path: Path) -> Path:
    """Return the towncrier settings file of a package without an explicit one.

    Mirrors towncrier's own lookup: ``towncrier.toml`` wins over
    ``pyproject.toml``. When neither exists, ``towncrier.toml`` is returned, so
    the sanity check names the file it expected.

    :param package_path: Absolute path of the package.
    :returns: The settings file.
    """
    for filename in CONFIG_FILENAMES:
        candidate = package_path / filename
        if candidate.exists():
            return candidate.resolve()
    return (package_path / CONFIG_FILENAMES[0]).resolve()


def package_settings(root_path: Path, package_path: Path, raw: Any) -> Path:
    """Return the towncrier settings file of a package.

    :param root_path: Repository root, which ``settings`` is relative to.
    :param package_path: Absolute path of the package.
    :param raw: The package's ``towncrier`` table, or ``None``.
    :returns: The settings file.
    """
    settings = (raw or {}).get("settings", "")
    if settings:
        return (root_path / str(settings)).resolve()
    return default_package_settings(package_path)


def package_section(raw: Any) -> str:
    """Return the explicit changelog heading of a package.

    :param raw: The package's ``towncrier`` table, or ``None``.
    :returns: The heading, or an empty string so the package name applies.
    """
    return str((raw or {}).get("section", "") or "")


def repository_section(root_path: Path, raw: Any) -> tuple[Path, str] | None:
    """Return the repository-level towncrier settings file and heading.

    :param root_path: Repository root.
    :param raw: The ``[repository.towncrier]`` table, or ``None`` when absent.
    :returns: The settings file and heading, or ``None`` when the table is
        absent.
    """
    if raw is None:
        return None
    settings = str(raw.get("settings", "") or REPOSITORY_SETTINGS)
    section = str(raw.get("section", "") or REPOSITORY_SECTION)
    return (root_path / settings).resolve(), section
