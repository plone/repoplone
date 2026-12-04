---
myst:
  html_meta:
    "description": "The path for CI: check news fragments on every pull request, feed GitHub Actions jobs from repository.toml, and publish with trusted publishing."
    "property=og:description": "The path for CI: check news fragments on every pull request, feed GitHub Actions jobs from repository.toml, and publish with trusted publishing."
    "property=og:title": "I am wiring CI"
    "keywords": "Plone, repoplone, CI, GitHub Actions, news fragments, trusted publishing"
---

(start-ci)=

# I am wiring CI

At the end of this path, every pull request checks its news fragments.
Your workflows build only the components that changed, and a workflow publishes the packages of each release.

(start-ci-need)=

## You need

- A repository with a specification 2 `repository.toml`.
- GitHub Actions, and the right to change the repository's workflows and settings.

`repoplone release` asks for confirmations and runs on a maintainer's computer.
CI checks pull requests, and can publish what a release tagged.

(start-ci-steps)=

## Follow these steps

1. {doc}`/how-to/check-news-in-ci` fails a pull request when a changed package has no news fragment.
2. {doc}`/how-to/use-in-github-actions` reads the settings in a first job, and builds only the components that changed.
3. {ref}`how-to-authenticate-trusted` lets a workflow publish the packages to PyPI and npm, without a stored token.
4. {ref}`reference-settings-file-checks` explains why `repoplone settings sanity-check` belongs in the checks of a pull request.

(start-ci-further)=

## Going further

- {doc}`/reference/github-outputs` lists every output the commands give a workflow.
- {doc}`/explanation/news-fragments` explains how `changelog check` decides which areas need a fragment.

(start-ci-breaks)=

## If something breaks

- {doc}`/how-to/troubleshoot` goes from a message to its fix.
- {doc}`/reference/exit-codes` lists what each exit code means.
- {doc}`/reference/environment-variables` lists the variables and commands repoplone uses.
