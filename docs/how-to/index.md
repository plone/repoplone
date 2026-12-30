---
myst:
  html_meta:
    "description": "Step-by-step guides for the tasks you do with repoplone: release, upgrade Plone or Volto, check news fragments, and configure CI."
    "property=og:description": "Step-by-step guides for the tasks you do with repoplone: release, upgrade Plone or Volto, check news fragments, and configure CI."
    "property=og:title": "How-to guides"
    "keywords": "Plone, repoplone, how-to guides"
---

(how-to-index)=

# How-to guides

Each guide solves one task, for a reader who knows what repoplone is.
If you do not, read {doc}`/explanation/index` first.
To learn repoplone by doing, follow {doc}`/tutorials/first-release`.

(how-to-index-setup)=

## Set up

{doc}`install`
: Run repoplone with uvx, pin its version, or add it to a project's development dependencies.

{doc}`choose-a-configuration`
: Pick the `repository.toml` that fits your codebase, from a single package to a project on a distribution.

{doc}`create-a-repository-toml`
: Let repoplone write a first `repository.toml` from the packages of your repository, then review it.

{doc}`authenticate`
: Set up PyPI, npm, and GitHub before the first release, with trusted publishing or with tokens.

{doc}`migrate-from-1x`
: Move a repository from repoplone 1, and its `repository.toml` from specification 1 to specification 2.

{doc}`stay-on-repoplone-1`
: Keep a repository on repoplone 1 until you are ready to migrate.

(how-to-index-release)=

## Release

{doc}`release`
: Preview the changelog, rehearse with a dry run, release, and recover from a release that failed.

{ref}`how-to-release-restart`
: What to do after each kind of failed release, from a refused upload to a rejected push.

{doc}`publish-several-packages`
: Publish a Python package and its Node packages from one workflow, with one approval of the `release` environment.

{doc}`customize-the-release`
: Drop or reorder release steps, and add a step of your own.

{doc}`user-hooks`
: Run a function of your own before and after a release, from a configuration file on your own machine.

{doc}`add-news-fragments`
: Describe a change in a news fragment, next to the package it belongs to.

(how-to-index-maintain)=

## Keep up to date

{doc}`upgrade-plone-or-volto`
: Check which Plone, Volto, or Aurora version each app uses, and upgrade one.

{doc}`upgrade-a-volto-distribution`
: Follow a Volto distribution, and stamp the Volto version when you release one.

{doc}`declare-several-frontends`
: Develop packages in a Volto app and an Aurora app side by side.

(how-to-index-ci)=

## Automate in CI

{doc}`check-news-in-ci`
: Check on every pull request that each changed package has a news fragment.

{doc}`use-in-github-actions`
: Drive GitHub Actions jobs from `repository.toml`: versions, image names, app matrices, and path filters.

(how-to-index-troubleshoot)=

## When something breaks

{doc}`troubleshoot`
: Go from a message or a symptom to its cause and its fix.

```{toctree}
:maxdepth: 1
:hidden:

install
choose-a-configuration
create-a-repository-toml
authenticate
migrate-from-1x
stay-on-repoplone-1
release
publish-several-packages
customize-the-release
user-hooks
add-news-fragments
upgrade-plone-or-volto
upgrade-a-volto-distribution
declare-several-frontends
check-news-in-ci
use-in-github-actions
troubleshoot
```
