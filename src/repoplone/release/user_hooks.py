"""User hooks: functions a maintainer runs before and after a release.

The hooks are listed in the optional user configuration file, which is never
read from the repository::

    [release.hooks]
    before = ["hooks:check_environment"]
    after = ["hooks:release_note"]

Each entry is ``module:callable``. The module is a file next to the
configuration file, loaded from its path, so a module with the same name in the
repository or in the environment is never picked up instead.

A hook has the signature of a release step function, ``(step_id, title,
settings, state, **kwargs) -> bool``, and must return ``True``.
"""

from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from repoplone.exceptions import RepoPloneException
from repoplone.release import _types as t
from repoplone.utils import display as dutils
from rich.markup import escape
from typing import Any

import importlib.util
import os
import re
import sys
import tomllib


#: Environment variable that names another configuration file.
CONFIG_ENV: str = "REPOPLONE_CONFIG"
#: File name of the configuration file, in ``$XDG_CONFIG_HOME/repoplone``.
CONFIG_NAME: str = "config.toml"
#: The stages of the release a hook can run in, in the order of the file.
STAGES: tuple[str, ...] = ("before", "after")
#: Step ids and titles the hooks are called with.
STEP_IDS: dict[str, str] = {"before": "user_before", "after": "user_after"}
STEP_TITLES: dict[str, str] = {
    "before": "User hook before the release",
    "after": "User hook after the release",
}

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class UserHookError(RepoPloneException):
    """A user configuration file or one of its hooks is not usable.

    :param message: the message the preflight check prints.
    """


@dataclass(frozen=True)
class ResolvedHook:
    """A hook of the configuration file, imported and ready to call.

    :param entry: the ``module:callable`` string, as written in the file.
    :param func: the callable.
    """

    entry: str
    func: t.PipelineReleaseStepFunction


@dataclass
class UserHooks:
    """The hooks of the configuration file, by stage.

    :param before: hooks that run before the first step.
    :param after: hooks that run once the steps have finished.
    """

    before: list[ResolvedHook] = field(default_factory=list)
    after: list[ResolvedHook] = field(default_factory=list)


def config_path() -> tuple[Path, bool]:
    """Return the configuration file and whether the environment named it.

    :returns: ``(path, explicit)``. ``explicit`` is True when ``REPOPLONE_CONFIG``
        names the file, which must then exist.
    """
    named = os.environ.get(CONFIG_ENV, "")
    if named:
        return Path(named).expanduser().absolute(), True
    base = os.environ.get("XDG_CONFIG_HOME", "")
    folder = Path(base) if base else Path.home() / ".config"
    return folder / "repoplone" / CONFIG_NAME, False


def _read_config(path: Path, explicit: bool) -> dict[str, Any]:
    """Return the parsed configuration file, empty when it does not exist.

    :param path: the configuration file.
    :param explicit: whether ``REPOPLONE_CONFIG`` names it.
    :raises UserHookError: if the file is missing when named, or is not TOML.
    """
    if not path.is_file():
        if explicit:
            raise UserHookError(
                f"{CONFIG_ENV} names {path}, which does not exist or is not a file."
            )
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise UserHookError(f"{path} cannot be read as TOML: {exc}") from exc


def _table(value: Any, allowed: tuple[str, ...], where: str, path: Path) -> dict:
    """Return ``value`` when it is a table with no key outside ``allowed``.

    :param value: the parsed value.
    :param allowed: the keys the table may hold.
    :param where: how the table is named in the error message.
    :param path: the configuration file, named in the error message.
    :raises UserHookError: if the value is not a table or holds an unknown key.
    """
    if not isinstance(value, dict):
        raise UserHookError(f"{path}: {where} must be a table")
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        raise UserHookError(f"{path}: unknown key {unknown[0]!r} in {where}")
    return value


