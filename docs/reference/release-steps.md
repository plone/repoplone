---
myst:
  html_meta:
    "description": "The built-in steps of repoplone release, what each one reads and writes, what a dry run does, and the contract of a local_step."
    "property=og:description": "The built-in steps of repoplone release, what each one reads and writes, what a dry run does, and the contract of a local_step."
    "property=og:title": "Release steps"
    "keywords": "Plone, repoplone, release, steps, local_step, dry run, pipeline"
---

(reference-release-steps)=

# Release steps

This page lists the built-in steps of `repoplone release` and the contract of a step of your own.

(reference-release-steps-order)=

## Built-in steps

<!-- source: src/repoplone/release/steps/__init__.py -->

The steps run in this order unless `[repository.release] steps` sets another.

| Id | Title | Runs when |
|---|---|---|
| `changelog` | Display Changelog | always |
| `version` | Next version | always |
| `repository` | Update repository components | always |
| `release_python` | Release Python packages | the repository has an enabled Python package |
| `release_node` | Release Node packages | the repository has an enabled Node package |
| `git` | Commit changes, create tag | always |
| `gh_release` | Create GitHub release | always |
| `bye` | Summary and goodbye | always |

`dev_version`, titled Set the development version, is a built-in step outside this order.
It runs only when `[repository.release] steps` lists it, after `git`.

`repoplone settings release-steps` prints the configured order.
A step that fails stops the release with `Release failed: Release step <id> failed.` and exit code 1.

(reference-release-steps-preflight)=

## Checks before the first step

<!-- source: src/repoplone/commands/release.py, src/repoplone/utils/release.py -->

These checks run before the first step, in a dry run too.

| Check | Applies when | On failure |
|---|---|---|
| PyPI authentication: `UV_PUBLISH_TOKEN` is set, or `uv auth token <index>` succeeds for the package's index | a Python package has `mode = "local"` | error, exit code 1 |
| npm authentication: `npm whoami` succeeds, with `--registry <index>` when the index is not the default npm registry | a Node package has `mode = "local"` | error, exit code 1 |
| The repository changelog exists and has the line `<!-- towncrier release notes start -->` | repoplone writes the repository changelog itself, not a package at the root | error, exit code 1 |
| No tracked file has uncommitted changes | always | error, exit code 1; a warning in a dry run or with `--start-step` |
| The current branch is not behind or diverged from its upstream | the branch has an upstream branch | error, exit code 1; a warning in a dry run or with `--start-step` |
| The current branch is not ahead of its upstream | the branch has an upstream branch | warning |
| The current branch tracks an upstream branch, and HEAD is not detached | always | warning |
| The `origin` remote points to GitHub | the `gh_release` step runs | warning |
| `GITHUB_TOKEN` is set and can read the repository's releases | the `gh_release` step runs | warning |

After a warning, repoplone asks `Do you want to continue the release?`.
Answering no exits with code 0.

The `git` step commits every tracked change.
A restart with `--start-step` follows steps that already changed files.
There, uncommitted changes only give a warning.
Check that the warning lists only files the release wrote.

```{versionchanged} 2.0.0a5
The check compares the current branch with its upstream branch.
A branch behind or diverged from it stops the release, and a branch ahead of it, or without an upstream, gives a warning.
```

The comparison starts with a fetch of the upstream remote, which updates its remote-tracking branches, also in a dry run.
If the fetch fails, for example offline, repoplone warns that the comparison was skipped and goes on.
A release that restarts with `--start-step` may already hold a release commit of its own, which is ahead of the upstream branch.
Such a restart therefore never fails on being ahead.

(reference-release-steps-each)=

## What each step does

