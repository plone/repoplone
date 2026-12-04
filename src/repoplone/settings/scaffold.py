"""Write a first specification 2 ``repository.toml`` from what a repository holds.

The folder tree below the root is read for ``pyproject.toml`` and ``package.json``
files. Each Python package and each Node package found becomes a ``[[package]]``
table. A ``towncrier.toml`` at the root turns on ``[repository.towncrier]``.

Folders that never hold a package of their own are skipped: hidden folders,
``node_modules``, virtual environments, build outputs, the Volto checkout that
mrs-developer puts in a frontend, and workspace roots, which hold packages
rather than being one.

Only ``repository.toml`` is written. The files it names may not exist yet; the
notes returned with the file say which ones to create.
"""

from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from tomlkit.exceptions import TOMLKitError

import json
import os
import re
import tomlkit


#: Folder names that never hold a package of the repository.
SKIPPED_FOLDERS: frozenset[str] = frozenset({
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
})

#: Changelog names, in the order they are looked for in a folder.
CHANGELOG_NAMES: tuple[str, ...] = ("CHANGELOG.md", "CHANGES.md")

#: Default changelog of the repository and of a package, when none exists yet.
DEFAULT_CHANGELOG = "CHANGELOG.md"

VERSION_FILE = "version.txt"
TOWNCRIER_FILE = "towncrier.toml"
MRS_FILE = "mrs.developer.json"
PYTHON_MANIFEST = "pyproject.toml"
NODE_MANIFEST = "package.json"
PNPM_WORKSPACE = "pnpm-workspace.yaml"

#: The Plone base package that makes a Python package a ``python-plone``.
PLONE_BASE_PACKAGE = "products-cmfplone"

#: Node dependencies that name the base package of a node type.
NODE_BASE_PACKAGES: dict[str, str] = {
    "@plone/aurora": "node-aurora",
    "@plone/volto": "node-volto",
}

DEPENDENCY_SECTIONS: tuple[str, ...] = (
    "dependencies",
    "devDependencies",
    "peerDependencies",
)

REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


class ScaffoldError(Exception):
    """Raised when the repository cannot be described without a decision."""


@dataclass(frozen=True)
class FoundPackage:
    """A package found in the repository, ready to be written as a table.

    :param type: Canonical package type.
    :param name: Distribution name on PyPI, or package name on npm.
    :param path: Folder of the package, relative to the root, in POSIX form.
    :param changelog: Changelog of the package, relative to the root.
    :param changelog_exists: Whether that changelog is already in place.
    """

    type: str
    name: str
    path: str
    changelog: str
    changelog_exists: bool


@dataclass
class Scaffold:
    """The file to write, and what the person has to do next.

    :param text: The content of ``repository.toml``.
    :param notes: Messages for the person, one per thing to create or check.
    """

    text: str
    notes: list[str] = field(default_factory=list)


def _posix(path: Path, root: Path) -> str:
    """Return a path relative to the root, in POSIX form, ``.`` for the root.

    :param path: Path inside the root.
    :param root: Repository root.
    :returns: The relative path.
    """
    relative = path.relative_to(root).as_posix()
    return relative or "."


def _join(folder: str, name: str) -> str:
    """Join a folder and a file name, both relative to the root.

    :param folder: Folder, ``.`` for the root.
    :param name: File name.
    :returns: The joined path.
    """
    return name if folder == "." else f"{folder}/{name}"


def _find_changelog(folder: Path, root: Path, default: str) -> tuple[str, bool]:
    """Return the changelog of a folder, or the default name when it has none.

    :param folder: Folder to look in.
    :param root: Repository root.
    :param default: Name to write when no changelog exists, relative to the folder.
    :returns: The changelog relative to the root, and whether it exists.
    """
    for name in CHANGELOG_NAMES:
        if (folder / name).is_file():
            return _join(_posix(folder, root), name), True
    return _join(_posix(folder, root), default), False


