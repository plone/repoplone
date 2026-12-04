"""Resolve the specification version of a ``repository.toml`` and read its packages.

Specification 1 declares one ``[backend.package]`` and one ``[frontend.package]``
table. Specification 2, selected by a top-level ``spec_version = "2"``, replaces
both with a flat ``[[package]]`` array whose entries carry a ``type``.

The JSON Schemas shipped in :mod:`repoplone.schemas` describe the shape of both.
What lives here is everything a schema cannot express: which spec a file
selects, the rules that span several packages, and error messages naming the
offending package.
"""

from dynaconf.base import LazySettings
from pathlib import PurePosixPath
from repoplone import _types as t
from repoplone.exceptions import RepoPloneException
from repoplone.utils import _towncrier as towncrier_utils
from typing import Any

import re


SETTINGS_FILE = "repository.toml"

#: Accepted values of ``spec_version``, mapped to the spec they select.
SPEC_VERSIONS: dict[str, int] = {
    "1": 1,
    "1.0": 1,
    "2": 2,
    "2.0": 2,
}

DEFAULT_SPEC_VERSION = 1

#: Spec 1 keys that spec 2 dropped. Reported with the replacement.
LEGACY_KEYS: dict[str, str] = {
    "managed_by_uv": "read from the backend package's pyproject.toml",
    "backend": "replaced by a [[package]] entry with type = 'python-plone'",
    "frontend": "replaced by a [[package]] entry with type = 'node-volto'",
}


class RepositorySpecError(RepoPloneException):
    """Raised when ``repository.toml`` does not match its specification."""


def _fail(message: str) -> None:
    """Raise a spec error naming the file it came from.

    :param message: What is wrong, phrased for the person editing the file.
    :raises RepositorySpecError: Always.
    """
    raise RepositorySpecError(f"{SETTINGS_FILE}: {message}")


def resolve_spec_version(raw_settings: LazySettings) -> int:
    """Return the specification version a file selects.

    A file with no ``spec_version`` is a spec 1 file, which is how every
    ``repository.toml`` written before spec 2 keeps working untouched.

    :param raw_settings: Parsed settings.
    :returns: The spec version.
    :raises RepositorySpecError: If ``spec_version`` is not a supported value.
    """
    raw = raw_settings.get("spec_version", None)
    if raw is None:
        return DEFAULT_SPEC_VERSION
    if not isinstance(raw, str):
        supported = ", ".join(f'"{key}"' for key in SPEC_VERSIONS)
        _fail(
            f"spec_version must be a string, got {raw!r}. "
            f"Quote it, as one of {supported}."
        )
    version = SPEC_VERSIONS.get(str(raw))
    if version is None:
        supported = ", ".join(f'"{key}"' for key in SPEC_VERSIONS)
        _fail(f"spec_version {raw!r} is not supported. Use one of {supported}.")
    return int(version)  # type: ignore[arg-type]


def normalize_type(raw_type: Any, position: int, table: str = "package") -> str:
    """Return the canonical name of a package or component type.

    :param raw_type: Value of the entry's ``type`` key.
    :param position: Index of the entry, used to name it in errors.
    :param table: Name of the array the entry belongs to, for the messages.
    :returns: The canonical type name.
    :raises RepositorySpecError: If the type is missing or unknown.
    """
    if not raw_type:
        known = ", ".join(sorted(t.PACKAGE_FAMILIES))
        _fail(f"[[{table}]] #{position + 1} has no type. Use one of {known}.")
    name = str(raw_type)
    name = t.PACKAGE_TYPE_ALIASES.get(name, name)
    if name not in t.PACKAGE_FAMILIES:
        known = ", ".join(sorted(t.PACKAGE_FAMILIES))
        _fail(
            f"[[{table}]] #{position + 1} has an unknown type {raw_type!r}. "
            f"Use one of {known}."
        )
    return name


