---
myst:
  html_meta:
    "description": "The inputs and outputs of the settings and packages composite actions of repoplone, and how they choose the repoplone version to run."
    "property=og:description": "The inputs and outputs of the settings and packages composite actions of repoplone, and how they choose the repoplone version to run."
    "property=og:title": "GitHub Actions"
    "keywords": "Plone, repoplone, GitHub Actions, composite action, inputs, outputs, Dependabot"
---

(reference-github-actions)=

# GitHub Actions

repoplone ships two composite actions, in the `actions` folder of its repository.
Each runs one repoplone command and gives its result as step outputs.
The workflow that calls them checks out the repository first: neither action checks it out.

```{versionadded} 2.0.0a5
The `settings` and `packages` actions.
```

| Action | Runs |
|---|---|
| `plone/repoplone/actions/settings@{{ repoplone_version }}` | `repoplone settings github-outputs`, then `dorny/paths-filter` if asked. |
| `plone/repoplone/actions/packages@{{ repoplone_version }}` | `repoplone packages --json`, for all packages, the Python ones, and the Node ones. |

(reference-github-actions-version)=

## Version

<!-- source: actions/scripts/repoplone-from.sh -->

An action runs the repoplone release that matches the tag it is called at: `@{{ repoplone_version }}` runs `repoplone=={{ repoplone_version }}`.
The `repoplone-version` input overrides it.

| `repoplone-version` | Called at | repoplone that runs |
|---|---|---|
| empty | a version tag, such as `@{{ repoplone_version }}` | That version, from PyPI. |
| empty | a branch or a commit SHA | None: the step fails and asks for `repoplone-version`. |
| a version, such as `{{ repoplone_version }}` | any | That version, from PyPI. A leading `v` is dropped. |
| anything else | any | Passed to `uvx --from` as it is: a path, a URL, or a requirement such as `repoplone>=2.0`. |

A caller that pins an action by commit SHA sets `repoplone-version`.
A version tag is the usual pin, and Dependabot updates it.
The tag of a repoplone release is the tag of both actions.
There is no moving tag such as `v2`.

(reference-github-actions-settings)=

## `settings`

<!-- source: actions/settings/action.yml -->

### Inputs

| Input | Default | Value |
|---|---|---|
| `repoplone-version` | empty | The repoplone to run. See {ref}`reference-github-actions-version`. |
| `working-directory` | `.` | Folder that holds `repository.toml`, relative to the workspace. |
| `paths-filter` | `false` | `true` runs `dorny/paths-filter` with one filter per app. |
| `extra-filters` | empty | More `dorny/paths-filter` filters, as YAML, after the filters of the apps. Used only with `paths-filter: true`. |

### Outputs

| Output | Format | Value |
|---|---|---|
| `apps` | JSON list | One object per app. See {ref}`reference-github-outputs-app`. |
| `apps-by-name` | JSON object | The same app objects, keyed by app name. |
| `packages` | JSON list | One object per enabled package. See {ref}`reference-github-outputs-package`. |
| `image-name-prefix` | text | `[repository] container_images_prefix`, or empty. |
| `paths-filter` | YAML | The filters of the apps, one key per app. |
| `changes` | JSON list | The names of the filters that matched a changed file: app names and the names of the extra filters. Empty without `paths-filter: true`. |

The `<app>-version` and `<app>-volto-version` outputs of `settings github-outputs` have one name per app, and an action must name each output in advance.
Read them from `apps-by-name` instead:

| `settings github-outputs` | Expression on the `settings` action |
|---|---|
| `backend-version` | `fromJSON(steps.settings.outputs.apps-by-name).backend.base_package_version` |
| `frontend-volto-version` | `fromJSON(steps.settings.outputs.apps-by-name).frontend.volto_version` |

On a `pull_request` event, `dorny/paths-filter` reads the changed files from the GitHub API.
The calling workflow or job grants `pull-requests: read` for that: an action cannot grant a permission.

The filters match paths relative to the root of the repository, as the `watch_paths` of the apps are.

(reference-github-actions-packages)=

## `packages`

<!-- source: actions/packages/action.yml -->

### Inputs

| Input | Default | Value |
|---|---|---|
| `repoplone-version` | empty | The repoplone to run. See {ref}`reference-github-actions-version`. |
| `working-directory` | `.` | Folder that holds `repository.toml`, relative to the workspace. |
| `publishing` | empty | Publishing modes to keep, separated by spaces: `local`, `trusted`, `none`. Empty keeps every enabled package. |
| `order` | `dependencies` | `dependencies` lists each package after the packages of the repository it depends on. `document` keeps the order of `repository.toml`. |

### Outputs

Each output is a compact JSON list, as `repoplone packages --json` prints it.
An entry has the keys `name`, `type`, `family`, `path`, `version`, `mode`, `index`, `apps`, `components`, `workspace`, and `slug`.
`workspace` names the app whose workspace packs the package, with its `path` and `type`, or is `null`.
`slug` is the name without `@`, with `/` replaced by `-`, usable as an artifact name.

| Output | Value |
|---|---|
| `packages` | Every package that matches the inputs. |
| `python` | The Python packages among them. |
| `node` | The Node packages among them. |

`order: dependencies` sorts every enabled package before the `publishing` filter applies.
A package still comes after one it depends on through a package the filter leaves out.

(reference-github-actions-pins)=

## Actions they use

Both actions run [`astral-sh/setup-uv`](https://github.com/astral-sh/setup-uv), and `settings` runs [`dorny/paths-filter`](https://github.com/dorny/paths-filter).
Each is pinned by commit SHA in the `action.yml` of the release.

```{seealso}
- {doc}`/how-to/use-in-github-actions`, for workflows built on these actions.
- {doc}`github-outputs`, for the commands the actions run and their outputs.
```