<!-- source: src/repoplone/release/steps/*.py, src/repoplone/utils/release.py, src/repoplone/utils/_git.py, src/repoplone/utils/_github.py -->

`changelog`
: Builds the draft of the repository changelog entry from the news fragments, and prints it.
  Asks `Continue?`.
  Writes nothing.

`version`
: Computes the next version from the `desired_version` argument.
  Without the argument, a semver repository shows a menu of versions, and a calver repository computes the next one.
  When the current version is a development version, such as `1.0.1.dev0`, the first option of the menu is the version it leads to, `1.0.1`.
  Fails when the version is not valid, is not higher than the current one, or already exists as a git tag.
  Writes nothing.

`repository`
: Writes the changelog entry to the repository changelog, after the line `<!-- towncrier release notes start -->`.
  Deletes the repository's news fragments when `[repository.towncrier]` exists.
  Writes the new version to the `version` file.
  A rerun does not write the entry again when the changelog already has it for the new version.
  It finds the entry when the first heading below the start marker of the changelog, at any level, carries the new version as a whole token.
  A towncrier `title_format` that leaves the version out of that heading gets the entry a second time.
  In each `compose` file, replaces the old version with the new one in image tags.
  When the old version is a development version, the latest version tag counts as the old version, since no image has a development version as its tag.
  It only changes `image:` lines that contain `container_images_prefix`, or every `image:` line when the prefix is empty.
  A tag can be the plain version, such as `app-backend:1.0.0`, or a variable default, such as `app-backend:${VERSION:-1.0.0}`.

`release_python`
: For each enabled Python package, in file order:
  compiles its `.po` files,
  sets its version with hatch,
  builds its changelog with towncrier and deletes its news fragments,
  and copies that changelog to each app whose `changelog_package` names the package.
  With `mode = "local"`, it then empties `dist/`, runs `uv build`, and runs `uv publish --publish-url <index>`.
  With `mode = "trusted"` or `"none"`, it stops after the changelog: a workflow uploads a `trusted` package, and a `none` package is not uploaded.
  It fails when uv skips a file, and prints the warning of uv.
  It skips a package whose version is already on its index, when repoplone can read that index: PyPI and TestPyPI.
  On any other index it does not check, and a restart uploads the package again.
  On a restart from this step, a package that already has the new version is not set and its changelog is not built again.

`release_node`
: For each enabled Node package, converts the version to semantic versioning syntax, such as `1.0.0-alpha.1`.
  With `mode = "trusted"` or `"none"`, it writes the version to `package.json`, builds the changelog with towncrier, and copies it to apps as above.
  It writes `package.json` back with an indentation of two spaces.
  With `mode = "local"`, it runs `npx release-it --ci --no-git --no-github.release` in the package folder.
  release-it sets the version and builds the changelog, and never publishes.
  Then it runs `npm publish` on the tarball that release-it packed, attached to the terminal.
  The index is passed as the registry unless it is the default npm registry.
  When npm does not publish the tarball, repoplone keeps it in the git directory of the repository, for a restart from this step.
  It skips a package whose version is already on its registry.

`git`
: Runs `git commit -am "Release <version>"`.
  Creates the annotated tag `<version>`, without a `v` prefix.
  Pushes the tag, then the branch, to `origin`.
  With `args = { push_branch = false }`, it pushes the tag only, and prints `Left the push of the branch to a later step`.
  `dev_version` is such a step.
  A push that `origin` rejects fails the step, with `Release failed: Push to origin failed`.

`gh_release`
: Creates a GitHub release for the tag, with the repository changelog entry as its body.
  The release targets the branch the release runs on, or the commit when `HEAD` is detached.
  Without a token, or when `origin` is not on GitHub, it prints a message and goes on.
  When GitHub refuses the release, the step fails.
  The token comes from `GITHUB_TOKEN`, or from `gh auth token` after a confirmation in an interactive terminal.

`bye`
: Prints `Completed the release of version <new> from version <old>`.

`dev_version`
: Sets the next development version after the released one.
  A final release goes to the next micro version: `1.4.11` gives `1.4.12.dev0`.
  A prerelease goes to the next one of its kind: `2.0.0b1` gives `2.0.0b2.dev0`.
  Writes the version to the `version` file and to every enabled package, in the format of its family.
  A Python package gets it with hatch, such as `1.4.12.dev0`.
  A Node package gets it in `package.json` as a prerelease, such as `1.4.12-dev.0` or `2.0.0-beta.2.dev.0`.
  Then it runs `git commit -am <message>` and pushes the branch to `origin`.
  `args.message` sets the message, where `{version}` stands for the development version.
  The default is `Back to development: {version}`.
  A push that `origin` rejects fails the step, with `Release failed: Push to origin failed`.
  A repository with `version_format = "calver"` cannot list this step: loading `repository.toml` fails with an error that says so.

(reference-release-steps-dry-run)=

## Dry run

<!-- source: src/repoplone/utils/release.py, release_backend and release_frontend -->

`repoplone release --dry-run` runs every step with these differences.

| Step | In a dry run |
|---|---|
| `changelog` | Same as a release. |
| `version` | Same as a release. |
| `repository` | Prints `Would update` for each file and writes nothing. |
| `release_python` | Runs `uv build` for each package with `mode = "local"`. Compiles no `.po` files, sets no version, writes no changelog, publishes nothing. |
| `release_node` | Runs `release-it --dry-run` for every Node package with `mode = "local"`. |
| `git` | Skipped. |
| `gh_release` | Skipped. |
| `dev_version` | Prints `Would set` with each version, and `Skipped committing` with the message. Writes, commits and pushes nothing. |
| `bye` | Same as a release. |

A dry run leaves a `dist/` folder in each Python package with `mode = "local"`.

(reference-release-steps-restart)=

## Restarting a release

<!-- source: src/repoplone/release/pipeline.py, src/repoplone/release/steps/version.py -->

`--start-step <id>` skips the steps before `<id>`.
The release prints them as `(skipped)`.
`--start-step` also accepts the specification 1 ids `release_backend` and `release_frontend`.

When the start step comes after `version`, give the version as the `desired_version` argument.
A version equal to the content of the `version` file is used as it is.
This is the case once `repository` has run.
Any other version must be higher than the content of the `version` file, and must not exist as a tag.

A restart takes the old version from the latest version tag reachable from HEAD.
The tag of the new version is skipped.
A release that was tagged already does not count as its own predecessor.
Without such a tag, the restart takes the old version from the `version` file.
Once `repository` has run, that file holds the new version.
The tag is what counts then.
The compose files then get the right replacement, and `bye` prints the right old version.

A restart from `repository` writes the changelog entry only when the changelog has no entry for the new version.

A restart from `release_python` resumes each package that already has the new version.
It does not set the version or build the changelog of that package again.
It builds the package and uploads it.

A restart from `release_node` resumes a Node package that already has the new version in the same way.
It does not set the version or build the changelog again.
When the failed run kept its tarball for that package and version, the restart publishes that tarball with npm and does not run release-it.
The tarball holds the files of the first run, such as `README.md`.
Otherwise the restart runs release-it with `--no-increment`, then publishes the package with npm.
For a package whose `after:bump` hook builds the changelog with towncrier, release-it stops when the changelog already has the version.
The restart then publishes nothing, and {ref}`how-to-release-restart-published` says what to do.

The kept tarball is in a `repoplone` folder inside the git directory of the repository, which `git rev-parse --absolute-git-dir` reports.
Its name is the package name with the slash of a scope written as `%2F`, then the version, such as `@acme%2Faddon@1.0.0.tgz`.
Git does not track that folder, so no commit includes the tarball.
repoplone deletes the tarball once npm published it.
A normal run never publishes a kept tarball, and a dry run neither keeps nor uses one.

A restart from `gh_release` builds the release body from the entry of the new version in the repository changelog.
The steps that write that entry did not run.
The release targets the branch the restart runs on.

The package steps skip each package already published at that version.
A registry that cannot be reached counts as not published.

A restart from `dev_version` writes the development version again.
It commits only when a tracked file changed, so after a commit whose push failed, it pushes only.

`git` and `dev_version` fail when `origin` rejects the push, and `gh_release` fails when GitHub refuses the release.
Each ends with `Release failed:` and exit code 1.

{ref}`how-to-release-restart` gives the recovery for each case.

(reference-release-steps-local)=

## `local_step`

<!-- source: src/repoplone/release/steps/local_step.py -->

A registry entry with `function = "local_step"` calls a function of your own.

```toml
[repository.release.registry.notify]
function = "local_step"
title = "Notify the team"
args = { entrypoint = "scripts.release:notify", channel = "releases" }
```

`args.entrypoint`
: Required.
  The form is `module.path:callable`.
  repoplone puts the root of the repository first on `sys.path` before it imports the module.
  The import runs in the environment that runs repoplone.
  Under `uvx`, that environment holds only repoplone and its dependencies, plus what `--with` or `--with-editable` adds.
  A hook that imports a package from the project, or any package repoplone does not depend on, fails with `ImportError`.
  `repoplone settings sanity-check` reports the failure:

  ```text
  Settings sanity check failed:
    - step 'notify': ModuleNotFoundError: No module named 'requests'
  ```

  Two ways give the hook the project's packages.
  Pass each one with `--with`: `uvx --with requests repoplone release`.
  Or run repoplone inside the project's environment: `uv run repoplone release`, when the project has repoplone as a dependency.
  repoplone does not run hooks in the project's environment on its own.

Other keys of `args`
: Passed to the callable as keyword arguments.

The callable has this signature.

```python
def notify(step_id, title, settings, state, **kwargs) -> bool:
    if state.dry_run:
        return True
    channel = kwargs["channel"]
    print(f"Released {state.next_version}, telling {channel}")
    return True
```

| Argument | Value |
|---|---|
| `step_id` | The registry key, such as `notify`. |
| `title` | The step title. |
| `settings` | The repository settings. `settings.backend` and `settings.frontend` give the primary Python and Node packages. |
| `state` | The release state. See the next table. |

| `state` attribute | Value |
|---|---|
| `dry_run` | `True` in a dry run. A step of your own should then change nothing. |
| `original_version` | The version before the release. |
| `next_version` | The new version, once `version` has run. |
| `version_format` | `"semver"` or `"calver"`. |
| `changelog` | The complete changelog entry of the release, the text that `gh_release` sends to GitHub. Empty before `version` sets the next version. |
| `packages` | One item per enabled package, in document order. Empty before `version` sets the next version. See the next table. |

repoplone fills `changelog` and `packages` as soon as it knows the next version, before any step deletes news fragments.
A step that runs before `version` sees them empty.
A restart with `--start-step` fills them the same way, including when it skips the `version` step.

For each version, repoplone reads the entry from the changelog file when the file already has it, as a restart finds it.
Otherwise repoplone drafts it from the news fragments.
The `repository` step keeps the entry it writes in `changelog`.
When a package owns the repository changelog, `gh_release` reads the entry back from that file after the package's own build.
`changelog` then holds the text that `gh_release` sent.
Without a GitHub release, `changelog` keeps the drafted entry.

Each item of `packages` has these attributes.

| Item attribute | Value |
|---|---|
| `name` | The package name, such as `acme.core`. |
| `family` | `python` or `node`. |
| `version` | The version in the format of the package: `2.0.0a1` for a Python package, `2.0.0-alpha.1` for a Node package. |
| `path` | The folder of the package, as a `pathlib.Path`. |
| `publishing_mode` | `local`, `trusted` or `none`, as the package declares it. |
| `changelog` | The changelog entry of this version of the package. |
| `published` | `True` when repoplone uploaded this version, in this run or in an earlier run that a restart resumes. |

`published` stays `False` for the modes `trusted` and `none`, and in a dry run.
It stays `False` until the release step of the package's family has uploaded it, so a step between two package steps sees the real state.
A restart that skips `release_python` or `release_node` counts that family's packages as published, because an earlier run released them.

A return value that is false fails the release.
`repoplone settings sanity-check` imports every entrypoint and reports the ones that fail.

```{seealso}
- {doc}`/explanation/release-pipeline`, for why the release is a list of steps.
- {doc}`/how-to/customize-the-release`, to add, drop, or reorder steps.
- {ref}`cli-release`, for the options of the command.
```