def _reject_legacy_keys(raw_settings: LazySettings) -> None:
    """Reject spec 1 keys found in a spec 2 file.

    :param raw_settings: Parsed settings.
    :raises RepositorySpecError: If any legacy key is present.
    """
    repository = raw_settings.get("repository", {}) or {}
    if repository.get("managed_by_uv", None) is not None:
        _fail(
            "repository.managed_by_uv is not part of spec 2 "
            f"({LEGACY_KEYS['managed_by_uv']}). Run `repoplone settings migrate`."
        )
    for key in ("backend", "frontend"):
        section = raw_settings.get(key, None)
        if not section:
            continue
        # settings/default.toml always preloads an empty [<key>.package] table,
        # so only a package carrying a name was written by the user.
        package = section.get("package", None) or {}
        if package.get("name", ""):
            _fail(
                f"[{key}.package] is not part of spec 2 "
                f"({LEGACY_KEYS[key]}). Run `repoplone settings migrate`."
            )
        if section.get("path", ""):
            _fail(
                f"[{key}] path is not part of spec 2 "
                f"({LEGACY_KEYS[key]}). Run `repoplone settings migrate`."
            )
    compose = repository.get("compose", None)
    if isinstance(compose, str):
        _fail(
            "repository.compose must be a list in spec 2. "
            "Run `repoplone settings migrate`."
        )


def _raw_tables(raw_settings: LazySettings) -> list:
    """Return the raw ``[[package]]`` entries of a file.

    :param raw_settings: Parsed settings.
    :returns: The entries, possibly empty.
    :raises RepositorySpecError: If ``package`` is not an array of tables.
    """
    raw = raw_settings.get("package", None)
    if raw is None:
        return []
    if isinstance(raw, dict) or not isinstance(raw, list):
        _fail(
            "package must be an array of tables. "
            "Write [[package]], with two brackets, once per package."
        )
    return list(raw)


def _package_label(table: Any, position: int) -> str:
    """Return how a ``[[package]]`` entry is named in error messages.

    :param table: Raw ``[[package]]`` entry.
    :param position: Zero-based position of the entry in the file.
    :returns: The label, naming the package when it has a name.
    """
    name = table.get("name", "") if isinstance(table, dict) else ""
    label = f"[[package]] #{position + 1}"
    return f"{label} ({name})" if name else label


def check_towncrier_tables(raw_settings: LazySettings, tables: list) -> None:
    """Validate every ``towncrier`` table of a spec 2 file.

    A typo in a ``towncrier`` table would otherwise fall back to a default
    silently, so unknown keys are errors here as well as in the schema. The
    flat spec 1 keys get a message naming their replacement.

    :param raw_settings: Parsed settings.
    :param tables: The raw ``[[package]]`` entries.
    :raises RepositorySpecError: On the first problem found.
    """
    repository = raw_settings.get("repository", {}) or {}
    raw_repository = repository.get("towncrier", None)
    if raw_repository is not None:
        errors = towncrier_utils.table_errors(raw_repository, "[repository]")
        if errors:
            _fail(errors[0])
    for position, table in enumerate(tables):
        label = _package_label(table, position)
        for key, replacement in towncrier_utils.LEGACY_PACKAGE_KEYS.items():
            if key in table:
                _fail(
                    f"{label} {key} is not part of spec 2. "
                    f"Write {replacement} = {table[key]!r} instead."
                )
        raw = table.get("towncrier", None)
        if raw is not None:
            errors = towncrier_utils.table_errors(raw, label)
            if errors:
                _fail(errors[0])


def check_repository_name(raw_settings: LazySettings) -> None:
    """Check that ``[repository]`` declares a name.

    A file without ``[repository]`` keeps the empty name of the shipped
    defaults. A table without a ``name`` key replaces those defaults, so
    the name has to be written in it.

    :param raw_settings: Parsed settings.
    :raises RepositorySpecError: If the table has no ``name`` key.
    """
    repository = raw_settings.get("repository", {}) or {}
    if repository.get("name", None) is None:
        _fail(
            '[repository] has no name. Write name = "<project name>" in it, '
            "the name that titles the release notes."
        )


