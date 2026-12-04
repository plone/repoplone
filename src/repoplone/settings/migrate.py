"""Rewrite a specification 1 ``repository.toml`` into specification 2.

The rewrite goes through tomlkit rather than a ``tomllib`` load and re-dump, so
comments, key order and formatting survive it. A configuration file is
something a person reads, and losing their comments to a migration is a poor
trade for a slightly simpler implementation.
"""

from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from repoplone import _types as t
from repoplone.exceptions import RepoPloneException
from repoplone.release.steps import RENAMED_STEPS
from typing import Any

import tomlkit


SETTINGS_FILE = "repository.toml"

#: Spec 1 component tables, mapped to the type their package becomes.
COMPONENT_TYPES: dict[str, str] = {
    "backend": "python-plone",
    "frontend": "node-volto",
}

#: Keys spec 2 dropped, as ``(table, key)`` pairs.
DROPPED_KEYS: tuple[tuple[str, str], ...] = (
    ("repository", "managed_by_uv"),
    ("backend", "path"),
    ("frontend", "path"),
)

#: Keys that never belonged on a package table.
DROPPED_PACKAGE_KEYS: tuple[str, ...] = ("enabled",)

#: Flat spec 1 package keys, mapped to their key in the ``towncrier`` table.
TOWNCRIER_PACKAGE_KEYS: dict[str, str] = {
    "towncrier_settings": "settings",
    "section": "section",
}


class MigrationError(RepoPloneException):
    """Raised when a ``repository.toml`` cannot be migrated."""


def _package_entries(document: tomlkit.TOMLDocument) -> list[tomlkit.items.Table]:
    """Return the ``[[package]]`` entries a spec 1 document becomes.

    :param document: Parsed ``repository.toml``.
    :returns: One table per component that declares a named package.
    """
    entries = []
    for component, package_type in COMPONENT_TYPES.items():
        section = document.get(component, None)
        if section is None:
            continue
        package = section.get("package", None)
        if package is None or not package.get("name", ""):
            continue
        entry = tomlkit.table()
        entry["type"] = package_type
        entry["primary"] = True
        for key, value in package.items():
            if key in DROPPED_PACKAGE_KEYS:
                continue
            if key in TOWNCRIER_PACKAGE_KEYS:
                _add_towncrier_key(entry, TOWNCRIER_PACKAGE_KEYS[key], value)
                continue
            entry[key] = value
        entries.append(entry)
    return entries


def _add_towncrier_key(entry: tomlkit.items.Table, key: str, value: object) -> None:
    """Write one key of a package's ``towncrier`` table, as a dotted key.

    ``towncrier.settings = ...`` keeps the setting next to the package's other
    keys, where a ``[package.towncrier]`` sub-table would move it below them.
    An empty value is left out, so the spec 2 default applies.

    :param entry: The ``[[package]]`` entry being built.
    :param key: Key inside the ``towncrier`` table.
    :param value: The spec 1 value.
    """
    if not str(value or "").strip():
        return
    entry.append(tomlkit.key(["towncrier", key]), value)


def _migrate_repository_towncrier(document: tomlkit.TOMLDocument) -> list[str]:
    """Rewrite ``[repository.towncrier]`` for spec 2.

    Spec 1 turned the table on only when it named a settings file; spec 2
    turns it on by being present. A spec 1 table without ``settings`` was
    therefore off, and is removed so it stays off. ``enabled`` is no longer
    part of the table.

    :param document: Parsed ``repository.toml``.
    :returns: One note per change.
    """
    repository = document.get("repository", None)
    if repository is None or "towncrier" not in repository:
        return []
    table = repository["towncrier"]
    if not str(table.get("settings", "") or "").strip():
        notes = [
            "Removed [repository.towncrier]: it named no settings file, so it "
            "was off. In spec 2 the table being present turns it on."
        ]
        if isinstance(table, tomlkit.items.Table):
            notes.extend(
                f"Dropped a comment that followed [repository.towncrier]: {comment}"
                for comment in _trailing_comments(table)
            )
        del repository["towncrier"]
        return notes
    if "enabled" in table:
        del table["enabled"]
        return ["Removed repository.towncrier.enabled"]
    return []


