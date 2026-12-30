---
myst:
  html_meta:
    "description": "Reference for the user configuration file of repoplone: its location, the keys of the release hooks, the arguments a hook receives, and the errors."
    "property=og:description": "Reference for the user configuration file of repoplone: its location, the keys of the release hooks, the arguments a hook receives, and the errors."
    "property=og:title": "User configuration file"
    "keywords": "Plone, repoplone, configuration, hooks, release, before, after, XDG_CONFIG_HOME, REPOPLONE_CONFIG"
---

(reference-user-config)=

# User configuration file

This page lists the keys of the user configuration file, and the arguments of the hooks it names.
The file belongs to you, on your machine, and repoplone never reads it from a repository.
Read {doc}`/how-to/user-hooks` to write one.

(reference-user-config-location)=

## Location

repoplone reads the first of these files that applies.

| Condition | File |
|---|---|
| `REPOPLONE_CONFIG` is set | The file it names. The file must exist, or the release stops. |
| `XDG_CONFIG_HOME` is set | `$XDG_CONFIG_HOME/repoplone/config.toml` |
| Otherwise | `~/.config/repoplone/config.toml`, on every platform |

Without the file, repoplone runs the release as it does without user hooks.
The module of a hook is a file in the folder of the configuration file.

(reference-user-config-keys)=

## Keys

The file holds one table, `[release.hooks]`, with two keys.
Each key is a list of strings.
repoplone rejects any other key, and any value of another type.

| Key | Type | Runs |
|---|---|---|
| `before` | list of `module:callable` strings | After the preflight check, before the first step |
| `after` | list of `module:callable` strings | After the last step, or after you decline the final question |

```toml
[release.hooks]
before = ["hooks:check_environment"]
after = ["hooks:release_note", "hooks:notify"]
```

A string is `module:callable`.
The module can be dotted, such as `tools.hooks:check`, and it names a file: `tools/hooks.py`, next to the configuration file.
The callable is a name, not a dotted path.

(reference-user-config-signature)=

## The signature of a hook

A hook is a function with the signature of a release step.

```python
def hook(step_id, title, settings, state, **kwargs) -> bool: ...
```

| Argument | Value |
|---|---|
| `step_id` | `user_before`, or `user_after` |
| `title` | `User hook before the release`, or `User hook after the release` |
| `settings` | The settings of the repository, such as `settings.root_path` |
| `state` | The pipeline state, see {ref}`reference-user-config-state` |

The hook must return `True`.
A false value, including `None`, counts as a failure.
No keyword arguments are passed.

The configuration folder comes first on the import path while a module of the file loads, so the module imports its sibling modules from that folder.

A module is loaded once per release.
The hooks of one module share its objects, so a `before` hook can store a value in a global that an `after` hook reads.
The modules are not kept after the release.
A module of the same name in the repository or in the current folder is not used for these imports.

(reference-user-config-state)=

## The state

| Field | Before the release | After the release |
|---|---|---|
| `dry_run` | `True` in a dry run | `True` in a dry run |
| `resumed_step` | The step of `--start-step`, or empty | The step of `--start-step`, or empty |
| `original_version` | The version before the release | The version before the release |
| `next_version` | The argument of the command, as given, such as `minor`, or empty; a keyword is not a version yet | The version of the release |
| `changelog` | Empty | The changelog entry of the release |
| `packages` | Empty | One item per enabled package, see below |

Each item of `packages` has the fields `name`, `family` (`python` or `node`), `version`, `path`, `publishing_mode`, `changelog` (the entry of the package), and `published`.
`published` is `True` when the release step uploaded the package, and it is `False` in a dry run.

The state is filled before the first step that needs the next version.
A `before` hook therefore sees `changelog` and `packages` empty.

(reference-user-config-errors)=

## Errors

A problem in the file, or in a hook, stops the release in the preflight check, before any step runs.
The release prints the problem under `Errors:` and exits with code 1.
The messages name the file or the hook:

| Problem | Message |
|---|---|
| `REPOPLONE_CONFIG` names a file that does not exist | The variable, and the path |
| The file is not valid TOML | The path, and the TOML error |
| A key that is not `release`, `release.hooks`, `before`, or `after` | The unknown key, and its table |
| A value of the wrong type, such as a string where a list is expected | The key, and what it must be |
| An entry without a colon, or with an empty part | `User hook '<entry>' must be of the form 'module:callable'` |
| A module that is not a file in the folder | `no module '<name>'`, and the expected path |
| A module that raises while it is imported | The exception |
| A callable that does not exist in the module, or is not callable | The name of the callable |

## Errors while the release runs

A `before` hook that raises, or returns a false value, stops the release with exit code 1.
The message names the hook.
A hook that calls `sys.exit()` counts as a raise, and so does an import that calls it.

An `after` hook that raises, or returns a false value, prints a warning that names the hook.
The other `after` hooks still run, and the exit code does not change.
A hook that calls `sys.exit()` is a warning too, because the release is published by then.
`KeyboardInterrupt` is not caught.

(reference-user-config-stages)=

## When the hooks run

| Event | `before` hooks | `after` hooks |
|---|---|---|
| Preflight check fails | Not run | Not run |
| A step fails | Run, before the first step | Not run |
| The release completes | Run | Run |
| You decline the final question | Run | Run |
| `--dry-run` | Run, with `dry_run` set | Run, with `dry_run` set |
| `--start-step` | Run | Run |
| `--no-user-hooks` | Not run, and the module is not imported | Not run |

`--no-user-hooks` is an option of `repoplone release`.
It skips the file entirely, including the import of its modules, so a broken hook does not stop that release.

```{seealso}
- {doc}`/how-to/user-hooks`, for a worked example.
- {doc}`/reference/release-steps`, for the steps of a release and the `local_step` a repository shares.
- {doc}`/reference/environment-variables`, for `REPOPLONE_CONFIG` and `XDG_CONFIG_HOME`.
```