def check_changelogs(tables: list) -> None:
    """Check that every ``[[package]]`` entry names its changelog.

    Unlike a spec 1 package, a spec 2 package has no default changelog: the
    shipped defaults of ``[backend.package]`` do not apply to it.

    :param tables: The raw ``[[package]]`` entries.
    :raises RepositorySpecError: On the first entry without a changelog.
    """
    for position, table in enumerate(tables):
        if not table.get("changelog", None):
            label = _package_label(table, position)
            _fail(f"{label} needs a changelog, relative to the repository root.")


def package_tables(raw_settings: LazySettings, spec_version: int) -> list:
    """Return the raw package tables of a file, validated against its spec.

    :param raw_settings: Parsed settings.
    :param spec_version: Spec version the file selected.
    :returns: The raw ``[[package]]`` entries; empty for a spec 1 file.
    :raises RepositorySpecError: If the file mixes the two specs.
    """
    tables = _raw_tables(raw_settings)
    if spec_version == 1:
        if tables:
            _fail(
                'a [[package]] array requires spec_version = "2". '
                "Add it, or declare [backend.package] / [frontend.package]."
            )
        return []
    _reject_legacy_keys(raw_settings)
    check_towncrier_tables(raw_settings, tables)
    check_changelogs(tables)
    return tables


def check_packages(packages: list[t.Package], check_primaries: bool = True) -> None:
    """Check the rules that span several packages.

    These are the rules JSON Schema cannot express: uniqueness across entries,
    and at most one primary package per family.

    :param packages: The packages read from a spec 2 file.
    :param check_primaries: Whether to check the primary flags. A file with
        components ignores them, so it does not check them either.
    :raises RepositorySpecError: If any rule is broken.
    """
    seen_names: set[str] = set()
    seen_paths: set[str] = set()
    for package in packages:
        if package.name in seen_names:
            _fail(f"package {package.name!r} is declared more than once.")
        seen_names.add(package.name)
        path = str(package.path)
        if path in seen_paths:
            _fail(f"more than one package declares the path {path!r}.")
        seen_paths.add(path)

    if not check_primaries:
        return
    for family in (t.FAMILY_PYTHON, t.FAMILY_NODE):
        primaries = [
            package.name
            for package in packages
            if package.family == family and package.primary
        ]
        if len(primaries) > 1:
            names = ", ".join(repr(name) for name in primaries)
            _fail(
                f"the {family} family declares more than one primary package "
                f"({names}). Mark exactly one with primary = true."
            )


def normalize_primaries(packages: list[t.Package]) -> None:
    """Mark the resolved primary package of each family, in place.

    A family whose file names no primary still has one -- the first entry in
    document order. Setting the flag makes that explicit, so everything
    downstream, ``settings dump`` included, reads one answer.

    :param packages: The packages read from a spec 2 file.
    """
    for family in (t.FAMILY_PYTHON, t.FAMILY_NODE):
        primary = t.resolve_primary(packages, family)
        if primary is not None:
            primary.primary = True


def base_package_warnings(packages: list[t.Package], declared: set[str]) -> list[str]:
    """Return warnings for base packages declared where they have no effect.

    ``base_package`` is a component-level setting: only the family's primary
    package is consulted for it.

    Every package of an ecosystem type *resolves* a base package, since the
    type carries a default. Only the ones the file names are worth warning
    about, which is what ``declared`` carries.

    :param packages: The packages read from a spec 2 file.
    :param declared: Names of the packages whose table sets ``base_package``.
    :returns: One warning per package that declares a useless base package.
    """
    warnings = []
    for family in (t.FAMILY_PYTHON, t.FAMILY_NODE):
        primary = t.resolve_primary(packages, family)
        if primary is None:
            continue
        for package in packages:
            if package.family != family or package is primary:
                continue
            if package.name in declared:
                warnings.append(
                    f"Package {package.name} sets base_package, which only has "
                    f"an effect on the primary package of the {family} family "
                    f"({primary.name})."
                )
    return warnings