def _normalize_compose(document: tomlkit.TOMLDocument) -> bool:
    """Turn a bare ``compose`` string into a list.

    :param document: Parsed ``repository.toml``.
    :returns: Whether anything changed.
    """
    repository = document.get("repository", None)
    if repository is None:
        return False
    compose = repository.get("compose", None)
    if not isinstance(compose, str):
        return False
    repository["compose"] = [compose]
    return True


def _rename_steps(document: tomlkit.TOMLDocument) -> list[str]:
    """Rewrite release step ids that spec 2 renamed.

    :param document: Parsed ``repository.toml``.
    :returns: One note per rewrite.
    """
    notes: list[str] = []
    repository = document.get("repository", None)
    if repository is None:
        return notes
    release = repository.get("release", None)
    if release is None:
        return notes
    steps = release.get("steps", None)
    if steps is not None:
        renamed = [RENAMED_STEPS.get(step, step) for step in steps]
        if renamed != list(steps):
            release["steps"] = renamed
            notes.append(
                "Renamed release steps: "
                + ", ".join(
                    f"{old} -> {new}"
                    for old, new in RENAMED_STEPS.items()
                    if old in steps
                )
            )
    registry = release.get("registry", None)
    for entry_id, entry in (registry or {}).items():
        function_id = entry.get("function", "")
        replacement = RENAMED_STEPS.get(function_id)
        if replacement:
            entry["function"] = replacement
            notes.append(
                f"[repository.release.registry.{entry_id}].function: "
                f"{function_id} -> {replacement}"
            )
    return notes


def _drop_legacy_keys(document: tomlkit.TOMLDocument) -> list[str]:
    """Remove the keys spec 2 dropped.

    :param document: Parsed ``repository.toml``.
    :returns: One note per removal.
    """
    notes = []
    for table_name, key in DROPPED_KEYS:
        table = document.get(table_name, None)
        if table is not None and key in table:
            del table[key]
            notes.append(f"Removed deprecated {table_name}.{key}")
    return notes


def _innermost_table(table: tomlkit.items.Table) -> tomlkit.items.Table:
    """Return the last sub-table of a table, recursively.

    Trailing trivia nests with the tables: a comment after
    ``[frontend.package]`` lives inside *that* table, not inside
    ``[frontend]``.

    :param table: Table to descend from.
    :returns: The deepest last sub-table, or the table itself.
    """
    for key, item in reversed(table.value.body):
        if key is not None and isinstance(item, tomlkit.items.Table):
            return _innermost_table(item)
        if key is not None:
            break
    return table


def _trailing_comments(table: tomlkit.items.Table) -> list[str]:
    """Return the comments written after a table's last key.

    In TOML everything after a table header belongs to that table until the
    next one, so a comment introducing the *following* table is stored inside
    the preceding one and disappears with it. tomlkit offers no way to move an
    unkeyed item to a chosen position in a document, and appending it puts the
    comment below whatever it was introducing -- worse than losing it. So the
    comments are reported instead, for the author to put back where they meant.

    :param table: Table about to be removed.
    :returns: The comment lines, in order.
    """
    return [
        item.as_string().strip()
        for key, item in _innermost_table(table).value.body
        if key is None and isinstance(item, tomlkit.items.Comment)
    ]


def _remove_components(document: tomlkit.TOMLDocument) -> list[str]:
    """Drop the spec 1 component tables.

    :param document: Parsed ``repository.toml``.
    :returns: A note for each comment the removal takes with it.
    """
    notes = []
    for component in COMPONENT_TYPES:
        table = document.get(component, None)
        if table is None:
            continue
        for comment in _trailing_comments(table):
            notes.append(f"Dropped a comment that followed [{component}]: {comment}")
        del document[component]
    return notes


