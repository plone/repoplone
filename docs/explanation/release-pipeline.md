---
myst:
  html_meta:
    "description": "About the repoplone release pipeline: why a release is an ordered list of steps, what a dry run can and cannot show, and how to recover from a failed release."
    "property=og:description": "About the repoplone release pipeline: why a release is an ordered list of steps, what a dry run can and cannot show, and how to recover from a failed release."
    "property=og:title": "The release pipeline"
    "keywords": "Plone, repoplone, release, pipeline, steps, dry run, local_step"
---

(release-pipeline)=

# The release pipeline

`repoplone release` runs a release as an ordered list of steps.
This page explains why it works that way, and what that means when a release fails.

(release-pipeline-why)=

## A release is a sequence

A release of a Plone project does the same things in the same order every time.

1. Collect the news fragments into a changelog entry, and read it.
1. Choose the next version.
1. Write the changelog, the version file, and the compose files.
1. Version, build, and publish each Python package.
1. Version, build, and publish each Node package.
1. Commit, tag, and push.
1. Create a release on GitHub.

The order matters.
The changelog entry needs the version.
The packages need the changelog.
The tag must point to a commit that holds all of it.

repoplone makes each of these a step with an id: `changelog`, `version`, `repository`, `release_python`, `release_node`, `git`, `gh_release`, and `bye`.
The list of steps is the release.

(release-pipeline-points)=

## The point of no return

```{figure} /_static/explanation/release-zones.svg
:alt: The release steps in three zones. changelog and version write nothing. repository, release_python, and release_node change files and publish packages. git and gh_release make the release public.

The three zones of a release.
```

The first steps can stop without leaving a trace.
`changelog` and `version` write nothing.
They ask for confirmation, and answering no ends the release with nothing changed.

The middle steps change the working tree.
`repository` and the package steps write versions and changelogs, and delete news fragments.
They also publish packages, and a published version cannot be published again.

`git` pushes the commit and the tag.
After it, the release is public.

repoplone checks what it can before the first step.
It confirms that you can publish to PyPI and npm when a package needs it, and warns when it cannot create the GitHub release.
A release that fails these checks never starts.

(release-pipeline-dry-run)=

## What a dry run shows

`--dry-run` runs every step without writing release files, committing, tagging, or publishing.
It shows the changelog entry, the version, and the files each step would change.
For Node packages, it runs release-it in its own dry-run mode.

A dry run does not compile the `.po` files of each Python package.
It leaves no `.mo` files behind.
For each Python package it would publish, it runs `uv build`.
This catches a broken build before the real release.
It does leave `dist/` folders behind.

(release-pipeline-restart)=

## Restarting a failed release

A release can fail halfway, for instance when PyPI rejects an upload.
By then, the version file and the changelogs already hold the new version, and the news fragments are gone.
Starting over from the first step would build an empty changelog.

The state of a release lives in the files of the repository.
repoplone keeps no record of the steps that ran.
A restarted release takes the old version from the latest version tag, because the version file may already hold the new one.
The steps that write files still take care of a second run.
A restart from `release_python` sets nothing again for a package that already has the new version.
A restart from `repository` does not write a changelog entry that is already there.

Two facts make recovery possible anyway.
Until the `git` step, a release commits nothing.
Undoing the changes in tracked files returns the repository to its state before the release, and the release can run again from the start.
From the `git` step on, the steps act outside the files: on the remote, and on GitHub.

`--start-step` restarts the release from a given step.
The steps before it are skipped.
You give the version on the command line, because the skipped `version` step no longer computes it.

```shell
uvx repoplone@{{ repoplone_version }} release --start-step git 1.2.0
```

A restart is safe from `git` on.
It fits a release that published its packages and failed afterwards, or whose packages you published by hand.
The package steps also skip each package already published at that version.

(release-pipeline-custom)=

## A pipeline you can change

Projects differ at the edges.
A site may publish nothing to PyPI.
An add-on may have no GitHub release.
A team may want a message in its chat after each release.

`[repository.release]` in `repository.toml` replaces the list of steps.
It can drop steps, reorder them, and add steps of your own.
A step of your own is a Python function in the repository, registered as a `local_step`.
It receives the settings and the state of the release, and returns whether it succeeded.

repoplone validates the list when it reads the file.
`repoplone settings sanity-check` also imports each function.
A broken hook then fails before a release starts.

```{seealso}
- {doc}`/how-to/release`, to run a release.
- {doc}`/how-to/customize-the-release`, to change the steps.
- {doc}`/reference/release-steps`, for what each step reads and writes.
```
