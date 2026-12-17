---
myst:
  html_meta:
    "description": "Drive GitHub Actions jobs from repository.toml with the repoplone settings and packages actions: versions, image names, changed apps, and the order to publish packages in."
    "property=og:description": "Drive GitHub Actions jobs from repository.toml with the repoplone settings and packages actions: versions, image names, changed apps, and the order to publish packages in."
    "property=og:title": "Use repoplone in GitHub Actions"
    "keywords": "Plone, repoplone, GitHub Actions, CI, composite action, matrix, paths-filter, container images, Dependabot"
---

(how-to-use-in-github-actions)=

# Use repoplone in GitHub Actions

This guide shows you how to feed a GitHub Actions workflow from `repository.toml`.
One job reads the settings and finds the apps that changed.
The jobs after it build only those apps.
A release workflow publishes the packages in the order their dependencies need.

repoplone provides two actions for this, `settings` and `packages`.
Each runs one repoplone command and gives its result as step outputs.
You can also run the commands yourself, as {ref}`how-to-use-in-github-actions-commands` shows.

```{versionadded} 2.0.0a5
The `settings` and `packages` actions.
```

(how-to-use-in-github-actions-config)=

## Read the settings in a first job

Check out the repository, then run the `settings` action.
Expose the outputs the other jobs need as outputs of the job.

```yaml
jobs:
  config:
    runs-on: ubuntu-latest
    outputs:
      apps-by-name: ${{ steps.settings.outputs.apps-by-name }}
      image-name-prefix: ${{ steps.settings.outputs.image-name-prefix }}
      changes: ${{ steps.settings.outputs.changes }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Read the repository settings
        id: settings
        uses: plone/repoplone/actions/settings@{{ repoplone_version }}
        with:
          paths-filter: "true"
```

The action runs the repoplone release of the tag it is called at.
{doc}`/reference/github-actions` lists every input and output.

(how-to-use-in-github-actions-changes)=

## Find the apps that changed