def _mrs_outputs(folder: Path) -> set[Path]:
    """Return the folders a ``mrs.developer.json`` in a folder checks out.

    :param folder: Folder that may hold the file.
    :returns: Resolved paths of the checkouts; empty when there is no file.
    """
    manifest = folder / MRS_FILE
    if not manifest.is_file():
        return set()
    try:
        data = json.loads(manifest.read_text())
    except (OSError, ValueError):
        return set()
    outputs: set[Path] = set()
    for entry in data.values() if isinstance(data, dict) else []:
        output = entry.get("output") if isinstance(entry, dict) else None
        if isinstance(output, str) and output.strip() not in ("", ".", "./"):
            outputs.add((folder / output).resolve())
    return outputs


def _skipped_child(folder: Path, name: str) -> bool:
    """Return whether a subfolder of a folder is left out of the search.

    :param folder: Folder being walked.
    :param name: Name of the subfolder.
    :returns: ``True`` for hidden folders, build and environment folders, and
        the Volto checkout of mrs-developer.
    """
    if name.startswith(".") or name in SKIPPED_FOLDERS:
        return True
    if name == "core" and (folder / MRS_FILE).is_file():
        return True
    return (folder / name).resolve() in _mrs_outputs(folder)


def _inside_mrs_folder(folder: Path, root: Path) -> bool:
    """Return whether a folder sits below a ``mrs.developer.json``.

    :param folder: Folder of the package.
    :param root: Repository root.
    :returns: ``True`` when the folder or one of its parents up to the root holds
        the file.
    """
    for candidate in (folder, *folder.parents):
        if (candidate / MRS_FILE).is_file():
            return True
        if candidate == root:
            break
    return False


def _python_package(folder: Path, root: Path) -> FoundPackage | None:
    """Return the Python package of a folder, if its ``pyproject.toml`` declares one.

    :param folder: Folder holding the manifest.
    :param root: Repository root.
    :returns: The package, or ``None`` when the manifest has no ``[project]`` name.
    :raises ScaffoldError: If the manifest is not valid TOML.
    """
    manifest = folder / PYTHON_MANIFEST
    try:
        data = tomlkit.parse(manifest.read_text()).unwrap()
    except TOMLKitError as exc:
        raise ScaffoldError(
            f"{_join(_posix(folder, root), PYTHON_MANIFEST)} is not valid TOML: {exc}"
        ) from exc
    project = data.get("project", {})
    name = project.get("name", "") if isinstance(project, dict) else ""
    if not name:
        return None
    dependencies = project.get("dependencies", []) or []
    names = set()
    for requirement in dependencies:
        match = REQUIREMENT_NAME.match(str(requirement))
        if match:
            names.add(re.sub(r"[-_.]+", "-", match.group(1)).lower())
    package_type = "python-plone" if PLONE_BASE_PACKAGE in names else "python"
    changelog, exists = _find_changelog(folder, root, DEFAULT_CHANGELOG)
    return FoundPackage(
        type=package_type,
        name=str(name),
        path=_posix(folder, root),
        changelog=changelog,
        changelog_exists=exists,
    )


