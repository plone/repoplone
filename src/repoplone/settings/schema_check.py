"""Describe the spec 2 keys that the specification 2 JSON Schema rejects.

A spec 2 file is validated against the shipped schema when it is loaded. Each
problem becomes one readable message naming the ``[[package]]`` or
``[[component]]`` table and the key, so a warning or a sanity-check error
points at the line to fix. Loading still succeeds: the schema reports what
repoplone would otherwise ignore, it does not stop a file from working.
"""

from difflib import get_close_matches
from pathlib import Path
from repoplone import schemas
from repoplone.settings import spec
from typing import Any

import jsonschema
import tomlkit


#: Array of tables whose entries are described by their own ``[[name]]`` label.
TABLE_LABELS = {
    "package": spec._package_label,
    "component": spec._component_label,
}


def problems(settings_path: Path) -> list[str]:
    """Return one message per key of a spec 2 file that the schema rejects.

    :param settings_path: Path of the ``repository.toml`` to check.
    :returns: The messages, in document order; empty when the file is valid.
    """
    data = tomlkit.parse(settings_path.read_text()).unwrap()
    schema = schemas.load_for_spec(2)
    cls = jsonschema.validators.validator_for(schema)
    messages: list[str] = []
    for error in cls(schema).iter_errors(data):
        if not _in_scope(error.absolute_path):
            continue
        messages.extend(_describe(error, data, schema, cls))
    # One table can break the same rule through several errors: report it once.
    return list(dict.fromkeys(messages))


#: Message for a ``publish`` key, which keeps working in spec 2.
PUBLISH_DEPRECATION = (
    "publish is deprecated: a [package.publishing] table replaces it, with mode "
    '"local" (for true), "none" (for false) or "trusted". '
    "Run `repoplone settings migrate` to convert this file."
)


def deprecations(settings_path: Path) -> list[str]:
    """Return one message per ``[[package]]`` that still sets ``publish``.

    A deprecation is not a problem: the file loads and the key keeps working.
    These messages are warnings, so ``settings sanity-check`` reports them
    without failing.

    :param settings_path: Path of the ``repository.toml`` to check.
    :returns: The messages, in document order; empty when no table uses it.
    """
    data = tomlkit.parse(settings_path.read_text()).unwrap()
    return [
        f"{spec._package_label(entry, position)}: {PUBLISH_DEPRECATION}"
        for position, entry in enumerate(data.get("package", []))
        if isinstance(entry, dict) and "publish" in entry
    ]


def _in_scope(path: Any) -> bool:
    """Return whether an error belongs to a package or component table.

    Other tables, such as ``[repository.release]``, have their own checks with
    their own messages, which name the step or key at fault. Reporting the
    schema's version of the same problem would only repeat them, less clearly.

    :param path: The error path, from the root of the file.
    :returns: ``True`` for an error inside a ``[[package]]`` or ``[[component]]``.
    """
    return bool(path) and path[0] in TABLE_LABELS


def _at(data: Any, path: Any) -> Any:
    """Return the value found at a path of the parsed file.

    :param data: The parsed file.
    :param path: Keys and indexes leading to the value.
    :returns: The value.
    """
    value = data
    for part in path:
        value = value[part]
    return value


def _location(path: Any, data: dict) -> tuple[str, list]:
    """Split an error path into the table's label and the keys below it.

    :param path: The error path, from the root of the file.
    :param data: The parsed file.
    :returns: The label of the table, or ``""`` for a top-level key, and the
        path below the table.
    """
    parts = list(path)
    if len(parts) >= 2 and parts[0] in TABLE_LABELS and isinstance(parts[1], int):
        table = _at(data, parts[:2])
        return TABLE_LABELS[parts[0]](table, parts[1]), parts[2:]
    return "", parts


def _describe(error: Any, data: dict, schema: dict, cls: type) -> list[str]:
    """Return the messages for one schema error.

    :param error: The error reported by the validator.
    :param data: The parsed file.
    :param schema: The spec 2 schema.
    :param cls: The validator class of the schema.
    :returns: One message per key the error is about.
    """
    label, below = _location(error.absolute_path, data)
    if error.validator == "not" and not below:
        return [f"{label}: sets both publish and publishing. Remove publish."]
    if error.validator == "additionalProperties":
        table = _at(data, error.absolute_path)
        known = error.schema.get("properties", {})
        return [
            _unknown_key_message(label, below, key, known)
            for key in table
            if key not in known
        ]
    if error.validator is None:
        # A key that a type does not take: the schema says "false" for it.
        return _disallowed_messages(error, data, schema, cls, label, below)
    key = below[-1] if below else None
    where = _where(label, below[:-1])
    if key is None:
        return [f"{where}: {error.message}"]
    return [f"{where}: key {key!r}: {error.message}"]


def _where(label: str, table_path: list) -> str:
    """Return how to name the place of a problem.

    :param label: The label of the table, or ``""``.
    :param table_path: Keys between the table and the problem, if any.
    :returns: The place, such as ``[[package]] #2 (acme.theme) [towncrier]``.
    """
    place = label or "repository.toml"
    if table_path:
        place = f"{place} [{'.'.join(str(part) for part in table_path)}]"
    return place


def _unknown_key_message(label: str, below: list, key: str, known: dict) -> str:
    """Return the message for a key the schema does not know.

    :param label: The label of the table.
    :param below: Keys between the table and the object holding the key.
    :param key: The unknown key.
    :param known: The keys the schema accepts there.
    :returns: The message, with a suggestion when a known key is close.
    """
    message = f"{_where(label, below)}: unknown key {key!r}."
    close = get_close_matches(key, list(known), n=1)
    if close:
        message += f" Did you mean {close[0]!r}?"
    return message


def _disallowed_messages(
    error: Any, data: dict, schema: dict, cls: type, label: str, below: list
) -> list[str]:
    """Return the messages for the keys a table's type does not take.

    The schema reports these as a ``false`` subschema without the key, so the
    keys are looked up again, from the rules that apply to the table's type.

    :param error: The error reported by the validator.
    :param data: The parsed file.
    :param schema: The spec 2 schema.
    :param cls: The validator class of the schema.
    :param label: The label of the table.
    :param below: Keys between the table and the problem.
    :returns: One message per disallowed key the table sets.
    """
    table = _at(data, error.absolute_path)
    if not isinstance(table, dict) or not error.absolute_path:
        return [f"{_where(label, below)}: {error.message}"]
    messages = []
    for key in _disallowed_keys(table, schema, cls):
        messages.append(
            f"{_where(label, below)}: {key!r} does not apply to a "
            f"{table.get('type', 'this')} package."
        )
    return messages


def _disallowed_keys(table: dict, schema: dict, cls: type) -> list[str]:
    """Return the keys a package table sets although its type does not take them.

    :param table: The raw ``[[package]]`` entry.
    :param schema: The spec 2 schema.
    :param cls: The validator class of the schema.
    :returns: The disallowed keys, in the order the schema lists them.
    """
    keys: list[str] = []
    for rule in schema["$defs"]["package"].get("allOf", []):
        if "if" not in rule:
            continue
        if not cls(rule["if"]).is_valid(table):
            continue
        for key, subschema in rule["then"].get("properties", {}).items():
            if subschema is False and key in table and key not in keys:
                keys.append(key)
    return keys
