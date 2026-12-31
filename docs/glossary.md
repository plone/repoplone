---
myst:
  html_meta:
    "description": "Terms used in the repoplone documentation."
    "property=og:description": "Terms used in the repoplone documentation."
    "property=og:title": "Glossary"
    "keywords": "Plone, repoplone, glossary, app, package, area, base package"
---

(glossary)=

# Glossary

```{glossary}
:sorted:

app
  Where packages are developed and installed, such as a Plone backend, a Volto site, or an Aurora site.
  Declared with an `[[app]]` table, or derived as `backend` and `frontend` when none is declared.
  Early 2.0 pre-releases called it a component.

area
  A part of a repository with its own towncrier configuration: a package, or the repository itself when `[repository.towncrier]` is set.
  `repoplone changelog check` reports, per area, whether a news fragment is required and present.

base package
  The package an app or package builds on, whose version `repoplone deps` reports and upgrades.
  The defaults are `Products.CMFPlone` for Plone, `@plone/volto` for Volto, and `@plone/aurora` for Aurora.

family
  The group a package belongs to by the first part of its type: `python` or `node`.
  Each family is released by its own release step.

news fragment
  A file in a news folder that describes one change, such as `news/42.bugfix`.
  towncrier writes the fragments into the changelog at release time and removes them.

primary package
  The package that stands for its family when a repository declares no apps.
  Marked with `primary = true`, or the first package of its family in `repository.toml`.

release step
  One stage of `repoplone release`, such as `changelog`, `version`, or `git`.
  `[repository.release]` sets which steps run, and in which order.

specification
  The version of the `repository.toml` format, set with `spec_version`.
  A file without `spec_version` follows specification 1.

Volto distribution
  A Volto add-on that bundles Volto with a set of add-ons and settings, used as the base package of a Volto app instead of `@plone/volto`.

workspace
  The folder of a Node app that holds its `package.json`, its lockfile, and, for Volto, its `mrs.developer.json`.

Plone
  The content management system that a Plone backend builds on, published to PyPI as `Products.CMFPlone`.
  See [plone.org](https://plone.org).

Volto
  The React frontend of Plone, published to npm as `@plone/volto`.
  A Volto app pins its version in `mrs.developer.json`.

Aurora
  A frontend for Plone, published to npm as `@plone/aurora`.
  An Aurora app pins its version as a pnpm config dependency in `pnpm-workspace.yaml`.

cookieplone
  The tool that generates Plone projects and add-ons from templates, with a `repository.toml` for repoplone.
  See [cookieplone](https://github.com/plone/cookieplone).

add-on
  A package that extends Plone or Volto, installed in a site rather than run on its own.
  An add-on repository often holds a Python package and a Volto or Aurora add-on released together.

backend
  The Python side of a Plone site: Plone and the packages that extend it.
  Without `[[app]]` tables, repoplone names the app of the primary Python package `backend`.

frontend
  The Node side of a Plone site: a Volto or Aurora app and its add-ons.
  Without `[[app]]` tables, repoplone names the app of the primary Node package `frontend`.

towncrier
  The tool that builds changelogs from {term}`news fragments <news fragment>`.
  repoplone runs it for every package and for the repository.
  See [towncrier](https://towncrier.readthedocs.io).

release-it
  The tool that releases a Node package with `mode = "local"` to npm.

lockfile
  The file that pins every installed version of an app: `uv.lock` for a backend, `pnpm-lock.yaml` for a frontend.
  `repoplone deps upgrade` refreshes it through `make <app>-install`.

bump keyword
  A word that names the next version relative to the current one, such as `minor`, `patch`, `a`, or `rc`.
  `repoplone versions next` lists each keyword with the version it gives.

pre-release
  A version before a final release, such as `1.0.0a1` or `1.0.0rc1`.
  A Node package gets the same version in semantic versioning syntax, such as `1.0.0-alpha.1`.

trusted publishing
  A way to publish to PyPI or npm from a CI workflow without a stored token.
  The registry trusts the workflow, which gets a short-lived credential for one upload.

placeholder release
  A release of `0.0.0` that `repoplone publishing setup` publishes for a new npm package, so that npm accepts a trusted publisher for it.
  The real releases come later, from the workflow.

pending publisher
  A trusted publisher that PyPI keeps for a project that does not exist yet.
  The first upload from the workflow creates the project.

dry run
  A run of `repoplone release --dry-run`, which walks through every step without committing, tagging, or publishing.
```
