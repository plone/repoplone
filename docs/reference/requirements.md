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
| GitHub CLI, `gh` | `release`, only to read a token when `GITHUB_TOKEN` is not set | |

{doc}`environment-variables` lists the exact commands repoplone runs.

(reference-requirements-makefile)=

## `Makefile` targets

<!-- source: src/repoplone/commands/dependencies/__init__.py _sync_dependencies; src/repoplone/integrations/make.py -->

`repoplone deps sync` and `repoplone deps upgrade` run `make <component>-install` for each component they handle.
`deps upgrade` runs it after it changes the base package pin.

| Fact | Value |
|---|---|
| Target | `<component>-install`, such as `backend-install` or `frontend-install`. |
| Folder | The root of the repository, the folder that holds `repository.toml`. |
| Expected effect | Install the component and update its lockfile. |
| Output | Hidden when the target succeeds. |
| Failure | repoplone prints `Error running 'make <target>':` with the error output of make, and exits with code 1. |

Without a `Makefile`, or without the target, make fails with `No rule to make target`.
repoplone then exits with code 1.
`deps upgrade` has already changed the pin at that point.

The targets of the cookieplone templates fit this contract.
{ref}`how-to-declare-several-frontends-makefile` shows targets for components of your own.

(reference-requirements-node)=

## Node packages that repoplone publishes

<!-- source: src/repoplone/integrations/release_it.py; src/repoplone/utils/release.py release_frontend; the cookieplone templates' .release-it.json -->

For a Node package with `mode = "local"`, the `release_node` step runs this command in the package folder.

```shell
npx release-it --ci --no-git --no-github.release --plonePrePublish.publish -i <version>
```

The package needs these.

- `release-it` as a development dependency.
- A `.release-it.json` file that loads the `plonePrePublish` plugin and builds the changelog with towncrier in an `after:bump` hook.
  The cookieplone templates create this file.
  Their plugin is `../../core/packages/scripts/prepublish.js`, in the Volto core checkout that `mrs.developer.json` brings in.
  Install the frontend before a release.
  The install creates the checkout.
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
