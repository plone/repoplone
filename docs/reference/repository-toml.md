---
myst:
  html_meta:
    "description": "Every key of repository.toml specification 2: the repository, its packages, its apps, its news fragments, and its release pipeline."
    "property=og:description": "Every key of repository.toml specification 2: the repository, its packages, its apps, its news fragments, and its release pipeline."
    "property=og:title": "repository.toml"
    "keywords": "Plone, repoplone, repository.toml, configuration, specification 2, package, app"
---

(reference-settings-file)=

# `repository.toml`

This page lists every key of a `repository.toml` file that follows specification 2.

```{versionadded} 2.0.0a1
Specification 2, with `[[package]]` tables.
```

```{note}
This page applies to files that start with `spec_version = "2"`.
A file without `spec_version` follows specification 1, the format of repoplone 1: see {doc}`repository-toml-spec-1`.
Every guide on this site uses specification 2.
```

(reference-settings-file-lookup)=

## Location

<!-- source: src/repoplone/settings/parser.py, find_settings_file and parse_config -->

repoplone looks for `repository.toml` in the current folder, then in each parent folder up to the root of the file system.
The first file found wins.
Every relative path in the file is relative to the folder that holds it.

Without a file, every command prints `Did not find a repository.toml file.` and exits with code 0.
A file that is present but cannot be loaded prints `Error: <reason>` and exits with code 1.
`repoplone <command> --help` works without a file.

(reference-settings-file-checks)=

## Checks on load

<!-- source: src/repoplone/settings/__init__.py, src/repoplone/settings/schema_check.py, src/repoplone/commands/settings.py -->

repoplone checks every `[[package]]` and `[[app]]` table against the specification 2 schema when it loads the file.
It reports two kinds of problems:

- An unknown key, with the closest known key when there is one.
- A key that does not apply to the type of the table, such as `plone_versions` on a `node-volto` package.

Each command lists one warning per problem in a `Warnings` box on the error output, after its own output.
The command goes on.
The file still loads.
An unknown key has no effect.

<!-- check: start -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo unknown-key fake-multi-package; repoplone settings migrate > /dev/null 2>&1; python3 -c "import pathlib; p = pathlib.Path('repository.toml'); p.write_text(p.read_text().replace('towncrier.settings', 'towncrer.settings', 1))"; repoplone settings dump > /dev/null -->
```text
╭─ Warnings ──────────────────────────────────────────────────────────────────────╮
│ - [[package]] #1 (acme.core): unknown key 'towncrer'. Did you mean 'towncrier'? │
╰─────────────────────────────────────────────────────────────────────────────────╯
```

`repoplone settings sanity-check` reports the same problems as failures, and exits with code 1.
Run it in CI to catch a mistyped key.

<!-- check: exit 1 -->
<!-- check: run repoplone settings sanity-check -->
```text
Settings sanity check failed:
  - [[package]] #1 (acme.core): unknown key 'towncrer'. Did you mean 'towncrier'?
```
<!-- check: stop -->

A specification 1 file gives a warning for each setting that specification 2 drops instead.
See {doc}`repository-toml-spec-1`.

(reference-settings-file-example)=

## Example

```toml
spec_version = "2"

[repository]
name = "my-project"
changelog = "CHANGELOG.md"
version = "version.txt"
container_images_prefix = "ghcr.io/my-org/my-project"
compose = ["docker-compose.yml"]

[repository.towncrier]
settings = "towncrier.toml"
section = "Project"

[[package]]
type = "python-plone"
name = "my.project"
path = "backend"
changelog = "backend/CHANGELOG.md"

[package.publishing]
mode = "none"

[[package]]
type = "node-volto"
name = "volto-my-project"
path = "frontend/packages/volto-my-project"
changelog = "frontend/packages/volto-my-project/CHANGELOG.md"

[package.publishing]
mode = "none"
```

(reference-settings-file-top)=

## Top level