#: Note for a package that was published by a workflow and not by repoplone.
NONE_TO_TRUSTED_NOTE = (
    'change it to mode = "trusted" if a workflow publishes it with trusted publishing'
)


def _publish_span(body: list) -> tuple[int, int, int]:
    """Locate ``publish`` and the items that belong with it in a table body.

    :param body: The ``(key, item)`` pairs of a package table.
    :returns: The index of the first comment right above ``publish``, the index
        of ``publish``, and the index where the blank lines that end the table
        start (the length of the body when there are none).
    """
    position = next(
        index
        for index, (key, _) in enumerate(body)
        if key is not None and key.key == "publish"
    )
    start = position
    while start > 0 and body[start - 1][0] is None:
        if not isinstance(body[start - 1][1], tomlkit.items.Comment):
            break
        start -= 1
    end = len(body)
    while end > position + 1 and body[end - 1][0] is None:
        if not isinstance(body[end - 1][1], tomlkit.items.Whitespace):
            break
        end -= 1
    return start, position, end


def _with_publishing_table(
    entry: tomlkit.items.Table, followed: bool
) -> tomlkit.items.Table:
    """Return a copy of a ``[[package]]`` with ``publish`` as a publishing table.

    The comments right above ``publish`` describe it, so they move into the new
    table, above ``mode``. The blank lines that ended the package table move to
    the end of the new table, so the next ``[[package]]`` keeps its distance.

    :param entry: A package table that sets ``publish``.
    :param followed: Whether another ``[[package]]`` comes after this one. Its
        new table then ends with a blank line, even when the package table had
        none, as when the migration from specification 1 built it.
    :returns: A new table with the same keys, in the same order, and
        ``publishing`` in place of ``publish``.
    """
    body = list(entry.value.body)
    start, position, end = _publish_span(body)
    publish = bool(body[position][1])
    rewritten = tomlkit.table()
    for index, (key, item) in enumerate(body):
        if start <= index <= position or index >= end:
            continue
        if key is not None:
            rewritten.add(key, item)
        elif isinstance(item, tomlkit.items.Comment | tomlkit.items.Whitespace):
            rewritten.add(item)
    publishing = tomlkit.table()
    for _, comment in body[start:position]:
        if isinstance(comment, tomlkit.items.Comment):
            publishing.add(comment)
    publishing["mode"] = t.PUBLISH_LOCAL if publish else t.PUBLISH_NONE
    trailing = [
        item for _, item in body[end:] if isinstance(item, tomlkit.items.Whitespace)
    ]
    if followed and not trailing:
        trailing = [tomlkit.nl()]
    for whitespace in trailing:
        publishing.add(whitespace)
    rewritten["publishing"] = publishing
    return rewritten


def migrate_publishing(document: tomlkit.TOMLDocument) -> list[str]:
    """Rewrite each ``publish`` key of a ``[[package]]`` as a publishing table.

    ``publish = true`` becomes ``[package.publishing]`` with ``mode = "local"``.
    ``publish = false`` becomes ``mode = "none"``. Repoplone cannot know whether
    a workflow publishes such a package, so the note asks for ``trusted`` there.

    :param document: Parsed ``repository.toml``, changed in place.
    :returns: One note per package rewritten, empty when none sets ``publish``.
    """
    notes: list[str] = []
    packages = document.get("package", None) or []
    for index, entry in enumerate(packages):
        if "publish" not in entry:
            continue
        name = str(entry.get("name", ""))
        publish = bool(entry["publish"])
        followed = index < len(packages) - 1
        packages[index] = _with_publishing_table(entry, followed)
        if publish:
            notes.append(f'Replaced publish = true of {name} with mode = "local"')
        else:
            notes.append(
                f'Replaced publish = false of {name} with mode = "none": '
                f"{NONE_TO_TRUSTED_NOTE}"
            )
    return notes