def _entries(value: Any, stage: str, path: Path) -> list[str]:
    """Return the hook entries of one stage.

    :raises UserHookError: if the value is not a list of strings.
    """
    if not isinstance(value, list) or not all(isinstance(e, str) for e in value):
        raise UserHookError(
            f"{path}: [release.hooks].{stage} must be a list of strings"
        )
    return value


def parse_hooks(data: dict[str, Any], path: Path) -> dict[str, list[str]]:
    """Return the hook entries of each stage from the parsed configuration.

    :param data: the parsed configuration file.
    :param path: the configuration file, named in the error messages.
    :returns: the entries, by stage, in the order of the file.
    :raises UserHookError: on an unknown key or a value of the wrong type.
    """
    top = _table(data, ("release",), "the top level", path)
    release = _table(top.get("release", {}), ("hooks",), "[release]", path)
    hooks = _table(release.get("hooks", {}), STAGES, "[release.hooks]", path)
    return {stage: _entries(hooks.get(stage, []), stage, path) for stage in STAGES}


#: The modules of one load, by source file: the module, or the error of its import.
ModuleCache = dict[Path, tuple[Any, str]]


def resolve_hook(
    entry: str, folder: Path, cache: ModuleCache | None = None
) -> t.PipelineReleaseStepFunction:
    """Import the module of a hook entry from ``folder`` and return its callable.

    A module is executed once per ``cache``, so two entries that name the same
    module share one module object, and a module that fails is not run again.

    :param entry: ``module:callable``. The module may be dotted, as a path of
        folders and a file.
    :param folder: the folder of the configuration file.
    :param cache: the modules already loaded in this run, by source file.
    :returns: the callable.
    :raises UserHookError: if the entry is malformed, the module is missing or
        fails to import, or the callable is missing or not callable.
    """
    module_name, sep, callable_name = entry.partition(":")
    parts = module_name.split(".")
    if not (sep and all(_IDENTIFIER.match(p) for p in parts)):
        raise UserHookError(
            f"User hook {entry!r} must be of the form 'module:callable'"
        )
    if not _IDENTIFIER.match(callable_name):
        raise UserHookError(
            f"User hook {entry!r} must be of the form 'module:callable'"
        )
    source = folder.joinpath(*parts[:-1], f"{parts[-1]}.py")
    if not source.is_file():
        raise UserHookError(
            f"User hook {entry!r}: no module {module_name!r} at {source}"
        )
    module, failure = _load_once(module_name, source, folder, cache)
    if failure:
        raise UserHookError(
            f"User hook {entry!r}: importing {module_name} failed: {failure}"
        )
    func = getattr(module, callable_name, None)
    if func is None:
        raise UserHookError(
            f"User hook {entry!r}: {module_name} has no {callable_name!r}"
        )
    if not callable(func):
        raise UserHookError(f"User hook {entry!r}: {callable_name!r} is not callable")
    return func


def _load_once(
    module_name: str, source: Path, folder: Path, cache: ModuleCache | None
) -> tuple[Any, str]:
    """Return the module of ``source``, executing it only when the cache lacks it.

    :returns: ``(module, failure)``; ``failure`` is the text of the error of the
        import, and empty when the module loaded.
    """
    if cache is None:
        cache = {}
    if source not in cache:
        cache[source] = _load_module(module_name, source, folder)
    return cache[source]


def _load_module(module_name: str, source: Path, folder: Path) -> tuple[Any, str]:
    """Execute the module file, and return the module or the text of its error.

    While the file runs, the configuration folder is first on ``sys.path``, so
    the module imports its siblings from there, not from the repository. Once
    it has run, ``sys.path`` is restored, and the siblings the folder supplied
    leave ``sys.modules``: a ``local_step`` of the repository that imports a
    module of the same name still gets its own file.

    A ``SystemExit`` or an exception of the module is a failure. A
    ``KeyboardInterrupt`` is not caught.

    :returns: ``(module, failure)``.
    """
    folder_str = str(folder)
    name = "repoplone_user_hook_" + module_name.replace(".", "_")
    spec = importlib.util.spec_from_file_location(name, source)
    if spec is None or spec.loader is None:
        return None, f"cannot load {source}"
    module = importlib.util.module_from_spec(spec)
    path_before = list(sys.path)
    modules_before = set(sys.modules)
    sys.path[:] = [folder_str, *(p for p in sys.path if p != folder_str)]
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except (Exception, SystemExit) as exc:
        sys.modules.pop(name, None)
        return None, repr(exc)
    finally:
        sys.path[:] = path_before
        _forget_siblings(folder, modules_before, keep=name)
    return module, ""


