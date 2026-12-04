---
myst:
  html_meta:
    "description": "Drive GitHub Actions jobs from repository.toml with repoplone settings github-outputs: versions, image names, component matrices, and path filters."
    "property=og:description": "Drive GitHub Actions jobs from repository.toml with repoplone settings github-outputs: versions, image names, component matrices, and path filters."
    "property=og:title": "Use repoplone in GitHub Actions"
    "keywords": "Plone, repoplone, GitHub Actions, CI, matrix, paths-filter, container images"
---

(how-to-use-in-github-actions)=

# Use repoplone in GitHub Actions

This guide shows you how to feed a GitHub Actions workflow from `repository.toml`.
One job reads the settings.
The jobs after it build only the components that changed.

```{versionadded} 2.0.0a2
`repoplone settings github-outputs`.
```

(how-to-use-in-github-actions-config)=

## Read the settings in a first job

`repoplone settings github-outputs` prints step outputs in the format `$GITHUB_OUTPUT` expects.
Append them to that file in a job of its own, and expose the ones the other jobs need.

```yaml
jobs:
  config:
    runs-on: ubuntu-latest
    outputs:
      components: ${{ steps.settings.outputs.components }}
      image-name-prefix: ${{ steps.settings.outputs.image-name-prefix }}
      backend-version: ${{ steps.settings.outputs.backend-version }}
      paths-filter: ${{ steps.settings.outputs.paths-filter }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Install uv
        uses: astral-sh/setup-uv@v7

      - name: Read repository settings
        id: settings
        run: uvx repoplone@{{ repoplone_version }} settings github-outputs >> "$GITHUB_OUTPUT"
```

For a repository with a `backend`, a `volto`, and an `aurora` component, the command prints these lines after `components` and `packages`.
Those two are JSON lists, one entry per component and per package, described in {doc}`/reference/github-outputs`.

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

A repository without `[[component]]` tables gets the same outputs for its implicit `backend` and `frontend` components.

(how-to-use-in-github-actions-changes)=

## Find the components that changed

The `paths-filter` output is a filter for [`dorny/paths-filter`](https://github.com/dorny/paths-filter), with one entry per component.
Each entry lists the component's folder and the folders of its packages.
A change to a package shared by two apps marks both apps as changed.

```yaml
  changes:
    needs: config
    runs-on: ubuntu-latest
    outputs:
      components: ${{ steps.filter.outputs.changes }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Find changed components
        id: filter
        uses: dorny/paths-filter@v4
        with:
          filters: ${{ needs.config.outputs.paths-filter }}
```

The `changes` output of the filter step is a JSON list of the names of the components that changed, such as `["volto","aurora"]`.

(how-to-use-in-github-actions-matrix)=

## Build one image per changed component

Turn that list into a matrix.
Each component also has an image name in the `components` output, made of the image name prefix and the component name.

```yaml
  images:
    needs: [config, changes]
    if: ${{ needs.changes.outputs.components != '[]' }}
    runs-on: ubuntu-latest
    strategy:
      matrix:
        component: ${{ fromJSON(needs.changes.outputs.components) }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Build the image of ${{ matrix.component }}
        env:
          PREFIX: ${{ needs.config.outputs.image-name-prefix }}
          COMPONENT: ${{ matrix.component }}
        run: |
          docker build -t "${PREFIX}-${COMPONENT}" "${COMPONENT}"
```

The build command is only an example.
Use the one your project's images need.
The component's folder, its `path` in the `components` output, is often the build context.

(how-to-use-in-github-actions-versions)=

## Use the base package versions

Each component gets a `<name>-version` output with the version of its base package.
A Volto component also gets `<name>-volto-version`, the Volto core version, which differs from the base package version when the base package is a Volto distribution.
Pass them as build arguments.
The image is then built against the Plone or Volto version the repository pins.

```yaml
      - name: Build the backend image
        env:
          PLONE_VERSION: ${{ needs.config.outputs.backend-version }}
        run: |
          docker build --build-arg PLONE_VERSION="${PLONE_VERSION}" -t backend backend
```

(how-to-use-in-github-actions-publish)=

## Publish the trusted packages from a workflow

A package with `mode = "trusted"` is published by a workflow, and repoplone only prepares the release.
`repoplone packages` lists the packages to publish, and filters them by family and publishing mode.
With `--json`, it prints a compact list that `fromJSON()` reads.

```{versionadded} 2.0.0a3
`repoplone packages` and `repoplone components`.
```

```yaml
  publish-python:
    needs: config
    runs-on: ubuntu-latest
    strategy:
      matrix:
        package: ${{ fromJSON(needs.config.outputs.python-trusted) }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Publish ${{ matrix.package.name }}
        run: echo "Build ${{ matrix.package.path }} and publish it to ${{ matrix.package.index }}"
```

Add the list to the `config` job, with one output per family:

```yaml
      - name: Read the trusted packages
        run: |
          echo "python-trusted=$(uvx repoplone@{{ repoplone_version }} packages --family python --publishing trusted --json)" >> "$GITHUB_OUTPUT"
```

Each entry carries the package `name`, its `path`, its `index`, and a `slug`, which is the name without `@`, with `/` replaced by `-`.
The `slug` is usable as an artifact name.
The `workspace` of an entry names the component whose workspace packs the package, with its `path` and `type`, or is `null`.

Filters combine: a package must match each filter given.
Repeat a filter to keep any of its values, such as `--publishing local --publishing trusted`.

Add `--type` or `--component` to narrow the list further.
`repoplone components --json` lists the components in the same way.

(how-to-use-in-github-actions-whole)=

## Put it together

This workflow joins the jobs above.
Save it as `.github/workflows/ci.yml`.
`dorny/paths-filter` needs the `pull-requests: read` permission on pull requests.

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
      components: ${{ steps.settings.outputs.components }}
      image-name-prefix: ${{ steps.settings.outputs.image-name-prefix }}
      paths-filter: ${{ steps.settings.outputs.paths-filter }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Install uv
        uses: astral-sh/setup-uv@v7

      - name: Read repository settings
        id: settings
        run: uvx repoplone@{{ repoplone_version }} settings github-outputs >> "$GITHUB_OUTPUT"

  changes:
    needs: config
    runs-on: ubuntu-latest
    outputs:
      components: ${{ steps.filter.outputs.changes }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Find changed components
        id: filter
        uses: dorny/paths-filter@v4
        with:
          filters: ${{ needs.config.outputs.paths-filter }}

  images:
    needs: [config, changes]
    if: ${{ needs.changes.outputs.components != '[]' }}
    runs-on: ubuntu-latest
    strategy:
      matrix:
        component: ${{ fromJSON(needs.changes.outputs.components) }}
    steps:
      - name: Checkout
        uses: actions/checkout@v7

      - name: Build the image of ${{ matrix.component }}
        env:
          PREFIX: ${{ needs.config.outputs.image-name-prefix }}
          COMPONENT: ${{ matrix.component }}
        run: |
          docker build -t "${PREFIX}-${COMPONENT}" "${COMPONENT}"
```

```{seealso}
- {doc}`/reference/github-outputs`, for every output and its format.
- {doc}`/explanation/components`, for how components get their folders.
- {doc}`check-news-in-ci`, for the news fragment check.
```
