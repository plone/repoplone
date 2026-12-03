---
myst:
  html_meta:
    "description": "Every repoplone command, with its arguments, options, and defaults."
    "property=og:description": "Every repoplone command, with its arguments, options, and defaults."
    "property=og:title": "Command line"
    "keywords": "Plone, repoplone, CLI, commands, options"
---

(reference-cli)=

# Command line

This page lists every repoplone command, with its arguments and options.
It is generated from the command line itself.
It matches the repoplone version these pages document.

Run any command with `--help` for the same information in the terminal.
Every command reads the `repository.toml` file of the repository it runs in.

(reference-cli-groups)=

## Command groups

| Group | Purpose |
|---|---|
| {ref}`changelog <cli-changelog>` | Preview the next changelog, and check for missing news fragments. |
| {ref}`deps <cli-deps>` | Report, check, and upgrade the base packages of the repository's components. |
| {ref}`release <cli-release>` | Release the repository and its packages. |
| {ref}`settings <cli-settings>` | Show, validate, and migrate `repository.toml`, and print CI outputs. |
| {ref}`versions <cli-versions>` | Report current and next versions, and the versions of the base packages. |

(reference-cli-commands)=

## Commands

```{include} ../_generated/cli-commands.md
```

```{seealso}
- {doc}`repository-toml`, for the file every command reads.
- {doc}`exit-codes`, for what each exit code means.
```
