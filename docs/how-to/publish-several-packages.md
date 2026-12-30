---
myst:
  html_meta:
    "description": "Publish several trusted Python and Node packages from one repository with one approval per release, with the workflow shape of plone/form-block."
    "property=og:description": "Publish several trusted Python and Node packages from one repository with one approval per release, with the workflow shape of plone/form-block."
    "property=og:title": "Publish several packages with trusted publishing"
    "keywords": "Plone, repoplone, release, trusted publishing, PyPI, npm, GitHub Actions, environment, reusable workflow"
---

(how-to-publish-several-packages)=

# Publish several packages with trusted publishing

This guide shows you how to publish several trusted packages from one repository with one workflow.
The repository can hold a Python package, its Node packages, or both.
The workflow asks for one approval of the `release` environment per release.
It does not ask one per package.

The shape follows [form-block issue 38](https://github.com/plone/form-block/issues/38).
Its workflows are in the [`.github/workflows`](https://github.com/plone/form-block/tree/main/.github/workflows) folder of the repository.

Set up each package for trusted publishing first, as {ref}`how-to-authenticate-trusted` shows.

(how-to-publish-several-packages-shape)=

## Understand the shape

The release workflow has five jobs:

`config`
: Reads the trusted packages at the release tag with `repoplone packages`.
  A new trusted package needs no change in the workflow.

`build-python`, `build-node`
: Build every package in parallel, through reusable workflows.
  Each build uploads its distribution or tarball as an artifact.

`publish`
: Publishes the artifacts to PyPI, then to npm.
  It is the only job that names the `release` environment, and it runs only when every build passed.

`report`
: Writes a table of the packages and the outcome of each registry to the job summary.

The builds can be reusable workflows, because they need no token and no environment.
The publish steps cannot be reusable: PyPI refuses a reusable workflow as the trusted publisher, and npm checks the calling workflow.
The publish job therefore stays in the file that the trusted publishers name.

(how-to-publish-several-packages-environment)=

## Ask for one approval

GitHub asks for an approval each time a job that names an environment starts.
If every package had its own publish job with `environment: release`, a maintainer would approve the release once per package.

Only the `publish` job names the environment.
Publishing to PyPI and npm happens in that one job.
One approval covers the whole release.
The build jobs stay outside the environment, and they run before the approval is asked.

(how-to-publish-several-packages-workflow)=

## Write the workflow

The complete workflows are in the form-block repository.
This outline shows the job structure and the fields that matter.

```yaml
name: Release

on:
  release:
    types:
      - published
  workflow_dispatch:
    inputs:
      tag:
        description: "Release tag to publish"
        required: true
        type: string

permissions:
  contents: read

jobs:
  config:
    # Runs repoplone packages --publishing trusted, per family.
    outputs:
      python: ${{ steps.packages.outputs.python }}
      node: ${{ steps.packages.outputs.node }}

  build-python:
    needs: config
    strategy:
      matrix:
        package: ${{ fromJSON(needs.config.outputs.python) }}
    uses: ./.github/workflows/release-build-python.yml

  build-node:
    needs: config
    strategy:
      matrix:
        package: ${{ fromJSON(needs.config.outputs.node) }}
    uses: ./.github/workflows/release-build-node.yml

  publish:
    needs:
      - config
      - build-python
      - build-node
    environment: release
    permissions:
      id-token: write
    # Publishes to PyPI, then to npm, one package at a time.

  report:
    needs:
      - config
      - build-python
      - build-node
      - publish
    if: ${{ always() }}
```

The `config` job reads the packages in dependency order.
The `publish` job sends each npm package after the packages it depends on.
The `publish` job skips a version that is already on a registry.
A retry therefore does not fail on it.

(how-to-publish-several-packages-retry)=

## Retry a failed publish

When the publish job fails, the release is complete in git, and only the upload is missing.
Run the workflow by hand from `main`, with the release tag as the `tag` input.
The builds run again from the tag, and the versions already on PyPI or npm are skipped.

(how-to-publish-several-packages-trusted-publisher)=

## Register the trusted publishers

Each package needs a trusted publisher that names the repository, the workflow file `release.yml`, and the `release` environment.
Register the same file for every package of the repository.
Keep the publish job in that file, or the registries refuse the upload.

Run `repoplone publishing setup` to register them.
It adds the publisher of each npm package, and prints the values to enter for each PyPI project, as {ref}`how-to-authenticate-setup` shows.
Check the setup with `repoplone publishing status`, which reports each trusted package as `ok`, `unconfirmed`, or `missing`.
An `unconfirmed` package has no release from this workflow yet, which is expected before the first release.

(how-to-publish-several-packages-latest)=

## Move the latest tag after a prerelease

npm publishes a prerelease under its own tag, such as `beta`, and leaves the `latest` tag where it was.
For a new package, `latest` can then stay on the `0.0.0` placeholder that `publishing setup` published, so `npm install` installs an empty package.
Run `repoplone publishing latest` after the prerelease to point `latest` at the version in the repository.

```shell
repoplone publishing latest --dry-run
repoplone publishing latest
```

The first command shows the plan and changes nothing.
The second command shows the same plan and asks before it changes anything.
Packages with `mode = "trusted"` or `mode = "local"` are checked, and Python packages are left out, because PyPI has no `latest` tag.

A package is held back, and not moved, when `latest` is a stable release and the repository version is a prerelease.
A package is also held back when `latest` is a newer version than the repository version.
Name the package with `--package` to move it anyway.
A version that is not valid semantic versioning is held back in the same way.

npm can also let a workflow change dist-tags, through the "Allow npm dist-tag" option of a trusted publisher.
The option is off by default, and it does not allow publishing.
`repoplone publishing latest` does not need it, because it logs in through the browser, as `publishing setup` does.

```{seealso}
- {doc}`/how-to/authenticate`, to set up trusted publishing for one package.
- {doc}`/how-to/use-in-github-actions`, for the `packages` action and the dependency order.
- {doc}`/explanation/release-workflows`, for why a release is split between a computer and CI.
```