def _node_package(folder: Path, root: Path) -> FoundPackage | None:
    """Return the Node package of a folder, if its ``package.json`` declares one.

    A workspace root is not a package: it holds the packages. It is recognised by
    a ``workspaces`` key or by a ``pnpm-workspace.yaml`` beside it.

    :param folder: Folder holding the manifest.
    :param root: Repository root.
    :returns: The package, or ``None`` for a workspace root or a manifest without a
        name.
    :raises ScaffoldError: If the manifest is not valid JSON.
    """
    manifest = folder / NODE_MANIFEST
    try:
        data = json.loads(manifest.read_text())
    except ValueError as exc:
        raise ScaffoldError(
            f"{_join(_posix(folder, root), NODE_MANIFEST)} is not valid JSON: {exc}"
        ) from exc
    if not isinstance(data, dict):
        return None
    if "workspaces" in data or (folder / PNPM_WORKSPACE).is_file():
        return None
    name = data.get("name", "")
    if not name:
        return None
    dependencies: set[str] = set()
    for section in DEPENDENCY_SECTIONS:
        values = data.get(section, {})
        if isinstance(values, dict):
            dependencies.update(values)
    package_type = next(
        (NODE_BASE_PACKAGES[dep] for dep in NODE_BASE_PACKAGES if dep in dependencies),
        "",
    )
    if not package_type:
        package_type = "node-volto" if _inside_mrs_folder(folder, root) else "node"
    changelog, exists = _find_changelog(folder, root, DEFAULT_CHANGELOG)
    return FoundPackage(
        type=package_type,
        name=str(name),
        path=_posix(folder, root),
        changelog=changelog,
        changelog_exists=exists,
    )


def find_packages(root: Path) -> list[FoundPackage]:
    """Return the Python and Node packages below a root, in path order.

    :param root: Repository root.
    :returns: The packages, sorted by path.
    :raises ScaffoldError: If a folder holds both a Python and a Node package, or
        a manifest cannot be read.
    """
    packages: list[FoundPackage] = []
    for folder, dirnames, filenames in os.walk(root):
        here = Path(folder)
        dirnames[:] = sorted(
            name for name in dirnames if not _skipped_child(here, name)
        )
        found = []
        if PYTHON_MANIFEST in filenames:
            python = _python_package(here, root)
            if python is not None:
                found.append(python)
        if NODE_MANIFEST in filenames:
            node = _node_package(here, root)
            if node is not None:
                found.append(node)
        if len(found) > 1:
            raise ScaffoldError(
                f"{_posix(here, root)} holds both a Python and a Node package, "
                "and a package is identified by its path. Declare the packages "
                "by hand in repository.toml."
            )
        packages.extend(found)
    return sorted(packages, key=lambda package: (package.path != ".", package.path))


def _quote(value: str) -> str:
    """Return a TOML basic string.

    :param value: The text.
    :returns: The text in double quotes, escaped.
    """
    return json.dumps(value, ensure_ascii=False)


def build(root: Path) -> Scaffold:
    """Describe a repository as a specification 2 ``repository.toml``.

    :param root: Repository root, the folder the file is written in.
    :returns: The file text and the notes to print after it.
    :raises ScaffoldError: If the repository cannot be described without a choice
        made by hand.
    """
    notes: list[str] = []
    packages = find_packages(root)
    changelog, changelog_exists = _find_changelog(root, root, DEFAULT_CHANGELOG)
    if not changelog_exists:
        notes.append(
            f"Create {changelog}: the repository changelog does not exist yet."
        )
    version_exists = (root / VERSION_FILE).is_file()
    if not version_exists:
        notes.append(
            f"Create {VERSION_FILE} with the repository version: "
            "repository.toml points at it, and repoplone reads it on every command."
        )
    for package in packages:
        if not package.changelog_exists:
            notes.append(f"Create {package.changelog} for {package.name}.")
    lines = [
        'spec_version = "2"',
        "",
        "[repository]",
        f"name = {_quote(root.name)}",
        f"changelog = {_quote(changelog)}",
        f'version = "{VERSION_FILE}"',
    ]
    if (root / TOWNCRIER_FILE).is_file():
        lines.extend(["", "[repository.towncrier]", f'settings = "{TOWNCRIER_FILE}"'])
    for package in packages:
        lines.extend([
            "",
            "[[package]]",
            f"type = {_quote(package.type)}",
            f"name = {_quote(package.name)}",
            f"path = {_quote(package.path)}",
            f"changelog = {_quote(package.changelog)}",
            "",
            "[package.publishing]",
            # Nothing is published until a mode is chosen.
            'mode = "none"',
        ])
    text = "\n".join(lines) + "\n"
    tomlkit.parse(text)
    return Scaffold(text=text, notes=notes)