<!-- source: src/repoplone/settings/spec.py -->

| Key | Type | Required | Description |
|---|---|---|---|
| `spec_version` | string | yes | `"2"` or `"2.0"`. It must be a quoted string. Without it, the file follows specification 1. |
| `[repository]` | table | yes | The repository. See {ref}`reference-settings-file-repository`. |
| `[[package]]` | array of tables | no | One table per package. See {ref}`reference-settings-file-package`. |
| `[[app]]` | array of tables | no | One table per app. Without any, repoplone derives the apps. See {ref}`reference-settings-file-app`. |

A specification 2 file must not contain `[backend]` or `[frontend]` tables.
repoplone refuses them and points to `repoplone settings migrate`.

(reference-settings-file-repository)=

## `[repository]`

<!-- source: src/repoplone/settings/__init__.py, src/repoplone/settings/spec.py -->

| Key | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes | | The name of the repository. It names the release in changelogs and in the GitHub release. |
| `changelog` | path | no | `CHANGELOG.md` | The repository changelog. |
| `version` | path | no | `version.txt` | The file that holds the repository version. |
| `version_format` | string | no | `"semver"` | `"semver"` or `"calver"`. See {doc}`/explanation/versioning`. |
| `container_images_prefix` | string | no | `""` | The prefix of the container image names. An app's image is `<prefix>-<app name>`. |
| `compose` | list of paths | no | `[]` | Compose files. A release replaces the old version with the new one in the tags of the images that match `container_images_prefix`. |
| `issues_url` | string | no | derived | The issue tracker. Defaults to `https://github.com/<owner>/<repository>/issues` when the `origin` remote is on GitHub. |
| `description` | string | no | `""` | A short description of the repository, for add-on listings. See {ref}`reference-settings-file-listing`. |
| `documentation_url` | string | no | `""` | The documentation site, for add-on listings. |
| `keywords` | list of strings | no | `[]` | Keywords, for add-on listings. |
| `[repository.towncrier]` | table | no | | News fragments for the repository as a whole. See {ref}`reference-settings-file-towncrier`. |
| `[repository.release]` | table | no | | The release pipeline. See {ref}`reference-settings-file-release`. |

A `[repository]` table replaces the built-in defaults as a whole.
`changelog` and `version` fall back to `CHANGELOG.md` and `version.txt` when the table leaves them out.

`compose` must be a list.
`managed_by_uv` is not part of specification 2: repoplone reads it from the backend's `pyproject.toml`.

(reference-settings-file-towncrier)=

## `towncrier` tables

<!-- source: src/repoplone/utils/_towncrier.py -->

A `towncrier` table points to a towncrier configuration.

```{versionchanged} 2.0.0a2
Packages use `towncrier.settings` and `towncrier.section`, instead of `towncrier_settings` and `section`.
`[repository.towncrier]` no longer accepts `enabled`.
```
It appears once as `[repository.towncrier]` and once in each `[[package]]`, as `towncrier.settings` and `towncrier.section`.

| Key | Type | Default in `[repository.towncrier]` | Default in a `[[package]]` | Description |
|---|---|---|---|---|
| `settings` | path | `towncrier.toml` | the package's `towncrier.toml`, else its `pyproject.toml` | The towncrier configuration file. |
| `section` | string | `Project` | the package name | The heading of this part in the repository changelog. |

A `[repository.towncrier]` table turns on news fragments for the repository as a whole.
An empty table turns them on with both defaults.
Without the table, the repository has no news fragments of its own.

Each value must be a non-empty string.
An `enabled` key, or any other key, is an error.

(reference-settings-file-package)=

## `[[package]]`

<!-- source: src/repoplone/utils/__init__.py, src/repoplone/settings/spec.py, src/repoplone/_types/repository.py -->

