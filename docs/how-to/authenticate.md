---
myst:
  html_meta:
    "description": "Publish packages released with repoplone through trusted publishing on PyPI and npm, or give repoplone the tokens to publish them itself, and set up a GitHub token."
    "property=og:description": "Publish packages released with repoplone through trusted publishing on PyPI and npm, or give repoplone the tokens to publish them itself, and set up a GitHub token."
    "property=og:title": "Authenticate to PyPI, npm, and GitHub"
    "keywords": "Plone, repoplone, release, trusted publishing, PyPI, npm, GitHub, token, UV_PUBLISH_TOKEN, GITHUB_TOKEN"
---

(how-to-authenticate)=

# Authenticate to PyPI, npm, and GitHub

This guide shows you how to set up the credentials a release needs.
It covers trusted publishing for PyPI and npm, tokens for repoplone, and the GitHub token.

| Credential | Needed when |
|---|---|
| PyPI | a Python package is published |
| npm | a Node package is published |
| GitHub | the release creates a GitHub release |

(how-to-authenticate-trusted)=

## Publish with trusted publishing

PyPI and npm both recommend trusted publishing.
A GitHub Actions workflow proves its identity to the registry, and gets a short-lived credential for one upload.
No long-lived token is stored on a computer or in the repository.

With trusted publishing, `repoplone release` prepares the release, and a workflow publishes it.

1. Set `mode = "trusted"` on each package in `repository.toml`.

   ```toml
   [[package]]
   type = "python"
   name = "my.package"
   path = "."
   changelog = "CHANGELOG.md"

   [package.publishing]
   mode = "trusted"
   ```

   `repoplone release` still sets the version, builds the changelog, tags the release, and creates the GitHub release.
   It no longer uploads the package.
   It no longer needs PyPI or npm credentials either.

1. Register the workflow as a trusted publisher with {ref}`how-to-authenticate-setup`.
   The command adds the publisher on npm, and prints the values to enter on PyPI.
   Each registry asks for the repository, the workflow file name, and optionally a GitHub environment.

1. Add a workflow that publishes when a GitHub release is published.
   The job that uploads needs the `id-token: write` permission.

   ```yaml
   name: Release

   on:
     release:
       types:
         - published

   permissions:
     contents: read

   jobs:
     publish:
       runs-on: ubuntu-latest
       environment: release
       permissions:
         id-token: write
       steps:
         - uses: actions/checkout@v7
           with:
             ref: ${{ github.event.release.tag_name }}
         - uses: astral-sh/setup-uv@v7
         - run: uv build
         - uses: pypa/gh-action-pypi-publish@release/v1
   ```

   For a Node package, run `npm publish` in the package folder from a job with the same permission.
   npm trusted publishing requires npm 11.5.1 or later, and Node 22.14.0 or later.

A repository with several trusted packages needs one publish job, and one approval, for all of them.
{ref}`how-to-publish-several-packages` shows that workflow.