#: Keys a ``[[component]]`` table accepts.
COMPONENT_KEYS: tuple[str, ...] = (
    "name",
    "type",
    "path",
    "base_package",
    "base_package_version_file",
    "changelog_package",
)

#: A component name becomes a make target (``<name>-install``), an image name
#: suffix and a GitHub output key, so it is kept to what all three accept.
COMPONENT_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")

#: Types that build on an ecosystem, so a base package makes sense for them.
ECOSYSTEM_TYPES: tuple[str, ...] = ("python-plone", "node-volto", "node-aurora")


def component_tables(raw_settings: LazySettings, spec_version: int) -> list:
    """Return the raw ``[[component]]`` entries of a file.

    :param raw_settings: Parsed settings.
    :param spec_version: Spec version the file selected.
    :returns: The entries; empty when the file declares none.
    :raises RepositorySpecError: If ``component`` is not an array of tables, or
        appears in a spec 1 file.
    """
    raw = raw_settings.get("component", None)
    if raw is None:
        return []
    if isinstance(raw, dict) or not isinstance(raw, list):
        _fail(
            "component must be an array of tables. "
            "Write [[component]], with two brackets, once per component."
        )
    if spec_version == 1:
        _fail('a [[component]] array requires spec_version = "2".')
    return list(raw)


def _component_label(table: Any, position: int) -> str:
    """Return how a ``[[component]]`` entry is named in error messages.

    :param table: Raw ``[[component]]`` entry.
    :param position: Zero-based position of the entry in the file.
    :returns: The label, naming the component when it has a name.
    """
    name = table.get("name", "") if isinstance(table, dict) else ""
    label = f"[[component]] #{position + 1}"
    return f"{label} ({name})" if name else label


def _non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_component_keys(table: Any, label: str) -> None:
    """Check that a ``[[component]]`` entry is a table of known keys with a name.

    :param table: Raw ``[[component]]`` entry.
    :param label: How the entry is named in the messages.
    :raises RepositorySpecError: On the first problem found.
    """
    if not isinstance(table, dict):
        _fail(f"{label} must be a table.")
    for key in table:
        if key not in COMPONENT_KEYS:
            _fail(
                f"{label} has an unknown key {key!r}. "
                f"Use one of {', '.join(COMPONENT_KEYS)}."
            )
    name = table.get("name", "")
    if not _non_empty_string(name):
        _fail(f"{label} needs a name.")
    if not COMPONENT_NAME.match(name):
        _fail(
            f"{label} name {name!r} must be lowercase letters, digits, '.', '-' "
            "or '_': it becomes a make target and an image name."
        )


def _check_component_options(table: Any, label: str, component_type: str) -> None:
    """Check the optional keys of a ``[[component]]`` entry against its type.

    :param table: Raw ``[[component]]`` entry.
    :param label: How the entry is named in the messages.
    :param component_type: The entry's canonical type.
    :raises RepositorySpecError: On the first problem found.
    """
    for key in ("base_package", "base_package_version_file", "changelog_package"):
        if key in table and not _non_empty_string(table[key]):
            _fail(f"{label} {key} must be a non-empty string.")
    if "base_package" in table and component_type not in ECOSYSTEM_TYPES:
        _fail(
            f"{label} sets base_package, but a {component_type} component builds "
            f"on no ecosystem. Use one of {', '.join(ECOSYSTEM_TYPES)}."
        )
    family = t.PACKAGE_FAMILIES[component_type]
    if "base_package_version_file" in table and family != t.FAMILY_PYTHON:
        _fail(f"{label} base_package_version_file only applies to python components.")