| Key | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | string | yes | | The package type. See {ref}`reference-settings-file-types`. |
| `name` | string | yes | | The distribution name on PyPI, or the package name on npm. An empty name disables the package. |
| `path` | path | yes | | The folder of the package. `"."` is the root of the repository. |
| `changelog` | path | yes | | The package changelog. |
| `code_path` | path | no | `"src"` | The source folder, relative to `path`. |
| `publishing` | table | no | `mode = "local"` | How and where the package is published. See {ref}`reference-settings-file-publishing`. |
| `publish` | boolean | no | | Deprecated. `true` reads as `mode = "local"`, and `false` as `mode = "none"`. See {ref}`reference-settings-file-publishing`. |
| `primary` | boolean | no | `false` | Marks the primary package of its family. Without it, the first package of the family is primary. |
| `apps` | list of strings | no | | The apps that install this package. Only with `[[app]]` tables. |
| `base_package` | string | no | by type | The package this one builds on. Only on `python-plone`, `node-volto`, and `node-aurora`. |
| `python_version` | string | no | from `pyproject.toml`, else `"3.13"` | The Python version used to build the package. Python types only. |
| `python_versions` | list of strings | no | from `pyproject.toml` | The supported Python versions. Python types only. |
| `plone_versions` | list of strings | no | from `pyproject.toml` | The supported Plone versions. `python-plone` only. |
| `towncrier` | table | no | | See {ref}`reference-settings-file-towncrier`. |
| `description` | string | no | from the manifest, else `[repository]` | A short description of the package, for add-on listings. See {ref}`reference-settings-file-listing`. |
| `documentation_url` | string | no | from the manifest, else `[repository]` | The documentation of the package, for add-on listings. |
| `issues_url` | string | no | from the manifest, else `[repository]` | The issue tracker of the package, for add-on listings. |
| `keywords` | list of strings | no | from the manifest, else `[repository]` | Keywords, for add-on listings. They replace the repository keywords. |
| `media` | array of tables | no | `[]` | Images and videos, for add-on listings. See {ref}`reference-settings-file-listing`. |

Every package needs a `changelog`.
A `[[package]]` has no default changelog.
repoplone reports the package by name when it is missing.

Two packages must not share a name or a path.
A family has at most one package with `primary = true`.

`base_package` only has an effect on the primary package of a family.
Set on another package, it gives a warning.

In a file with `[[app]]` tables, the apps own the base packages.
There, `primary` and `base_package` on a package give a warning and have no effect.

`towncrier_settings` and a flat `section` key belong to specification 1.
repoplone refuses them, and names the `towncrier.settings` or `towncrier.section` key to use instead.

(reference-settings-file-publishing)=

### Publishing

```{versionadded} 2.0.0a3
```

<!-- source: src/repoplone/utils/__init__.py, src/repoplone/_types/repository.py, src/repoplone/schemas/repository-v2.json -->

A `[package.publishing]` table says how a package is published.

| Key | Type | Default | Description |
|---|---|---|---|
| `mode` | string | `"local"` | `"local"`: `repoplone release` uploads the package. `"trusted"`: a CI workflow publishes it with trusted publishing, and the release bumps the version, writes the changelog, tags, and creates the GitHub release, but uploads nothing and skips the registry authentication check. `"none"`: the package is never published. |
| `index` | URL | the PyPI upload URL for Python packages, and the npm registry for Node packages | The registry the package is published to. With `local`, repoplone uploads there and checks authentication and existing versions against it. With `trusted`, the index is only reported, for the workflow to use. |

A package without a `publishing` table is `local`.
The `index` must be an `http` or `https` URL.

With `local`, repoplone checks whether a version already exists in the registry.
A restart then skips the packages that were published before a failure.
It reads the JSON API of PyPI and of TestPyPI.
For any other Python index, repoplone cannot read the versions reliably.
It does not check.
A restart uploads the package again, and the index rejects the duplicate.
For npm, it reads the package document of the registry.
For a Node package, repoplone passes the index to `npm publish` only when it is another registry than the default npm registry.
Then it passes the index as `--registry`, which wins over the `publishConfig` registry of the package.
For a scoped package, it also passes the index as `--@<scope>:registry`, which wins over the registry that the npm configuration sets for the scope.
Without an index, or with the default npm registry, npm's own configuration decides the registry, so the `publishConfig` registry and the scope registry apply.

