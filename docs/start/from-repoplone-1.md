---
myst:
  html_meta:
    "description": "The path for a repository that releases with repoplone 1: check what changes, pin repoplone 2, and migrate repository.toml."
    "property=og:description": "The path for a repository that releases with repoplone 1: check what changes, pin repoplone 2, and migrate repository.toml."
    "property=og:title": "I use repoplone 1"
    "keywords": "Plone, repoplone, repoplone 1, migrate, upgrade, specification 2"
---

(start-from-repoplone-1)=

# I use repoplone 1

At the end of this path, your repository runs repoplone 2 with a specification 2 `repository.toml`, and its `Makefile` and workflows call the new version.

(start-from-repoplone-1-need)=

## You need

- A repository with a `repository.toml` that repoplone 1 reads.
- [uv](https://docs.astral.sh/uv/) and git.
- Python 3.11 or later where repoplone runs.

(start-from-repoplone-1-steps)=

## Follow these steps

1. {ref}`how-to-migrate-from-1x-changes` lists what changes for every repository, with a command that finds the lines to update.
2. {ref}`how-to-migrate-from-1x-pin` pins repoplone 2 in the `Makefile` and the workflows.
3. {ref}`how-to-migrate-from-1x-preview` shows the migrated file before it is written.
4. {ref}`how-to-migrate-from-1x-apply` writes and validates it.
5. {ref}`how-to-migrate-from-1x-review` checks the release step ids and the changelog headings.
6. {doc}`/how-to/release` with `--dry-run` rehearses the first release on repoplone 2.

Not ready yet?
{doc}`/how-to/stay-on-repoplone-1` keeps the repository on repoplone 1.

(start-from-repoplone-1-further)=

## Going further

- {doc}`/explanation/repository-model`, for why specification 2 exists.
- {doc}`/how-to/declare-several-frontends`, for what specification 2 allows that specification 1 does not.
- {doc}`ci`, for the new CI commands.

(start-from-repoplone-1-breaks)=

## If something breaks

- {doc}`/how-to/troubleshoot` goes from a message to its fix.
- {doc}`/reference/repository-toml-spec-1` gives the specification 2 form of every key.
- {ref}`reference-settings-file-checks` explains the warnings a file can give.
- {doc}`/reference/exit-codes` lists what each exit code means.