def _check_component_table(table: Any, position: int) -> str:
    """Check one ``[[component]]`` entry on its own.

    :param table: Raw ``[[component]]`` entry.
    :param position: Zero-based position of the entry in the file.
    :returns: The component's canonical type.
    :raises RepositorySpecError: On the first problem found.
    """
    label = _component_label(table, position)
    _check_component_keys(table, label)
    component_type = normalize_type(table.get("type", ""), position, "component")
    if not _non_empty_string(table.get("path", "")):
        _fail(f"{label} needs a path, relative to the repository root.")
    _check_component_options(table, label, component_type)
    return component_type


def _check_component_list(components: list) -> dict[str, str]:
    """Check each ``[[component]]`` entry, and the rules spanning entries.

    :param components: The raw ``[[component]]`` entries.
    :returns: The family of each component, by name.
    :raises RepositorySpecError: On the first problem found.
    """
    families: dict[str, str] = {}
    seen_paths: set[str] = set()
    for position, table in enumerate(components):
        component_type = _check_component_table(table, position)
        name = table["name"]
        if name in families:
            _fail(f"component {name!r} is declared more than once.")
        families[name] = t.PACKAGE_FAMILIES[component_type]
        path = str(PurePosixPath(table["path"]))
        if path in seen_paths:
            _fail(f"more than one component declares the path {path!r}.")
        seen_paths.add(path)
    return families


def _check_package_links(
    families: dict[str, str], packages: list
) -> dict[str, list[str]]:
    """Check the ``components`` each package lists.

    :param families: The family of each declared component, by name.
    :param packages: The raw ``[[package]]`` entries.
    :returns: The names of the packages each component lists.
    :raises RepositorySpecError: On the first problem found.
    """
    members: dict[str, list[str]] = {name: [] for name in families}
    for position, table in enumerate(packages):
        if "components" not in table:
            continue
        label = _package_label(table, position)
        if not families:
            _fail(
                f"{label} lists components, but the file declares no "
                "[[component]] tables."
            )
        names = table["components"]
        if not isinstance(names, list) or not names:
            _fail(f"{label} components must be a non-empty list of names.")
        family = t.PACKAGE_FAMILIES[normalize_type(table.get("type", ""), position)]
        for name in names:
            if name not in families:
                known = ", ".join(repr(known) for known in families)
                _fail(
                    f"{label} lists the component {name!r}, which is not "
                    f"declared. Declared: {known}."
                )
            if families[name] != family:
                _fail(
                    f"{label} is a {family} package, so it cannot be part of "
                    f"the {families[name]} component {name!r}."
                )
            members[name].append(str(table.get("name", "")))
    return members


def check_components(components: list, packages: list) -> None:
    """Check the ``[[component]]`` entries, and the links packages make to them.

    :param components: The raw ``[[component]]`` entries.
    :param packages: The raw ``[[package]]`` entries.
    :raises RepositorySpecError: On the first problem found.
    """
    families = _check_component_list(components)
    members = _check_package_links(families, packages)
    for position, table in enumerate(components):
        changelog_package = table.get("changelog_package", "")
        if changelog_package and changelog_package not in members[table["name"]]:
            label = _component_label(table, position)
            _fail(
                f"{label} changelog_package {changelog_package!r} must name a "
                "package that lists this component."
            )


def component_warnings(packages: list) -> list[str]:
    """Return warnings for package keys that components make meaningless.

    In a file that declares components, the base package and the primary
    flag belong to the component, not to a package.

    :param packages: The raw ``[[package]]`` entries.
    :returns: One warning per package key with no effect.
    """
    warnings = []
    for position, table in enumerate(packages):
        label = _package_label(table, position)
        for key in ("primary", "base_package"):
            if key in table:
                warnings.append(
                    f"{label} sets {key}, which has no effect in a file that "
                    "declares [[component]] tables: it belongs to the component."
                )
    return warnings