Set `publish` and `publishing` together and loading the file fails.

```{deprecated} 2.0.0a3
Use a `[package.publishing]` table instead of `publish`.
`publish = true` reads as `mode = "local"`, and `publish = false` reads as `mode = "none"`.
The key still works, and the load warns about it.
```

`repoplone settings migrate` rewrites `publish` as a `publishing` table.
For `publish = false`, it writes `mode = "none"`, and asks you to change it to `"trusted"` where a workflow publishes the package.

(reference-settings-file-listing)=

### Listing metadata

```{versionadded} 2.0.0a4
```

<!-- source: src/repoplone/utils/_listing.py, src/repoplone/utils/__init__.py -->

A service that builds add-on listings reads the description, links, keywords, and media of each package.
`repoplone metadata` prints them as JSON, with every fallback resolved, so the service needs neither the rules below nor the manifests.

A package's `description`, `documentation_url`, `issues_url`, and `keywords` come from its `[[package]]` table.
A key the table leaves out comes from the package's manifest, then from `[repository]`.
The values in `repository.toml` only override the manifest for the listing: PyPI and npm still read the manifest.

| Key | `pyproject.toml` | `package.json` |
|---|---|---|
| `description` | `project.description` | `description` |
| `documentation_url` | the `project.urls` entry labeled `Documentation`, `Docs`, or `Doc` | `homepage` |
| `issues_url` | the `project.urls` entry labeled `Issues`, `Issue Tracker`, `Bug Tracker`, `Bugs`, `Bug Reports`, or `Tracker` | `bugs`, or its `url` |
| `keywords` | `project.keywords` | `keywords` |

`project.urls` labels match without regard to case, spaces, or punctuation: `bug-tracker` matches `Bug Tracker`.
A package's `keywords` replace those of the repository: the two lists are not merged.
The last fallback for `issues_url` is the repository's, which is derived from the `origin` remote when `[repository]` leaves it out.

Each `[[package.media]]` table describes one image or video, as an absolute URL.
`media` has no fallback.
No app key is needed: the package type, such as `node-volto` or `node-aurora`, says which frontend the media shows.

| Key | Type | Required | Default | Description |
|---|---|---|---|---|
| `url` | string | yes | | An absolute `http` or `https` URL. |
| `type` | string | no | `"image"` | `"image"` or `"video"`. |
| `caption` | string | no | | The caption, also used as alternative text. |

```toml
[[package.media]]
url = "https://example.com/block-editor.png"
caption = "Editing the block in the sidebar"

[[package.media]]
url = "https://www.youtube.com/watch?v=..."
type = "video"
caption = "Two-minute walkthrough"
```

A `media` table with another key, without `url`, or with another `type` gives a warning, like any key the schema rejects.

(reference-settings-file-types)=

### Package types

<!-- source: src/repoplone/_types/repository.py, PACKAGE_FAMILIES, DEFAULT_BASE_PACKAGES, PACKAGE_TYPE_ALIASES -->

| Type | Family | Default `base_package` | Released with |
|---|---|---|---|
| `python-plone` | python | `Products.CMFPlone` | uv |
| `python` | python | | uv |
| `node-volto` | node | `@plone/volto` | release-it |
| `node-aurora` | node | `@plone/aurora` | release-it |
| `node` | node | | release-it |

repoplone also reads two older names.
`backend` stands for `python-plone`, and `frontend` stands for `node-volto`.
`repoplone settings migrate` writes the current names.

(reference-settings-file-app)=

## `[[app]]`

```{versionadded} 2.0.0a2
As `[[component]]`.
```

```{versionchanged} 2.0.0a4
`[[component]]` became `[[app]]`, and the `components` key of a package became `apps`.
```