def _forget_siblings(folder: Path, before: set[str], keep: str) -> None:
    """Drop the modules that the import loaded from ``folder``, except ``keep``."""
    root = folder.resolve()
    for name in set(sys.modules) - before - {keep}:
        file = getattr(sys.modules[name], "__file__", None)
        if file and Path(file).resolve().is_relative_to(root):
            del sys.modules[name]


def _resolve_stage(
    entries: list[str], folder: Path, cache: ModuleCache
) -> tuple[list[ResolvedHook], list[str]]:
    """Resolve the entries of one stage, collecting the errors of the broken ones."""
    resolved: list[ResolvedHook] = []
    errors: list[str] = []
    for entry in entries:
        try:
            resolved.append(ResolvedHook(entry, resolve_hook(entry, folder, cache)))
        except UserHookError as exc:
            errors.append(exc.message)
    return resolved, errors


def load_user_hooks() -> tuple[UserHooks, list[str]]:
    """Read the configuration file and import its hooks.

    Each module is executed once for this call, so the before and the after
    hooks of one module share its state for this release. Nothing is kept
    between calls.

    Called by the preflight check. Any error is returned, not raised, so the
    check can list it with the others and stop the release before anything runs.

    :returns: ``(hooks, errors)``. The hooks are empty when there are errors.
    """
    path, explicit = config_path()
    try:
        entries = parse_hooks(_read_config(path, explicit), path)
    except UserHookError as exc:
        return UserHooks(), [exc.message]
    cache: ModuleCache = {}
    resolved: dict[str, list[ResolvedHook]] = {}
    errors: list[str] = []
    for stage in STAGES:
        resolved[stage], stage_errors = _resolve_stage(
            entries[stage], path.parent, cache
        )
        errors.extend(stage_errors)
    if errors:
        return UserHooks(), errors
    return UserHooks(before=resolved["before"], after=resolved["after"]), []


def run_before(
    hooks: UserHooks, settings: t.RepositorySettings, state: t.PipelineState
) -> None:
    """Call the before hooks in order; the first one that fails stops the release.

    :raises RuntimeError: when a hook raises or returns a false value. The
        message names the hook.
    """
    for hook in hooks.before:
        try:
            ok = hook.func(STEP_IDS["before"], STEP_TITLES["before"], settings, state)
        except (Exception, SystemExit) as exc:
            raise RuntimeError(
                f"User hook {hook.entry!r} before the release raised {exc!r}."
            ) from exc
        if not ok:
            raise RuntimeError(
                f"User hook {hook.entry!r} before the release returned a false value."
            )


def run_after(
    hooks: UserHooks, settings: t.RepositorySettings, state: t.PipelineState
) -> None:
    """Call every after hook in order. A failure is a warning, and the others still run.

    ``KeyboardInterrupt`` is not caught.
    """
    for hook in hooks.after:
        try:
            ok = hook.func(STEP_IDS["after"], STEP_TITLES["after"], settings, state)
        except (Exception, SystemExit) as exc:
            _warn(f"User hook {hook.entry!r} after the release raised {exc!r}.")
            continue
        if not ok:
            _warn(f"User hook {hook.entry!r} after the release returned a false value.")


def _warn(message: str) -> None:
    dutils.print(f"\n[bold yellow]Warning:[/bold yellow] {escape(message)}")
