---
myst:
  html_meta:
    "description": "Upgrade a repository from repoplone 1 to repoplone 2, and migrate its repository.toml from specification 1 to specification 2."
    "property=og:description": "Upgrade a repository from repoplone 1 to repoplone 2, and migrate its repository.toml from specification 1 to specification 2."
    "property=og:title": "Migrate from repoplone 1"
    "keywords": "Plone, repoplone, upgrade, migrate, repository.toml, specification 2"
---

(how-to-migrate-from-1x)=

# Migrate from repoplone 1

This guide shows you how to move a repository from repoplone 1 to repoplone 2.
The move has two independent steps: upgrade the tool, then migrate `repository.toml` when you are ready.

(how-to-migrate-from-1x-upgrade)=

## Upgrade repoplone

Run repoplone 2 against the repository as it is.

```shell
uvx repoplone@{{ repoplone_version }} versions current
```

A `repository.toml` without a `spec_version` key follows specification 1.
repoplone 2 reads it as repoplone 1 did, with the same release steps, the same changelog headings, and the same version labels.

repoplone warns about settings that specification 2 drops: `repository.managed_by_uv`, `backend.path`, `frontend.path`, and a `repository.compose` written as a string.
Each command lists them in a `Warnings` box on the error output, after its own output.

<!-- check: start -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo warnings fake-project; repoplone versions current > /dev/null -->
```text
╭─ Warnings ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╮
│ - Setting repository.managed_by_uv is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file.    │
│ - Setting backend.path is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file.                │
│ - Setting frontend.path is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file.               │
│ - Setting repository.compose as `str` is deprecated and not supported in spec 2. Run `repoplone settings migrate` to convert this file. │
╰─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
```
<!-- check: stop -->

The warnings block nothing.
They list what the migration will change.

(how-to-migrate-from-1x-changes)=

## Check what changes for every repository

<!-- source: CHANGELOG.md (2.0.0a1, 2.0.0a2), news/ fragments 123-136, and a diff of the command trees of 1.1.4 and main -->

These changes apply whatever specification the file follows.
Check scripts, `Makefile` targets, and CI jobs for each of them.

| Change | What to do |
|---|---|
| repoplone 2 needs Python 3.11 or later. | Use Python 3.11 or later where repoplone runs. |
| `repoplone changelog` shows its help. The draft moved to `repoplone changelog preview`. | Replace `repoplone changelog` with `repoplone changelog preview`. |
| `repoplone release` refuses to start while a tracked file has uncommitted changes. A dry run and a restart with `--start-step` only warn. | Commit or stash changes before a release. |
| `repoplone release` refuses to start when the repository changelog has no `<!-- towncrier release notes start -->` line. | Add the line where new releases go. |
| `repoplone release` refuses a post release, such as `1.0.0.post1`, when the repository has a Node package. | Use another bump keyword. |
| A release changes the version in compose files only in the tags of the repository's own images: the `image:` lines that contain `container_images_prefix`. | Move any other version you expect a release to update into an image tag, or update it yourself. |
| A `repository.toml` that cannot be loaded prints `Error:` and exits with code 1. A missing file still exits with code 0. | Fix the file if a CI job now fails. |
| repoplone looks for `repository.toml` only in the current folder and its parents. | Run repoplone from inside the repository. |
| A release checks that uv is version 0.8.15 or later. | Upgrade uv. |

To find the old changelog command and the old release step ids in a repository, run this command at its root.

```shell
grep -rnE 'repoplone(@[^ ]+)? changelog( *$| *[>|;&])|release_(backend|frontend)' Makefile .github
```

It lists each line to update, and skips `changelog preview` and `changelog check`.

repoplone 2 adds commands too: `changelog check`, `settings migrate`, `settings github-outputs`, and `--package` for `deps stamp-volto-version`.
No command of repoplone 1 was removed.

(how-to-migrate-from-1x-pin)=

## Pin repoplone 2 in the repository

Before you migrate the file, make every caller of repoplone use version 2.

```{important}
repoplone 1 reads a specification 2 file without an error, but finds no packages in it.
It exits with code 0.
A `Makefile` or a workflow that still runs repoplone 1 then gets empty values, and fails later or not at all.
```

`uvx repoplone` without a version runs repoplone 1 while repoplone 2 is in alpha.
The `Makefile` of a cookieplone project calls it that way.
List every call at the root of the repository.

```shell
grep -rn "repoplone" Makefile .github
```

Pin each call to the version you upgrade to, such as `uvx repoplone@{{ repoplone_version }}`.
{doc}`install` shows how to keep the version in one `Makefile` variable.

(how-to-migrate-from-1x-preview)=

## Preview the migration

Print the migrated file without writing it.

```shell
uvx repoplone@{{ repoplone_version }} settings migrate --dry-run
```

The command lists every change it makes.
It does the following.

