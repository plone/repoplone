---
myst:
  html_meta:
    "description": "Terms used in the repoplone documentation."
    "property=og:description": "Terms used in the repoplone documentation."
    "property=og:title": "Glossary"
    "keywords": "Plone, repoplone, glossary, component, package, area, base package"
---

(glossary)=

# Glossary

```{glossary}
:sorted:

area
  A part of a repository with its own towncrier configuration: a package, or the repository itself when `[repository.towncrier]` is set.
  `repoplone changelog check` reports, per area, whether a news fragment is required and present.

base package
  The package a component or package builds on, whose version `repoplone deps` reports and upgrades.
  The defaults are `Products.CMFPlone` for Plone, `@plone/volto` for Volto, and `@plone/aurora` for Aurora.

component
  An app that packages are developed and installed in, such as a Plone backend, a Volto site, or an Aurora site.
  Declared with a `[[component]]` table, or derived as `backend` and `frontend` when none is declared.

family
  The group a package belongs to by the first part of its type: `python` or `node`.
  Each family is released by its own release step.

news fragment
  A file in a news folder that describes one change, such as `news/42.bugfix`.
  towncrier writes the fragments into the changelog at release time and removes them.

primary package
  The package that stands for its family when a repository declares no components.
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
```
