---
myst:
  html_meta:
    "description": "Let repoplone settings init write a first repository.toml from the packages of a repository, preview it with --dry-run, and review it before the first release."
    "property=og:description": "Let repoplone settings init write a first repository.toml from the packages of a repository, preview it with --dry-run, and review it before the first release."
    "property=og:title": "Write the first repository file"
    "keywords": "Plone, repoplone, repository.toml, settings init, packages, adopt, configuration"
---

(how-to-write-a-first-file)=

# Write the first repository file

This guide shows you how to let repoplone write a first `repository.toml` for a repository you already have.
`repoplone settings init` reads the folders of the repository and writes one `[[package]]` table for each Python and Node package it finds.
It writes no other file.

<!-- check: start -->

(how-to-write-a-first-file-prepare)=

## Check the packages

Each package needs its own manifest: a `pyproject.toml` for a Python package, or a `package.json` for a Node package.
This example repository has one Python package at its root.
Create its files in a new folder.

<!-- check: file pyproject.toml -->
```toml
[project]
name = "my-tool"
version = "1.0.0"
description = "A tool to try repoplone."
requires-python = ">=3.12"
dependencies = []

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

Create the version file and the changelog that the file will point at.

```shell
echo "1.0.0" > version.txt
printf '# Changelog\n\n<!-- towncrier release notes start -->\n' > CHANGELOG.md
```

(how-to-write-a-first-file-preview)=

## Preview the file

Run the command with `--dry-run`.
It prints the file it would write, and writes nothing.

```shell
uvx repoplone@{{ repoplone_version }} settings init --dry-run
```

<!-- check: contains -->
```text
spec_version = "2"
[repository]
[[package]]
type = "python"
name = "my-tool"
path = "."
changelog = "CHANGELOG.md"
```

Run it from the root of the repository: the command reads the folder it runs in.
It names the repository after that folder.

(how-to-write-a-first-file-write)=

## Write the file

Run the command without the option.

```shell
uvx repoplone@{{ repoplone_version }} settings init
```

The command writes `repository.toml` at the root of the repository.
Then check that repoplone reads it as you meant.

```shell
uvx repoplone@{{ repoplone_version }} settings sanity-check
```

(how-to-write-a-first-file-detect)=

## Know what the command detects

The command looks at the files of each folder and decides what each entry is.

| Entry | Detected from | Written as |
|---|---|---|
| Repository name | The name of the folder | `name` in `[repository]` |
| Repository changelog | `CHANGELOG.md` or `CHANGES.md` at the root, or `CHANGELOG.md` when neither exists | `changelog` in `[repository]` |
| Repository version | Always `version.txt` | `version` in `[repository]` |
| Python package | A `pyproject.toml` with a `[project]` name | `type = "python-plone"` when the dependencies include `Products.CMFPlone`, else `type = "python"` |
| Node package | A `package.json` with a `name` | `type = "node-volto"` when it depends on `@plone/volto` or sits below a `mrs.developer.json`, `type = "node-aurora"` when it depends on `@plone/aurora`, else `type = "node"` |
| Towncrier | A `towncrier.toml` at the root | A `[repository.towncrier]` table |

The changelog of a package is the `CHANGELOG.md` or `CHANGES.md` in its folder.
When the folder has neither, the command writes `CHANGELOG.md` there and tells you to create it.

The command skips these folders, because they never hold a package of the repository.

- Folders whose name starts with a dot.
- The folders `node_modules`, `.venv`, `venv`, `dist` and `build`.
- The Volto checkout that mrs-developer puts in a frontend: the folder named `core`, and each folder that `mrs.developer.json` names as an output.
- A workspace root, which is a `package.json` with a `workspaces` key or with a `pnpm-workspace.yaml` beside it.

The command stops with an error when one folder holds both a `pyproject.toml` and a `package.json`, because a package is identified by its path.
Declare those packages by hand.

(how-to-write-a-first-file-review)=

## Review the file

The command writes what it can detect from the files, and leaves the choices to you.
Check these keys before you release:

- `[package.publishing]`: the command writes `mode = "none"` for each package.
  A first release publishes nothing.
  Set `mode = "local"` on a package that repoplone uploads, or `mode = "trusted"` on one that a workflow publishes.
  See {ref}`reference-settings-file-publishing`.
- `container_images_prefix` and `compose`: add them when the repository builds container images, to let a release update their tags.
- `[repository.release]`: add it to change the steps of a release.
  Without it, repoplone runs the default steps.

Create the files the notes name.
The command prints one note for each file that does not exist yet, such as `version.txt` or a changelog.
repoplone reads the version file on every command.
The file must exist before any command other than `settings init` runs.

(how-to-write-a-first-file-refuse)=

## Keep an existing file

The command never overwrites a `repository.toml`.
When the file exists, the command prints an error and exits with code `1`, with or without `--dry-run`.
To write a new file, edit the existing one, or move it out of the way first.

```{seealso}
- {doc}`choose-a-configuration`, for the file each kind of repository needs.
- {doc}`/reference/repository-toml`, for every key of the file.
- {doc}`/tutorials/adopt-in-an-existing-project`, to write the same file by hand, step by step.
- {ref}`cli-settings-init`, for every option of the command.
```

<!-- check: stop -->
