---
myst:
  html_meta:
    "description": "Release a Plone project repository with repoplone: preview the changelog, rehearse with a dry run, release, and recover from a release that failed."
    "property=og:description": "Release a Plone project repository with repoplone: preview the changelog, rehearse with a dry run, release, and recover from a release that failed."
    "property=og:title": "Release a repository"
    "keywords": "Plone, repoplone, release, dry run, version, changelog, start-step"
---

(how-to-release)=

# Release a repository

This guide shows you how to release a repository with `repoplone release`.
It assumes the repository has a `repository.toml` file and news fragments to release.

(how-to-release-prepare)=

## Prepare the working tree

Switch to the branch you release from, and update it.

```shell
git switch main
git pull --ff-only
```

Check that the working tree is clean.

```shell
git status --short
```

The release commit includes every tracked file with changes.
repoplone refuses to start a release while a tracked file has uncommitted changes.
Commit or stash them first.

repoplone also compares the branch with its upstream branch, after fetching it.
A branch behind its upstream stops the release: pull or rebase first.
A branch ahead of it gives a warning, because the release pushes those commits along.

(how-to-release-preview)=

## Preview the changelog and the version

Print the changelog entry the release will write.

```shell
uvx repoplone@{{ repoplone_version }} changelog preview
```

Print the next version for each bump keyword.

```shell
uvx repoplone@{{ repoplone_version }} versions next
```

Pick the keyword that gives the version you want, such as `minor` or `a`.

(how-to-release-dry-run)=

## Rehearse with a dry run

Run the release with `--dry-run` and the keyword.

```shell
uvx repoplone@{{ repoplone_version }} release --dry-run minor
```

repoplone runs every step, and prints what it would change.
It does not commit, tag, push, or publish.
It does build each Python package with `mode = "local"`, and leaves a `dist/` folder in it.
The release empties that folder before it builds again.

(how-to-release-run)=

## Release

Run the same command without `--dry-run`.

```shell
uvx repoplone@{{ repoplone_version }} release minor
```

repoplone prints the changelog entry and asks you to continue.
It then shows the new version and asks again.
It then releases the packages, pushes the commit and the tag, and creates the GitHub release, without asking.
The last step prints a summary and asks for a final confirmation, after everything is done.

```{warning}
After the second confirmation, the release publishes and pushes without asking again.
A version published to PyPI or npm cannot be published again, even after you delete it there.
Rehearse with a dry run first.
```

In a calver repository, leave out the keyword.
repoplone computes the next version.

```shell
uvx repoplone@{{ repoplone_version }} release
```

In a semver repository, leaving out the keyword shows a menu of versions to choose from.

(how-to-release-without-questions)=

## Release without questions

A script, a CI job, or an agent runs the release with no one to answer its questions.
Without an answer, the release stops with `Aborted.` and exit code 1.
Add `--yes` to answer yes to every question.

```shell
uvx repoplone@{{ repoplone_version }} release --yes minor
```

repoplone prints each question followed by `yes`, so the output shows what it answered.
That includes the question after the warnings of the checks before the release.
Read the warnings in the output: they do not stop the release.

Without a keyword or a version, a semver repository takes the first version of the menu.
Pass the keyword or the version when the first option is not the one you want.

With `--yes`, repoplone does not offer to use the token of the GitHub CLI.
Set `GITHUB_TOKEN` for the GitHub release.

Rehearse first with the same options and `--dry-run`.

```shell
uvx repoplone@{{ repoplone_version }} release --yes --dry-run minor
```

(how-to-release-restart)=

## Recover from a failed release

When a step fails, repoplone prints `Release failed:`, the step, and the reason.
It exits with code 1.
What to do next depends on how far the release got.
Fix the cause first in every case.

(how-to-release-restart-unpublished)=

### Before any package was published

Until the `git` step, a release commits nothing.
It refuses to start with uncommitted changes in tracked files.
Every change in a tracked file therefore comes from the release.

Undo those changes, then run the release again with the same version.

```shell
git restore --staged --worktree -- .
uvx repoplone@{{ repoplone_version }} release 1.2.0
```

(how-to-release-restart-published)=

### After a package was published

When a package reached PyPI or npm, the release cannot start over.
Publish the packages that are missing by hand.
For a Python package, its `dist/` folder already holds the build.
Upload it from the package folder.

```shell
uv publish
```

Then restart the release from the `git` step, with the version of the release that failed.

```shell
uvx repoplone@{{ repoplone_version }} release --start-step git 1.2.0
```

A restart from `release_python` skips the packages on PyPI and uploads the others.
It does not set the version of a package, or build its changelog, when the package already has the new version.
A restart from `release_node` does the same for the Node packages on npm.

(how-to-release-restart-npm)=

### When npm did not publish a Node package

When `npm publish` fails, or you stop it at its login or one-time code prompt, repoplone keeps the tarball it packed.
It prints the name of the tarball and keeps it in a `repoplone` folder inside the git directory of the repository.
That folder is outside the working tree, so no commit can include the tarball.

Fix the cause, for example by logging in to npm again, then restart from `release_node` with the version of the release that failed.

```shell
uvx repoplone@{{ repoplone_version }} release --start-step release_node 1.2.0
```

When the kept tarball belongs to that package and version, the restart publishes it and does not run release-it.
The tarball holds the files of the first run, such as `README.md`, which the release hooks add and remove.
repoplone deletes the tarball once npm published it.
If npm fails again, the tarball stays for another restart.

Without a kept tarball, for example on another computer, the restart runs release-it again, which packs the package again.
For a package whose `after:bump` hook builds the changelog with towncrier, release-it stops when the changelog already has the version.
The restart then fails and prints what to do.
Check that the files the release hooks add are in the package folder, such as `README.md`.
Publish the package by hand from its folder, then follow {ref}`how-to-release-restart-published`.

(how-to-release-restart-push)=

### When the push failed

When `origin` rejects the push, the `git` step fails.
repoplone prints `Release failed: Push to origin failed`, with the reason from git, and exits with code 1.
The release commit and its tag exist only in your clone.
The `gh_release` step does not run.

Push the branch and the tag yourself.

```shell
git push origin HEAD
git push origin 1.2.0
```

(how-to-release-restart-github)=

### When the GitHub release failed

When GitHub refuses the release, the `gh_release` step fails.
repoplone prints `Release failed: Release 1.2.0 failed to be created`, with the status and the message from GitHub, and exits with code 1.
The tag is already on `origin`.
The release itself is complete.

Create the GitHub release yourself, with the new entry of the repository changelog as its notes.

```shell
gh release create 1.2.0 --title 1.2.0 --notes-file release-notes.md
```

Or restart from the `gh_release` step.
It builds the release notes from the entry of the version in the repository changelog.
It creates the release on the branch the restart runs on.

```shell
uvx repoplone@{{ repoplone_version }} release --start-step gh_release 1.2.0
```

(how-to-release-step-ids)=

### List the step ids

To list the step ids of the repository, run this command.

```shell
uvx repoplone@{{ repoplone_version }} settings release-steps
```

```{seealso}
- {doc}`authenticate`, to set up PyPI, npm, and GitHub before the first release.
- {doc}`/explanation/release-pipeline`, for why a release runs as steps.
- {doc}`/reference/release-steps`, for what each step writes.
```