- It adds `spec_version = "2"` at the top of the file.
- It turns `[backend.package]` and `[frontend.package]` into `[[package]]` tables, each with its `type` and `primary = true`.
- It turns `compose` into a list.
- It removes `repository.managed_by_uv`, `backend.path`, and `frontend.path`.
- It moves each package's `towncrier_settings` and `section` into its `towncrier` table, as `towncrier.settings` and `towncrier.section`.
- It removes `repository.towncrier.enabled`, and removes a `[repository.towncrier]` table that names no settings file, because specification 1 treated such a table as off.
- It renames the release step ids `release_backend` and `release_frontend` to `release_python` and `release_node`.

It keeps the comments and the layout of the file.
It leaves tables it does not know, such as `[cookieplone]`, alone.

<!-- check: start -->

For example, this specification 1 file:

<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo migrate fake-project; cat repository.toml -->
```toml
[repository]
name = "fake-project"
managed_by_uv = true
changelog = "CHANGELOG.md"
version = "version.txt"
container_images_prefix = "ghcr.io/organization/fake-project"
compose = "docker-compose.yml"

[backend]
path = "backend"

[backend.package]
name = "fake.project"
path = "backend"
changelog = "backend/CHANGELOG.md"
towncrier_settings = "backend/pyproject.toml"
publish = false

[frontend]
path = "frontend"

[frontend.package]
name = "fake-project"
path = "frontend/packages/fake-project"
changelog = "frontend/packages/fake-project/CHANGELOG.md"
towncrier_settings = "frontend/packages/fake-project/towncrier.toml"
publish = false
```

becomes this specification 2 file:

<!-- check: run repoplone settings migrate --dry-run -->
```toml
spec_version = "2"

[repository]
name = "fake-project"
changelog = "CHANGELOG.md"
version = "version.txt"
container_images_prefix = "ghcr.io/organization/fake-project"
compose = ["docker-compose.yml"]

[[package]]
type = "python-plone"
primary = true
name = "fake.project"
path = "backend"
changelog = "backend/CHANGELOG.md"
towncrier.settings = "backend/pyproject.toml"

[package.publishing]
mode = "none"

[[package]]
type = "node-volto"
primary = true
name = "fake-project"
path = "frontend/packages/fake-project"
changelog = "frontend/packages/fake-project/CHANGELOG.md"
towncrier.settings = "frontend/packages/fake-project/towncrier.toml"

[package.publishing]
mode = "none"
```

Before the file, the command lists its changes.

<!-- check: run repoplone settings migrate --dry-run -->
```text
- Removed deprecated repository.managed_by_uv
- Removed deprecated backend.path
- Removed deprecated frontend.path
- Turned repository.compose into a list
- Replaced publish = false of fake.project with mode = "none": change it to mode = "trusted" if a workflow publishes it with trusted publishing
- Replaced publish = false of fake-project with mode = "none": change it to mode = "trusted" if a workflow publishes it with trusted publishing
- Declared fake.project as type = "python-plone"
- Declared fake-project as type = "node-volto"
- Changelog sections will now be titled fake.project, fake-project, rather than Backend / Frontend. Add `towncrier.section = "Backend"` to a package to keep the old heading.
```

<!-- check: stop -->

(how-to-migrate-from-1x-apply)=

## Migrate the file

Write the migrated file, then validate it.

```shell
uvx repoplone@{{ repoplone_version }} settings migrate
uvx repoplone@{{ repoplone_version }} settings sanity-check
```

The command validates the result against the specification 2 schema before it writes anything.

(how-to-migrate-from-1x-review)=

## Review the result

Check these points before you commit the new file.

Release step ids
: A specification 2 file accepts only `release_python` and `release_node`.
  Update scripts and CI jobs that pass `--start-step release_backend` or `--start-step release_frontend`.
  `--start-step` still accepts the old ids.

Changelog headings
: In the repository changelog, package sections are now titled with the package name instead of `Backend` and `Frontend`.
  To keep an old heading, add `towncrier.section = "Backend"` or `towncrier.section = "Frontend"` to the package.

Comments
: A comment between the end of `[frontend.package]` and the next table can be lost.
  The command reports each such comment so you can restore it.

Release hooks
: `settings.backend` and `settings.frontend` still return the primary package of each family.
  Existing `local_step` hooks keep working.

(how-to-migrate-from-1x-components)=

## Declare components

To develop the packages in more than one app, add components after the migration.
`--components` writes the derived `backend` and `frontend` components as tables.
It works on a file that is already in specification 2.

```shell
uvx repoplone@{{ repoplone_version }} settings migrate --components
```

```{seealso}
- {doc}`declare-several-frontends`, to go on from there.
- {doc}`/reference/repository-toml-spec-1`, for each specification 1 key and its specification 2 form.
- {doc}`/explanation/repository-model`, for why specification 2 exists.
```
