---
myst:
  html_meta:
    "description": "Where a repoplone release runs and who publishes the packages: a release on a maintainer's computer, publishing by repoplone or by CI through trusted publishing, and the trade-offs."
    "property=og:description": "Where a repoplone release runs and who publishes the packages: a release on a maintainer's computer, publishing by repoplone or by CI through trusted publishing, and the trade-offs."
    "property=og:title": "Release workflows"
    "keywords": "Plone, repoplone, release, workflow, CI, trusted publishing, PyPI, npm"
---

(explanation-release-workflows)=

# Release workflows

This page explains where a repoplone release runs, and who uploads the packages to PyPI and npm.

(explanation-release-workflows-local)=

## A release runs on a maintainer's computer

`repoplone release` asks questions.
It shows the changelog entry, then the version, and waits for a confirmation each time.
It has no option to answer them in advance.

The questions fit the moment.
A release is the one moment when a person reads the changelog as a whole, and checks the version before it becomes permanent.
A version published to PyPI or npm can never be published again.

So a maintainer runs the release, from a clone of the repository.
CI does the work around it.
It checks the news fragments of every pull request, builds and tests each app, and can publish what the release tagged.

(explanation-release-workflows-publish)=

## Two ways to publish

The release writes the versions and the changelogs, commits, tags, and pushes in every case.
The packages reach PyPI and npm in one of two ways.

repoplone publishes
: Packages use `mode = "local"`, the default.
  The release builds each package and uploads it, with the maintainer's credentials: a PyPI token or a `uv auth` login, and an npm login.
  Everything happens in one command, on one computer.

CI publishes
: Packages set `mode = "trusted"`.
  The release creates the tag and the GitHub release.
  A workflow that starts on the GitHub release builds the packages and uploads them through trusted publishing.

(explanation-release-workflows-tradeoffs)=

## Trade-offs

With repoplone publishing, the release is one command and needs no workflow.
The maintainer's computer holds long-lived credentials, and the packages are built there.
A failed upload stops the release halfway, and the maintainer finishes it by hand.

With CI publishing, no long-lived credential exists.
The registry trusts the workflow, and every package is built on a clean runner from the tagged commit.
PyPI and npm both recommend it.
A failed upload leaves the release complete in git.
The upload can then be retried from CI, without another release.

The cost is a workflow to maintain, and a split between two places.
The changelog and the tag come from the maintainer's computer, and the packages from CI.

repoplone publishes itself through CI.

(explanation-release-workflows-github)=

## The GitHub release

The `gh_release` step creates the GitHub release with the maintainer's token.
A workflow that listens for published releases starts from it.

GitHub starts no workflow for a release created with the `GITHUB_TOKEN` of another workflow.
That is one more reason to run `repoplone release` from a computer.

A repository with several trusted packages publishes them all from one workflow.
Only that workflow's publish job asks for the approval, as {ref}`how-to-publish-several-packages` explains.

```{seealso}
- {doc}`/how-to/authenticate`, to set up either way of publishing.
- {doc}`/how-to/publish-several-packages`, to publish several packages from one workflow.
- {doc}`release-pipeline`, for the steps of a release.
- {doc}`/how-to/use-in-github-actions`, for the workflows around a release.
```
