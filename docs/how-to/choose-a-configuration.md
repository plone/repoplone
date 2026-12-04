---
myst:
  html_meta:
    "description": "Pick the repository.toml that fits your codebase: a single Python or Node package, a Plone add-on, a Plone project with or without a frontend, several packages per side, or a project on a Volto distribution."
    "property=og:description": "Pick the repository.toml that fits your codebase: a single Python or Node package, a Plone add-on, a Plone project with or without a frontend, several packages per side, or a project on a Volto distribution."
    "property=og:title": "Choose a configuration"
    "keywords": "Plone, repoplone, repository.toml, configuration, add-on, project, package, distribution"
---

(how-to-choose-a-configuration)=

# Choose a configuration

This guide shows you the `repository.toml` that fits each kind of codebase.
Find yours, copy the file, and change the names and the paths.

Every example follows specification 2.
{doc}`/reference/repository-toml` lists every key.

<!-- check: start -->

(how-to-choose-a-configuration-python)=

## A single Python package

A library or a tool, such as a pytest plugin, with its package at the root of the repository.

<!-- check: file python-package.toml -->
<!-- check: run python "$REPOSITORY/docs/_checks/validate.py" python-package.toml -->
```toml
spec_version = "2"

[repository]
name = "my-tool"
changelog = "CHANGELOG.md"
version = "version.txt"

[[package]]
type = "python"
name = "my-tool"
path = "."
changelog = "CHANGELOG.md"

[package.publishing]
mode = "local"
```

The package and the repository share one changelog.
`mode = "local"` uploads the package to PyPI on each release.

(how-to-choose-a-configuration-node)=

## A single Node package

A JavaScript or TypeScript package at the root of the repository.

<!-- check: file node-package.toml -->
<!-- check: run python "$REPOSITORY/docs/_checks/validate.py" node-package.toml -->
```toml
spec_version = "2"

[repository]
name = "my-library"
changelog = "CHANGELOG.md"
version = "version.txt"

[[package]]
type = "node"
name = "@my-org/my-library"
path = "."
changelog = "CHANGELOG.md"

[package.publishing]
mode = "local"
```

A Node package with `mode = "local"` is released with release-it.
{ref}`reference-requirements-node` lists what the package needs.

(how-to-choose-a-configuration-addon)=

## A Plone add-on

A Python package and its Volto add-on, developed together and published to PyPI and npm.

<!-- check: file addon.toml -->
<!-- check: run python "$REPOSITORY/docs/_checks/validate.py" addon.toml -->
```toml
spec_version = "2"

[repository]
name = "collective.events"
changelog = "CHANGELOG.md"
version = "version.txt"

[repository.towncrier]
settings = "towncrier.toml"

[[package]]
type = "python-plone"
name = "collective.events"
path = "backend"
changelog = "backend/CHANGELOG.md"

[package.publishing]
mode = "local"

[[package]]
type = "node-volto"
name = "@plone-collective/volto-events"
path = "frontend/packages/volto-events"
changelog = "frontend/packages/volto-events/CHANGELOG.md"

[package.publishing]
mode = "local"
```

`[repository.towncrier]` gives the repository news fragments of its own, for changes that belong to neither package.

(how-to-choose-a-configuration-backend)=

## A Plone project with only a backend

A site that uses the frontend that ships with Plone, or none.

<!-- check: file backend-only.toml -->
<!-- check: run python "$REPOSITORY/docs/_checks/validate.py" backend-only.toml -->
```toml
spec_version = "2"

[repository]
name = "my-site"
changelog = "CHANGELOG.md"
version = "version.txt"
container_images_prefix = "ghcr.io/my-org/my-site"
compose = ["docker-compose.yml"]

[[package]]
type = "python-plone"
name = "my.site"
path = "backend"
changelog = "backend/CHANGELOG.md"

[package.publishing]
mode = "none"
```