def migrate_document(document: tomlkit.TOMLDocument) -> list[str]:
    """Rewrite a parsed spec 1 document into spec 2, in place.

    :param document: Parsed ``repository.toml``.
    :returns: Notes describing what changed, for the caller to report.
    :raises MigrationError: If the document already declares a spec version.
    """
    if "spec_version" in document:
        raise MigrationError(
            f"{SETTINGS_FILE} already declares "
            f"spec_version = {document['spec_version']!r}; nothing to migrate."
        )
    notes: list[str] = []
    entries = _package_entries(document)
    notes.extend(_drop_legacy_keys(document))
    if _normalize_compose(document):
        notes.append("Turned repository.compose into a list")
    notes.extend(_rename_steps(document))
    notes.extend(_migrate_repository_towncrier(document))

    notes.extend(_remove_components(document))

    packages = tomlkit.aot()
    for entry in entries:
        packages.append(entry)
    document["package"] = packages
    notes.extend(migrate_publishing(document))

    for entry in entries:
        notes.append(f'Declared {entry["name"]} as type = "{entry["type"]}"')
    return notes


def dump_migrated(document: tomlkit.TOMLDocument) -> str:
    """Serialize a migrated document, with ``spec_version`` first.

    The key describes the file rather than the repository, so it belongs
    before the first table. tomlkit has no public way to insert at the top of
    a document, and rebuilding the body to do so would risk the comments this
    whole module exists to preserve -- so the line is prepended to the dump.

    :param document: Migrated ``repository.toml``.
    :returns: The file text.
    """
    return f'spec_version = "2"\n\n{tomlkit.dumps(document)}'


def changelog_heading_note(document: tomlkit.TOMLDocument) -> str:
    """Return the warning about changelog headings changing, if it applies.

    Migrating is the deliberate moment section titles become package names.
    Writing ``towncrier.section`` keys to preserve the old headings would pin
    spec 1 behaviour into every migrated file, so the change is reported
    instead.

    :param document: Migrated ``repository.toml``.
    :returns: The note, or an empty string when no package would change.
    """
    names = [
        str(entry["name"])
        for entry in document.get("package", [])
        if not (entry.get("towncrier", None) or {}).get("section", "")
    ]
    if not names:
        return ""
    listed = ", ".join(names)
    return (
        f"Changelog sections will now be titled {listed}, rather than "
        f'Backend / Frontend. Add `towncrier.section = "Backend"` to a package '
        f"to keep the old heading."
    )


#: Package keys that belong to the component once a file declares them.
COMPONENT_OWNED_PACKAGE_KEYS: tuple[str, ...] = ("primary", "base_package")


@dataclass
class ComponentSpec:
    """A component to write out as a ``[[component]]`` table."""

    name: str
    type: str
    path: str
    base_package: str = ""
    changelog_package: str = ""
    packages: list[str] = field(default_factory=list)


def component_specs(
    components: list[t.Component], root_path: Path
) -> list[ComponentSpec]:
    """Return the tables that declare a repository's implicit components.

    :param components: The components repoplone derived for the file.
    :param root_path: Root the component paths are written relative to.
    :returns: One spec per component, in order.
    """
    specs = []
    for component in components:
        try:
            path = component.path.relative_to(root_path).as_posix() or "."
        except ValueError:
            path = component.path.as_posix()
        default = t.DEFAULT_BASE_PACKAGES.get(component.type, "")
        base_package = (
            component.base_package if component.base_package != default else ""
        )
        specs.append(
            ComponentSpec(
                name=component.name,
                type=component.type,
                path=path,
                base_package=base_package,
                changelog_package=component.changelog_package,
                packages=list(component.packages),
            )
        )
    return specs


def _component_table(spec: ComponentSpec) -> tomlkit.items.Table:
    """Return the ``[[component]]`` table of one component.

    :param spec: The component.
    :returns: The table, with only the keys that differ from the defaults.
    """
    table = tomlkit.table()
    table["name"] = spec.name
    table["type"] = spec.type
    table["path"] = spec.path
    if spec.base_package:
        table["base_package"] = spec.base_package
    if spec.changelog_package:
        table["changelog_package"] = spec.changelog_package
    return table


