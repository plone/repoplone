---
myst:
  html_meta:
    "description": "Change the steps of repoplone release: drop or reorder built-in steps, and add a step of your own with local_step."
    "property=og:description": "Change the steps of repoplone release: drop or reorder built-in steps, and add a step of your own with local_step."
    "property=og:title": "Customize the release"
    "keywords": "Plone, repoplone, release, steps, local_step, hook, pipeline"
---

(how-to-customize-the-release)=

# Customize the release

This guide shows you how to change the steps that `repoplone release` runs.
You can drop steps, reorder them, and add steps of your own.

(how-to-customize-the-release-list)=

## See the current steps

List the steps of the repository, in the order they run.

```shell
uvx repoplone@{{ repoplone_version }} settings release-steps
```

(how-to-customize-the-release-drop)=

## Drop a step

Add a `[repository.release]` table to `repository.toml`, and list the steps to keep.
This list skips the GitHub release.

```toml
[repository.release]
steps = ["changelog", "version", "repository", "release_python", "release_node", "git", "bye"]
```

A repository without Node packages never runs `release_node`.
You can leave it in the list.

(how-to-customize-the-release-add)=

## Add a step of your own

Write the step as a Python function in the repository, for instance in `scripts/release.py`.

```python
def notify(step_id, title, settings, state, **kwargs):
    if state.dry_run:
        print(f"Would announce {state.next_version} in {kwargs['channel']}")
        return True
    print(f"Announcing {state.next_version} in {kwargs['channel']}")
    return True
```

The function must return a true value.
A false value fails the release.

Register the function, and add its id to the list of steps.

```toml
[repository.release]
steps = ["changelog", "version", "repository", "release_python", "release_node", "git", "notify", "gh_release", "bye"]

[repository.release.registry.notify]
function = "local_step"
title = "Announce the release"
args = { entrypoint = "scripts.release:notify", channel = "releases" }
```

`entrypoint` names the module and the function, relative to the root of the repository.
The other keys of `args` reach the function as keyword arguments.

```{important}
`uvx repoplone` imports the step in its own environment, which holds repoplone and its dependencies only.
The step can import modules from the root of the repository.
It cannot import the project's packages, nor libraries that repoplone does not install.
`sanity-check` then reports `ModuleNotFoundError`.
```

To give the step a package of the repository, install it next to repoplone with `--with-editable` and its folder.
Run every repoplone command that loads the step this way, the release included.

```shell
uvx --with-editable backend repoplone@{{ repoplone_version }} settings sanity-check
```

For a library from PyPI, use `--with` and its name instead.

```shell
uvx --with requests repoplone@{{ repoplone_version }} settings sanity-check
```

Another way runs repoplone in the environment of the project.
When the project lists repoplone as a dependency, `uv run` gives the step every package the project installs.

```shell
uv run repoplone settings sanity-check
```

(how-to-customize-the-release-note)=

## Write the release note

A step can keep the changelog entry of the release, for instance to publish it on a website.
The step reads the entry from `state.changelog`.
This example writes it to `release-notes/<version>.md`.

```python
from pathlib import Path


def release_note(step_id, title, settings, state, **kwargs):
    """Write the changelog entry of the release to a file."""
    target = Path(settings.root_path) / kwargs["directory"] / f"{state.next_version}.md"
    if state.dry_run:
        print(f"Would write {target.name}")
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(state.changelog)
    print(f"Wrote {target.name}")
    return True
```

Place the step after `gh_release`.
The step then reads the entry that GitHub received, including for a package that owns the repository changelog.

```toml
[repository.release]
steps = ["changelog", "version", "repository", "release_python", "release_node", "git", "gh_release", "release_note", "bye"]

[repository.release.registry.release_note]
function = "local_step"
title = "Write the release note"
args = { entrypoint = "scripts.release:release_note", directory = "release-notes" }
```

A dry run prints `Would write` with the file name, and writes nothing.
A release writes the file, with the same entry that the GitHub release carries.

```{seealso}
- {ref}`reference-release-steps-local`, for the state a step receives, including `changelog` and `packages`.
```

(how-to-customize-the-release-choose)=

## Choose a local step or a user hook

Use a `local_step`, as on this page, when the repository needs the step, and everyone who releases it must run it.
It is listed in `repository.toml`, so it travels with the repository.

Use a user hook when the step is yours alone.
It sits in a configuration file on your machine, runs before or after the release in every repository you release, and does not change any repository.
Read {doc}`user-hooks`.

(how-to-customize-the-release-check)=

## Check the configuration

Validate the file and import every step of your own.

```shell
uvx repoplone@{{ repoplone_version }} settings sanity-check
```

The command prints `Settings OK` and the number of steps.
It reports each entrypoint it cannot import, and exits with code 1.

Then rehearse the release.

```shell
uvx repoplone@{{ repoplone_version }} release --dry-run minor
```

```{seealso}
- {ref}`reference-release-steps-local`, for the arguments a step receives.
- {ref}`reference-settings-file-release`, for every key of `[repository.release]`.
```