With `paths-filter: "true"`, the action runs [`dorny/paths-filter`](https://github.com/dorny/paths-filter) with one filter per app.
Each filter lists the app's folder and the folders of its packages.
A change to a package shared by two apps marks both apps as changed.

The `changes` output is a JSON list of the names of the apps that changed, such as `["volto","aurora"]`.

On pull requests, `dorny/paths-filter` reads the changed files from the GitHub API.
Grant `pull-requests: read` in the workflow:

```yaml
permissions:
  contents: read
  pull-requests: read
```

To watch other folders, add filters of your own with `extra-filters`.
Their names join the app names in `changes`.

```yaml
      - name: Read the repository settings
        id: settings
        uses: plone/repoplone/actions/settings@{{ repoplone_version }}
        with:
          paths-filter: "true"
          extra-filters: |
            docs:
              - 'docs/**'
```

A job then runs on a change with `contains(fromJSON(needs.config.outputs.changes), 'docs')`.
Once `changes` holds names that are not apps, do not build a matrix of apps from it.
Test each app with `contains()` instead.

(how-to-use-in-github-actions-matrix)=

## Build one image per changed app

Turn the list of changed apps into a matrix.
Each app has an image name in `apps-by-name`, made of the image name prefix and the app name.

```yaml
  images:
    needs: config
    if: ${{ needs.config.outputs.changes != '[]' }}
    runs-on: ubuntu-latest
    strategy:
      matrix:
        app: ${{ fromJSON(needs.config.outputs.changes) }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Build the image of ${{ matrix.app }}
        env:
          IMAGE: ${{ fromJSON(needs.config.outputs.apps-by-name)[matrix.app].image_name }}
          APP_PATH: ${{ fromJSON(needs.config.outputs.apps-by-name)[matrix.app].path }}
        run: |
          docker build -t "${IMAGE}" "${APP_PATH}"
```

The build command is only an example.
Use the one your project's images need.
The app's folder, its `path`, is often the build context.

(how-to-use-in-github-actions-versions)=

## Use the base package versions

`apps-by-name` holds each app under its name.
`base_package_version` is the version of the app's base package.
A Volto app also has `volto_version`, the Volto core version, which differs from the base package version when the base package is a Volto distribution.
Pass them as build arguments.
The image is then built against the Plone or Volto version the repository pins.

```yaml
      - name: Build the backend image
        env:
          PLONE_VERSION: ${{ fromJSON(needs.config.outputs.apps-by-name).backend.base_package_version }}
        run: |
          docker build --build-arg PLONE_VERSION="${PLONE_VERSION}" -t backend backend
```

(how-to-use-in-github-actions-publish)=

## Publish the packages in dependency order

A package with `mode = "trusted"` is published by a workflow, and repoplone only prepares the release.
The `packages` action lists the packages to publish.
Its `python` and `node` outputs are JSON lists that `fromJSON()` reads.

They come in dependency order: each package follows the packages of the repository it depends on.
For a Python package, those are the dependencies of its `pyproject.toml`.
For a Node package, they are the `dependencies` and `peerDependencies` of its `package.json`.
Packages with no dependency between them keep the order of `repository.toml`.

Check out the release tag, then run the action:

```yaml
jobs:
  packages:
    runs-on: ubuntu-latest
    outputs:
      python: ${{ steps.packages.outputs.python }}
      node: ${{ steps.packages.outputs.node }}
    steps:
      - name: Checkout the release
        uses: actions/checkout@v7
        with:
          ref: ${{ github.event.release.tag_name }}

      - name: List the trusted packages
        id: packages
        uses: plone/repoplone/actions/packages@{{ repoplone_version }}
        with:
          publishing: trusted
```

Publish one package at a time, in the order of the list, so that each one finds the packages it depends on already published.
A matrix with `max-parallel: 1` keeps that order:

```yaml
  publish-node:
    needs: packages
    if: ${{ needs.packages.outputs.node != '[]' }}
    runs-on: ubuntu-latest
    strategy:
      max-parallel: 1
      fail-fast: true
      matrix:
        package: ${{ fromJSON(needs.packages.outputs.node) }}
    steps:
      - name: Publish ${{ matrix.package.name }}
        env:
          PACKAGE_PATH: ${{ matrix.package.path }}
        run: echo "Pack ${PACKAGE_PATH} and publish it to npm"
```

Each entry carries the package `name`, its `path`, its `index`, and a `slug`, the name without `@`, with `/` replaced by `-`, usable as an artifact name.
The `workspace` of an entry names the app whose workspace packs the package, with its `path` and `type`, or is `null`.

If two packages depend on each other, the action fails and names them.

(how-to-use-in-github-actions-dependabot)=

## Keep the actions up to date

Pin each action to a version tag of repoplone, as above.
Dependabot updates the tag when a new repoplone is released.
The `github-actions` entry of `.github/dependabot.yml` that already covers your workflows covers the actions too:

```yaml
version: 2
updates:
  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "weekly"
```

If you pin an action by commit SHA instead, set `repoplone-version` too.
A SHA does not say which repoplone to run, and the action fails without it.

(how-to-use-in-github-actions-commands)=

## Run the commands without the actions

The actions run `repoplone settings github-outputs` and `repoplone packages`.
You can run them yourself, in a workflow or in another CI system.

```{versionadded} 2.0.0a2
`repoplone settings github-outputs`.
```

`repoplone settings github-outputs` prints step outputs in the format `$GITHUB_OUTPUT` expects.

```yaml
      - name: Install uv
        uses: astral-sh/setup-uv@v7

      - name: Read repository settings
        id: settings
        run: uvx repoplone@{{ repoplone_version }} settings github-outputs >> "$GITHUB_OUTPUT"
```

For a repository with a `backend`, a `volto`, and an `aurora` app, the command prints these lines after `apps`, `apps-by-name`, `components`, and `packages`.
Those are JSON values, described in {doc}`/reference/github-outputs`.
`components` repeats `apps` under its old name, until repoplone 2.0 is released.

<!-- check: start -->
<!-- check: run cd ~; source "$REPOSITORY/docs/_checks/fixtures.sh"; test_repo outputs fake-components; repoplone settings github-outputs -->
```text
image-name-prefix=ghcr.io/organization/fake-components
backend-version=6.2.3
volto-version=19.0.0-alpha.6
volto-volto-version=19.0.0-alpha.6
aurora-version=1.0.0-alpha.30
paths-filter<<REPOPLONE_PATHS_FILTER
backend:
  - 'backend/**'
  - 'packages/acme-videos/**'
volto:
  - 'volto/**'
  - 'packages/volto-videos/**'
  - 'packages/videos-core/**'
aurora:
  - 'aurora/**'
  - 'packages/aurora-videos/**'
  - 'packages/videos-core/**'
REPOPLONE_PATHS_FILTER
```
<!-- check: stop -->

Each app gets a `<name>-version` output, and a Volto app a `<name>-volto-version` output.
A repository without `[[app]]` tables gets the same outputs for its implicit `backend` and `frontend` apps.
Pass `paths-filter` to the `filters` input of `dorny/paths-filter`.

`repoplone packages` lists the packages, and filters them by family and publishing mode.
With `--json`, it prints a compact list that `fromJSON()` reads.
With `--order dependencies`, it lists them in the order to publish them in.

```{versionadded} 2.0.0a3
`repoplone packages`, and `repoplone components`, now `repoplone apps`.
```

```{versionadded} 2.0.0a5
`repoplone packages --order dependencies`.
```

```yaml
      - name: Read the trusted packages
        id: packages
        run: |
          echo "node=$(uvx repoplone@{{ repoplone_version }} packages --family node --publishing trusted --order dependencies --json)" >> "$GITHUB_OUTPUT"
```

Filters combine: a package must match each filter given.
Repeat a filter to keep any of its values, such as `--publishing local --publishing trusted`.
Add `--type` or `--app` to narrow the list further.
`repoplone apps --json` lists the apps in the same way.

(how-to-use-in-github-actions-whole)=

## Put it together

This workflow joins the CI jobs above.
Save it as `.github/workflows/ci.yml`.

```yaml
name: CI

on:
  push:
    branches:
      - main
  pull_request:

permissions:
  contents: read
  pull-requests: read

jobs:
  config:
    runs-on: ubuntu-latest
    outputs:
      apps-by-name: ${{ steps.settings.outputs.apps-by-name }}
      changes: ${{ steps.settings.outputs.changes }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Read the repository settings
        id: settings
        uses: plone/repoplone/actions/settings@{{ repoplone_version }}
        with:
          paths-filter: "true"

  images:
    needs: config
    if: ${{ needs.config.outputs.changes != '[]' }}
    runs-on: ubuntu-latest
    strategy:
      matrix:
        app: ${{ fromJSON(needs.config.outputs.changes) }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Build the image of ${{ matrix.app }}
        env:
          IMAGE: ${{ fromJSON(needs.config.outputs.apps-by-name)[matrix.app].image_name }}
          APP_PATH: ${{ fromJSON(needs.config.outputs.apps-by-name)[matrix.app].path }}
        run: |
          docker build -t "${IMAGE}" "${APP_PATH}"
```

```{seealso}
- {doc}`/reference/github-actions`, for every input and output of the actions.
- {doc}`/reference/github-outputs`, for every output of the commands and its format.
- {doc}`/explanation/apps`, for how apps get their folders.
- {doc}`check-news-in-ci`, for the news fragment check.
```
