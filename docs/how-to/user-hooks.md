---
myst:
  html_meta:
    "description": "Run a function of your own before and after repoplone release, from a configuration file on your own machine."
    "property=og:description": "Run a function of your own before and after repoplone release, from a configuration file on your own machine."
    "property=og:title": "Run your own hooks around a release"
    "keywords": "Plone, repoplone, release, hooks, user configuration, before, after"
---

(how-to-user-hooks)=

# Run your own hooks around a release

This guide shows you how to run a function of your own before and after `repoplone release`.
The hooks come from a configuration file on your own machine, so they run in every repository you release, and only for you.

Use a `local_step` when the whole team runs the step, because the step belongs to the repository.
Use a user hook when only you want it, on your machine, in every repository.
Read {doc}`customize-the-release` for the first.

<!-- check: start -->

(how-to-user-hooks-file)=

## Write the configuration file

Create the file `config.toml` in the folder `~/.config/repoplone`.
List the hooks of each stage in the table `[release.hooks]`.

<!-- check: file .config/repoplone/config.toml -->
```toml
[release.hooks]
before = ["hooks:check_environment"]
after = ["hooks:release_note"]
```

Each entry names a module and a function, separated by a colon.
The module is a file next to the configuration file, so `hooks:check_environment` is the function `check_environment` of `hooks.py` in the same folder.

If `XDG_CONFIG_HOME` is set, repoplone reads `config.toml` from `$XDG_CONFIG_HOME/repoplone` instead.
The variable `REPOPLONE_CONFIG` names another file, and repoplone then fails if that file does not exist.

(how-to-user-hooks-functions)=

## Write the hooks

Write the functions in `hooks.py`, in the same folder.
Each one takes the arguments of a release step, and it must return `True`.

<!-- check: file .config/repoplone/hooks.py -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; package_repo hooks -->
```python
import shutil
import subprocess
from pathlib import Path


def check_environment(step_id, title, settings, state, **kwargs):
    """Stop the release when git is not installed."""
    if shutil.which("git") is None:
        print("git is not installed, so the release stops here.")
        return False
    return True


def release_note(step_id, title, settings, state, **kwargs):
    """Write the changelog entry of the release, with the commit it was made from."""
    # The command runs in a subprocess: the hook can only import repoplone and its
    # dependencies, and a program on the PATH is always available.
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=settings.root_path,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    target = Path(settings.root_path) / "release-notes" / f"{state.next_version}.md"
    if state.dry_run:
        print(f"Would write {target.name}")
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"{state.changelog}\nReleased from commit {commit}.\n")
    print(f"Wrote {target.name}")
    return True
```

Each hook receives the step id, the title, the repository settings, and the pipeline state.
The step id is `user_before` before the release, and `user_after` after it.
The title is `User hook before the release`, or `User hook after the release`.

The state holds the fields of {ref}`reference-user-config-state`.
Before the release, `state.next_version` holds the argument of the command as given, such as `minor`, or is empty when you give none, because the version step has not run yet.
After the release, `state.changelog` holds the entry of the release, and `state.packages` holds the released packages.

Why does `release_note` call `git` in a subprocess?
Under `uvx`, the environment holds only repoplone and its dependencies.
A Python package that your project uses is not importable from a hook, but a program on the `PATH` runs.

(how-to-user-hooks-check)=

## Check the hooks

Run a dry run in a repository.
The hooks run in a dry run too, with `state.dry_run` set, so a hook must not change anything when it is set.

<!-- check: stdin y y y y -->
```shell
uvx repoplone@{{ repoplone_version }} release --dry-run minor
```

A hook that cannot be imported stops the release before any step runs.
Its message names the hook, and the command exits with code 1.

Use `--no-user-hooks` to run the release without the hooks of the file, for instance to release a repository that a hook does not support.

<!-- check: stdin y y y y -->
```shell
uvx repoplone@{{ repoplone_version }} release --no-user-hooks --dry-run minor
```

The hooks also run when you restart a release with `--start-step`.
Read {ref}`how-to-release-restart` before you restart a release.

<!-- check: stop -->

(how-to-user-hooks-failures)=

## When a hook fails

A `before` hook that raises an exception, or returns a false value, stops the release with exit code 1.
The message names the hook, and no step has run yet.

An `after` hook that fails prints a warning that names the hook.
The other `after` hooks still run, and the exit code does not change.
The `after` hooks run once the steps have finished, even when you answer no to the last question, because the release is published by then.
They do not run when another step fails or you decline an earlier question.

```{seealso}
- {doc}`/reference/user-config`, for every key of the file and the arguments of a hook.
- {doc}`/reference/exit-codes`, for the exit codes of `release`.
```