repoplone publishes itself this way.
Its [release workflow](https://github.com/plone/repoplone/blob/main/.github/workflows/release.yml) also accepts a tag by hand, to retry a failed upload.

```{note}
GitHub starts no workflow for a release created with the `GITHUB_TOKEN` of another workflow.
Run `repoplone release` from your computer with a personal token, or trigger the publishing workflow on the tag instead.
```

(how-to-authenticate-setup)=

## Set up the trusted publishers

`repoplone publishing setup` registers the release workflow as the trusted publisher of each package with `mode = "trusted"`.
It shows a plan first, and asks before it changes anything.

```shell
repoplone publishing setup
```

For npm, the command works in three steps:

1. A package that is not on npm yet gets a placeholder release, `0.0.0`.
   npm only accepts a trusted publisher for a package that exists.
2. You log in once in the browser, and answer the two-factor question.
   The session token stays in memory.
3. repoplone adds the publisher to each package.
   The publishers that are listed stay, unless you pass `--replace`.

A package that {ref}`how-to-authenticate-check` reports as `ok` is left alone.
npm holds back the first version of a new package for a few minutes, and lists `0.0.0-stage` meanwhile.
The command waits until npm serves the package, and does not publish the placeholder again.

PyPI has no API for trusted publishers.
For each project, the command prints the values to enter and the link to the form.
Use `--organization` to name the PyPI organization that will own a project that does not exist yet.
Use `--open` to open the pages in the browser.

The options that change the run are these:

`--dry-run`
: Show the plan and stop. Nothing is changed.

`--yes`
: Do not ask before the changes.
  Without a terminal, the command needs this option, and otherwise stops before it changes anything.

`--replace`
: Replace the publishers that are listed already.
  For a package that `publishing status` reports as `ok`, the publisher of the workflow stays, because npm has validated it: only the other publishers are removed.
  For any other package, the publisher of the workflow is created again, because it may have expired, and the other publishers are removed.
  When npm refuses a new publisher because of a limit, the other publishers are removed first, and the command names them if the new one is still refused.

`--package`, `--family`
: Set up only the named packages, or only the `node` or the `python` ones.

`--repository`, `--workflow`, `--environment`
: Trust another repository, workflow, or environment than the origin remote, `release.yml`, and `release`.
  An empty `--environment` means no environment.

The command exits with 1 when a package failed, and with 0 when you answer no.

npm expires a new trusted publisher that does not publish within two days.
Run the command shortly before the release.
When npm refuses to add a publisher, the command shows the answer of npm and suggests `--replace`.
npm's documentation does not agree on how many publishers a package can have.

```{note}
The login token is revoked at the end of the run, also after you press Ctrl+C.
If npm refuses the revocation, the command warns you.
Remove the token in your npm account settings, under Access Tokens.
`~/.npmrc` is not read or changed.
```

Set `NPM_TOKEN` to publish the placeholder releases with a token.
The login is still needed to add the publishers.

(how-to-authenticate-check)=

## Check the trusted publishers

`repoplone publishing status` tells you which trusted packages already have a release from the workflow you trust.
It reads only public data from npm and PyPI.
It needs no login and no token.

```shell
repoplone publishing status
```

The command checks the packages with `mode = "trusted"`, against the repository of the origin remote.
Each package gets one state:

`ok`
: The newest release came from the repository, the workflow, and, on PyPI, the environment.

`unconfirmed`
: The package exists, but no release found came from that workflow.
  Without a login, the registry does not show which publishers are registered.
  `unconfirmed` does not mean that no publisher is registered.
  A publisher that is registered but has not published yet is also `unconfirmed`.

`missing`
: The package is not on its registry yet.

`unsupported`
: The `publishing.index` of the package is neither npmjs.org nor PyPI.
  The command sends no request for that package.

`error`
: The registry could not be read.
  The command still prints every package, and exits with 1.

npm does not name the environment in its release provenance.
For npm, only the repository and the workflow are compared.

Use `--repository owner/repo` when the origin remote is not the repository.
Use `--workflow` and `--environment` when they differ from `release.yml` and `release`.
Use `--package` to check one package.
Add `--json` for a script: standard output then carries only the JSON object.

Run `repoplone publishing setup` to register a missing publisher, as {ref}`how-to-authenticate-setup` shows.

(how-to-authenticate-latest)=

## Move the latest tag of npm packages

`repoplone publishing latest` points the `latest` tag of each npm package at the version in the repository.
Run it after a prerelease, as {ref}`how-to-publish-several-packages-latest` explains.

The command logs in through the browser only when a tag has to move.
It shows the page to open and waits for your approval.
The session token stays in memory, and the command revokes it at the end, also after a failure or Ctrl+C.
When nothing has to move, the command does not log in at all.

Use `--dry-run` to see the plan without a login.
The command does not read `NPM_TOKEN`, so a token in the environment does not change how it logs in.

(how-to-authenticate-pypi)=

## Let repoplone publish to PyPI

To have repoplone upload a Python package itself, keep `mode = "local"`, which is the default, and give it a token.
Create an API token in your PyPI account settings, scoped to the project when it already exists.
Export it before you release.

```shell
export UV_PUBLISH_TOKEN="pypi-your-token"
```

`uv publish` uploads with this token.
repoplone also accepts a token that `uv auth login` stored for the host of the index, such as `upload.pypi.org`.

Without either, the release stops with `You are not authenticated to PyPi using UV for <index>.`

To upload to another registry, such as TestPyPI, set its upload URL as the `index`.

```toml
[package.publishing]
mode = "local"
index = "https://test.pypi.org/legacy/"
```

repoplone then checks the token and the existing versions against that index.
For an index other than PyPI and TestPyPI, repoplone cannot read the existing versions.
A restart uploads the package again.

(how-to-authenticate-npm)=

## Let repoplone publish to npm

To have repoplone release a Node package with release-it, keep `mode = "local"` and log in to the npm registry.

```shell
npm login
```

repoplone runs `npm whoami` to check the login.
It then publishes the package tarball with `npm publish`, with the same credentials.
npm runs in the terminal, so a login with a web browser or a passkey works as it does by hand.

(how-to-authenticate-github)=

## GitHub

Create a token that can create releases in the repository.
A fine-grained token needs the {guilabel}`Contents` permission set to {guilabel}`Read and write`.
Export it before you release.

```shell
export GITHUB_TOKEN="github_pat_your-token"
```

Without `GITHUB_TOKEN`, repoplone offers to use the token of the GitHub CLI, `gh`, when you run it in a terminal.

```{versionadded} 2.0.0a1
The GitHub CLI token.
```
Without any token, it warns before the release and skips the GitHub release.

```{seealso}
- {doc}`/reference/environment-variables`, for every variable and command repoplone uses.
- {doc}`release`, to run the release.
- [Trusted publishers on PyPI](https://docs.pypi.org/trusted-publishers/), and [trusted publishing on npm](https://docs.npmjs.com/trusted-publishers).
```