A project publishes nothing.
Its release is a version, a changelog, a tag, and the image tags in the compose file.

(how-to-choose-a-configuration-project)=

## A Plone project with a backend and a frontend

The layout cookieplone generates.
{doc}`/tutorials/adopt-in-an-existing-project` builds one step by step.

<!-- check: file project.toml -->
<!-- check: run python "$REPOSITORY/docs/_checks/validate.py" project.toml -->
```toml
spec_version = "2"

[repository]
name = "my-site"
changelog = "CHANGELOG.md"
version = "version.txt"
version_format = "calver"
container_images_prefix = "ghcr.io/my-org/my-site"
compose = ["docker-compose.yml"]

[[package]]
type = "python-plone"
name = "my.site"
path = "backend"
changelog = "backend/CHANGELOG.md"

[package.publishing]
mode = "none"

[[package]]
type = "node-volto"
name = "volto-my-site"
path = "frontend/packages/volto-my-site"
changelog = "frontend/packages/volto-my-site/CHANGELOG.md"

[package.publishing]
mode = "none"
```

`version_format = "calver"` versions the project by date, as many sites do.
Leave it out for semantic versions.
{doc}`/explanation/versioning` compares both.

A project that publishes its packages from a CI workflow sets `mode = "trusted"` instead of `"none"`.
{doc}`/how-to/authenticate` sets up that workflow.

(how-to-choose-a-configuration-several)=

## Several packages on one side

A project that splits its backend into more than one Python package.

<!-- check: file several.toml -->
<!-- check: run python "$REPOSITORY/docs/_checks/validate.py" several.toml -->
```toml
spec_version = "2"

[repository]
name = "my-site"
changelog = "CHANGELOG.md"
version = "version.txt"

[[package]]
type = "python-plone"
name = "my.site"
path = "backend"
changelog = "backend/CHANGELOG.md"
primary = true

[package.publishing]
mode = "none"

[[package]]
type = "python-plone"
name = "my.theme"
path = "backend/sources/my.theme"
changelog = "backend/sources/my.theme/CHANGELOG.md"

[package.publishing]
mode = "local"
```

Every package gets the version of the repository.
The {term}`primary package` names the backend component and carries its base package.
Without `primary = true`, the first package of the side is the primary one.

(how-to-choose-a-configuration-distribution)=

## A project on a Volto distribution

A frontend that builds on a Volto distribution instead of Volto itself.

<!-- check: file distribution.toml -->
<!-- check: run python "$REPOSITORY/docs/_checks/validate.py" distribution.toml -->
```toml
spec_version = "2"

[repository]
name = "my-intranet"
changelog = "CHANGELOG.md"
version = "version.txt"

[[package]]
type = "python-plone"
name = "my.intranet"
path = "backend"
changelog = "backend/CHANGELOG.md"
base_package = "kitconcept.intranet"

[package.publishing]
mode = "none"

[[package]]
type = "node-volto"
name = "volto-my-intranet"
path = "frontend/packages/volto-my-intranet"
changelog = "frontend/packages/volto-my-intranet/CHANGELOG.md"
base_package = "@kitconcept/volto-intranet"

[package.publishing]
mode = "none"
```

`base_package` names what each side builds on.
`repoplone deps upgrade` then upgrades the distribution rather than Plone or Volto.
{doc}`upgrade-a-volto-distribution` covers the frontend side.

<!-- check: stop -->

(how-to-choose-a-configuration-apps)=

## Several frontend apps

A repository that develops its frontend packages in a Volto app and an Aurora app needs `[[component]]` tables.
{doc}`declare-several-frontends` builds that file.

```{seealso}
- {doc}`create-a-repository-toml`, to have repoplone write the file for the packages it finds.
- {doc}`/reference/repository-toml`, for every key.
- {doc}`/explanation/repository-model`, for packages, families, and the primary package.
- {doc}`/explanation/components`, for when to declare components.
```