<!-- source: src/repoplone/settings/spec.py, APP_KEYS; src/repoplone/utils/_apps.py -->

| Key | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes | | The name of the app. It names the `make <name>-install` target and the container image. |
| `type` | string | yes | | A package type. See {ref}`reference-settings-file-types`. |
| `path` | path | yes | | The folder of the app. |
| `base_package` | string | no | by type | The package the app builds on. Only on `python-plone`, `node-volto`, and `node-aurora`. |
| `base_package_version_file` | path | no | `"version.txt"` | A file with the base package version, relative to `path`. Read when `pyproject.toml` does not pin it. Python types only. |
| `changelog_package` | string | no | | A package whose changelog a release copies to `<path>/CHANGELOG.md`. It must list this app. |

A name uses lowercase letters, digits, `.`, `-`, and `_`, and starts with a letter or a digit.
Two apps must not share a name or a path.

These rules link packages and apps:

- A package may list apps only when the file declares `[[app]]` tables.
- `apps` is a non-empty list of declared app names.
- A Python package cannot be part of a Node app.

An app's watch paths are its own folder plus the folder of each package that lists it.

```{deprecated} 2.0.0a4
`[[component]]` and the `components` key of a package still work, and the load warns about each.
They are removed when repoplone 2.0 is released.
A file that sets `[[app]]` and `[[component]]`, or a package that sets `apps` and `components`, does not load.
`repoplone settings migrate` renames them and keeps their comments.
```

(reference-settings-file-implicit)=

### Implicit apps

<!-- source: src/repoplone/utils/_apps.py, implicit apps -->

Without `[[app]]` tables, repoplone derives up to two apps.

| Name | From | Path |
|---|---|---|
| `backend` | the primary Python package | the folder of the package |
| `frontend` | the primary Node package | the root of the workspace that holds the package |

Each takes the `base_package` of its package.

A release copies the changelog of the primary Node package to `CHANGELOG.md` in the folder of the `frontend` app.
It copies only when that file exists.
Otherwise, it prints `Not copying the changelog of <package> to <path>: the file does not exist.` and goes on.
With `[[app]]` tables, `changelog_package` sets which package an app copies.

(reference-settings-file-release)=

## `[repository.release]`

<!-- source: src/repoplone/release/config.py, src/repoplone/release/steps/__init__.py -->

```toml
[repository.release]
steps = ["changelog", "version", "repository", "release_python", "git", "notify", "gh_release", "bye"]

[repository.release.registry.notify]
function = "local_step"
title = "Notify the team"
args = { entrypoint = "scripts.release:notify", channel = "releases" }
```

| Key | Type | Default | Description |
|---|---|---|---|
| `steps` | list of strings | the built-in order | The step ids, in the order they run. Each is a built-in id or a key of `registry`. |
| `registry.<id>` | table | | A step of your own. |
| `registry.<id>.function` | string | | A built-in step id. Use `local_step` to call your own code. |
| `registry.<id>.title` | string | the title of `function` | The title the release prints. |
| `registry.<id>.args` | table | `{}` | Arguments for the step. `local_step` requires `entrypoint`. `git` takes the boolean `push_branch`, and `dev_version` takes the string `message`. |

An empty or missing `steps` list runs the built-in order.
`steps` must not repeat an id, nor name `local_step` directly.
An argument of `git` or `dev_version` with another type stops loading the file with an error, such as `args.push_branch must be a boolean`.
A registry key equal to a built-in id replaces that built-in.

Specification 2 accepts only `release_python` and `release_node`.
`release_backend` and `release_frontend` are specification 1 ids.

The built-in ids and the `local_step` contract are in {doc}`release-steps`.

```{seealso}
- {doc}`/explanation/repository-model`, for what each table stands for.
- {doc}`/explanation/apps`, for when to declare apps.
- {ref}`cli-settings-sanity-check`, to validate a file.
```
