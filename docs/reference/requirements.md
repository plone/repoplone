---
myst:
  html_meta:
    "description": "What repoplone needs to run: operating systems, Python, the tools each command calls, the Makefile targets, and the setup of a Node package release."
    "property=og:description": "What repoplone needs to run: operating systems, Python, the tools each command calls, the Makefile targets, and the setup of a Node package release."
    "property=og:title": "Requirements"
    "keywords": "Plone, repoplone, requirements, uv, towncrier, make, release-it, npm, Makefile"
---

(reference-requirements)=

# Requirements

This page lists what repoplone needs: platforms, Python, tools, `Makefile` targets, and the setup of Node packages.

(reference-requirements-platforms)=

## Platforms and Python

<!-- source: pyproject.toml requires-python; .github/workflows/main.yml test matrix -->

| Requirement | Value |
|---|---|
| Operating systems | Linux, macOS, and Windows with WSL. |
| Python | 3.11 or later. |
| Tested in CI | Python 3.11, 3.12, 3.13, 3.14, and 3.15, on Linux. |

repoplone installs its Python dependencies itself, among them hatch, towncrier, GitPython, and zest.pocompile.

(reference-requirements-tools)=

## Tools

<!-- source: src/repoplone/integrations/, src/repoplone/utils/release.py sanity_check -->

These tools must be on the `PATH` of the commands that use them.
repoplone checks the versions in the last column.
It does not check the versions of the other tools.

| Tool | Needed by | Checked version |
|---|---|---|
| git | `release`, `changelog check` | |
| uv | `release`, for each Python package with `mode = "local"`, and to run towncrier with `uvx` | 0.8.15 or later, checked before a release that publishes a Python package |
| towncrier | `release`, `changelog preview` | 25.8.0 or later, run as `uvx towncrier` |
| make | `deps upgrade`, `deps sync` | |
| Node.js and npm | `release`, for each Node package with `mode = "local"` | |
| release-it | `release`, for each Node package with `mode = "local"`, run as `npx release-it` | |
| pnpm | `release`, for each Node package with `mode = "local"`, to pack its tarball | |
| GitHub CLI, `gh` | `release`, only to read a token when `GITHUB_TOKEN` is not set | |

{doc}`environment-variables` lists the exact commands repoplone runs.

(reference-requirements-makefile)=

## `Makefile` targets

<!-- source: src/repoplone/commands/dependencies/__init__.py _sync_dependencies; src/repoplone/integrations/make.py -->

`repoplone deps sync` and `repoplone deps upgrade` run `make <app>-install` for each app they handle.
`deps upgrade` runs it after it changes the base package pin.

| Fact | Value |
|---|---|
| Target | `<app>-install`, such as `backend-install` or `frontend-install`. |
| Folder | The root of the repository, the folder that holds `repository.toml`. |
| Expected effect | Install the app and update its lockfile. |
| Output | Hidden when the target succeeds. |
| Failure | repoplone prints `Error running 'make <target>':` with the error output of make, and exits with code 1. |

Without a `Makefile`, or without the target, make fails with `No rule to make target`.
repoplone then exits with code 1.
`deps upgrade` has already changed the pin at that point.

The targets of the cookieplone templates fit this contract.
{ref}`how-to-declare-several-frontends-makefile` shows targets for apps of your own.

(reference-requirements-node)=

## Node packages that repoplone publishes

<!-- source: src/repoplone/integrations/release_it.py; src/repoplone/utils/release.py release_frontend; the cookieplone templates' .release-it.json -->

For a Node package with `mode = "local"`, the `release_node` step runs release-it in the package folder, then publishes the package with npm.
release-it never publishes: repoplone gives it a temporary configuration file, which extends the package's own file when it has one, and turns publishing off.

```shell
npx release-it --ci --no-git --no-github.release --config <temporary file> -i <version>
```

A `before:version:release` hook packs the tarball with `pnpm pack`, before the `after:release` hook of the package removes the `README.md` it copied.
When release-it finishes, repoplone publishes that one tarball, as a person would with:

```shell
npm publish <tarball> --tag <tag>
```

When the `index` is another registry than the default npm registry, repoplone adds `--registry <index>`, and for a scoped package `--@<scope>:registry=<index>`.

The tag is the prerelease id of the version: `alpha` for `1.0.0-alpha.1`.
Any other version gets `latest`.
Without an `index`, or with the default npm registry, npm's own configuration decides the registry, so a `publishConfig` registry or a scope registry applies.
npm runs attached to the terminal, so it can ask for a one-time code or open a browser for a web login.

The package needs these.

- `release-it` as a development dependency, and `pnpm` to pack the tarball.
- A release-it configuration file that builds the changelog with towncrier in an `after:bump` hook.
  release-it reads a `.release-it` file with any extension it supports, such as `.json`, `.yaml`, `.toml`, or `.js`, from the package folder or its `.config` folder.
  Its `release-it` key in `package.json` also works, and release-it merges it without help.
  The cookieplone templates create a `.release-it.json` that loads the `plonePrePublish` plugin of `@plone/scripts`.
  The plugin does not publish, because repoplone turns its publishing off.
  Install the frontend before a release.
  The install creates the checkout.
- A `before:version:release` hook of the package is replaced by the hook that packs the tarball.
  Its command does not run.
- An npm login.
  Before the release, repoplone runs `npm whoami` and stops when it fails.

repoplone itself does not build the changelog of a Node package with `mode = "local"`.
The release-it hook does.
`--no-git` and `--no-github.release` leave the commit, the tag, and the GitHub release to the `git` and `gh_release` steps.

For a Node package with `mode = "trusted"` or `"none"`, repoplone needs none of these.
It writes the version to `package.json` and builds the changelog with towncrier itself.

```{seealso}
- {doc}`environment-variables`, for the commands and the network endpoints.
- {doc}`/how-to/authenticate`, to log in to PyPI, npm, and GitHub.
- {doc}`release-steps`, for what each step does.
```