def _link_packages(packages: Any, membership: dict[str, list[str]]) -> list[str]:
    """List each package's components, and drop the keys components own.

    :param packages: The ``[[package]]`` array.
    :param membership: Component names, by package name.
    :returns: Notes describing what changed.
    """
    notes = []
    for entry in packages:
        for key in COMPONENT_OWNED_PACKAGE_KEYS:
            if key in entry:
                del entry[key]
                notes.append(f"Removed {key} from {entry['name']}")
        names = membership.get(str(entry["name"]), [])
        if names:
            entry["components"] = names
    return notes


def declare_components(
    document: tomlkit.TOMLDocument, specs: list[ComponentSpec]
) -> list[str]:
    """Write components out as ``[[component]]`` tables, in place.

    Each package gets the ``components`` it belongs to, and loses ``primary``
    and ``base_package``: both belong to the component now. The package
    array is moved after the component array, so the file reads from the
    apps to what they install.

    :param document: A spec 2 document, or one :func:`migrate_document` rewrote.
    :param specs: The components to declare.
    :returns: Notes describing what changed.
    :raises MigrationError: If the document already declares components.
    """
    if "component" in document:
        raise MigrationError(f"{SETTINGS_FILE} already declares [[component]] tables.")
    notes: list[str] = []
    tables = tomlkit.aot()
    membership: dict[str, list[str]] = {}
    for spec in specs:
        tables.append(_component_table(spec))
        for name in spec.packages:
            membership.setdefault(name, []).append(spec.name)
        notes.append(f'Declared the component {spec.name} at "{spec.path}"')
    packages = document.get("package", None)
    if packages is not None:
        del document["package"]
    document["component"] = tables
    if packages is not None:
        notes.extend(_link_packages(packages, membership))
        document["package"] = packages
    return notes


def migrate_file(
    path: Path, components: list[ComponentSpec] | None = None
) -> tuple[str, list[str]]:
    """Return the spec 2 rewrite of a ``repository.toml``, without writing it.

    :param path: File to migrate.
    :param components: Components to write out as ``[[component]]`` tables.
        With them, a spec 2 file without components is accepted too.
    :returns: The migrated text, and notes describing what changed.
    :raises MigrationError: If the file is missing, already spec 2 (and no
        components were asked for), or already declares components.
    """
    if not path.exists():
        raise MigrationError(f"No {SETTINGS_FILE} found at {path}.")
    document = tomlkit.parse(path.read_text())
    if "spec_version" in document:
        notes = migrate_publishing(document)
        if components is not None:
            notes.extend(declare_components(document, components))
        elif not notes:
            raise MigrationError(
                f"{SETTINGS_FILE} already declares "
                f"spec_version = {document['spec_version']!r}; nothing to migrate."
            )
        return tomlkit.dumps(document), notes
    notes = migrate_document(document)
    note = changelog_heading_note(document)
    if note:
        notes.append(note)
    if components is not None:
        notes.extend(declare_components(document, components))
    return dump_migrated(document), notes


def validate_migrated(text: str) -> None:
    """Check a migrated document against the spec 2 JSON Schema.

    :param text: The migrated ``repository.toml``.
    :raises MigrationError: If the result does not match the schema.
    """
    try:
        import jsonschema
    except ImportError:  # pragma: no cover - jsonschema is a test dependency
        return
    from repoplone import schemas

    data = tomlkit.parse(text).unwrap()
    schema = schemas.load_for_spec(2)
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as exc:
        raise MigrationError(
            f"The migrated {SETTINGS_FILE} does not match specification 2: "
            f"{exc.message}"
        ) from exc


def package_types() -> list[str]:
    """Return the canonical package types, for help text.

    :returns: The type names, sorted.
    """
    return sorted(t.PACKAGE_FAMILIES)
