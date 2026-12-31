# RepoPlone

<div align="center">

[![PyPI](https://img.shields.io/pypi/v/repoplone)](https://pypi.org/project/repoplone/)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/repoplone)](https://pypi.org/project/repoplone/)
[![PyPI - Wheel](https://img.shields.io/pypi/wheel/repoplone)](https://pypi.org/project/repoplone/)
[![PyPI - License](https://img.shields.io/pypi/l/repoplone)](https://pypi.org/project/repoplone/)
[![PyPI - Status](https://img.shields.io/pypi/status/repoplone)](https://pypi.org/project/repoplone/)


[![Code Quality](https://github.com/plone/repoplone/actions/workflows/main.yml/badge.svg)](https://github.com/plone/repoplone/actions/workflows/main.yml)

[![GitHub contributors](https://img.shields.io/github/contributors/plone/repoplone)](https://github.com/plone/repoplone)
[![GitHub Repo stars](https://img.shields.io/github/stars/plone/repoplone?style=social)](https://github.com/plone/repoplone)

</div>

## Overview

RepoPlone releases and maintains the repository of a Plone codebase that holds more than a single package.

A Plone project keeps a Python backend, one or more Node frontends built on Volto or Aurora, and the files that deploy them in one repository.
RepoPlone reads one file at the root of that repository, `repository.toml`, that describes all of it.
From that file:

- `repoplone release` gives the repository one version, writes every changelog from towncrier news fragments, publishes each package to PyPI or npm, then commits, tags, and creates the GitHub release.
- `repoplone deps` reports and upgrades the Plone, Volto, or Aurora version each app uses.
- `repoplone changelog check` tells a pull request which packages still need a news fragment.
- `repoplone settings github-outputs` gives GitHub Actions the apps, packages, versions, and path filters of the repository.

RepoPlone releases a single Python package (it releases itself), a Plone project with a backend only or with Volto and Aurora frontends, and add-ons that ship a Python package together with a Volto add-on or an Aurora add-on, including the packages that both frontends share.

> [!WARNING]
> RepoPlone 2 is in beta. Its commands and its `repository.toml` specification can change before 2.0.0.

## Documentation

The documentation lives at **https://plone.github.io/repoplone/**.

- [Why RepoPlone](https://plone.github.io/repoplone/explanation/index.html): the problems it solves, and the codebases it serves.
- [Get started](https://plone.github.io/repoplone/start/index.html): the path for a cookieplone project, an add-on or package, a repository on RepoPlone 1, or CI.
- [Your first release](https://plone.github.io/repoplone/tutorials/first-release.html): a tutorial that releases a small package on your computer.
- [How-to guides](https://plone.github.io/repoplone/how-to/index.html): release, upgrade Plone or Volto, check news fragments in CI, migrate from RepoPlone 1.
- [Reference](https://plone.github.io/repoplone/reference/index.html): every command, every `repository.toml` key, and every release step.

## Quick start

You need [uv](https://docs.astral.sh/uv/).
At the root of a repository with a `repository.toml` file, run:

```shell
uvx repoplone@2.0.0b1 versions current
uvx repoplone@2.0.0b1 changelog preview
uvx repoplone@2.0.0b1 release --dry-run minor
```

A minimal `repository.toml` for a project with a backend and a Volto frontend:

```toml
spec_version = "2"

[repository]
name = "my-project"
changelog = "CHANGELOG.md"
version = "version.txt"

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

Coming from RepoPlone 1? Your `repository.toml` keeps working. See [Migrate from RepoPlone 1](https://plone.github.io/repoplone/how-to/migrate-from-1x.html).

## Contribute 🤝

We welcome contributions to RepoPlone.

You can create an issue in the issue tracker, or contact a maintainer.

- [Issue Tracker](https://github.com/plone/repoplone/issues)
- [Source Code](https://github.com/plone/repoplone/)

### Branches

- `main` is the development branch of the next major release. New features go there.
- `1.x` maintains RepoPlone 1.x. Bug fixes go there, and are forward-ported to `main` when they apply.

Open your pull request against the branch that matches the kind of change.

### Development requirements

- [uv](https://docs.astral.sh/uv/)

### Setup

Clone this repository:

```sh
git clone git@github.com:plone/repoplone.git
```

Install `UV`, and create a local virtual environment with the following command.

```shell
make install
```

### Run the checked out branch of RepoPlone

```shell
uv run repoplone
```

### Check and format the codebase

```shell
make check
```

### Run tests

[`pytest`](https://docs.pytest.org/) is this package's test runner.

Run all tests with the following command.

```shell
make test
```

Run all tests, but stop on the first error and open a `pdb` session with the following command.

```shell
uv run pytest -x --pdb
```

Run only tests that match `test_release_backend` with the following command.

```shell
uv run pytest -k test_release_backend
```

Run only tests that match `test_release_backend`, but stop on the first error and open a `pdb` session with the following command.

```shell
uv run pytest -k test_release_backend -x --pdb
```

### Run type checker

We use [`mypy`](https://www.mypy-lang.org/) to run static type checking for this codebase.

Run the checker with the following command.

```shell
uv run mypy src
```

### Build the documentation

The documentation is a Sphinx project in `docs/`.

```shell
make docs-livehtml
```

Before you push a change to it, run the checks that CI runs.

```shell
make docs docs-vale docs-generate-check
```

External links are checked once a week in CI. To check them yourself, run `make docs-linkcheck`.

`make docs-generate` regenerates the command line reference after a change to a command.

### Release RepoPlone

RepoPlone describes itself in its own `repository.toml`: a single `python` package at the repository root, with the last released version in `version.txt`. A maintainer can release it with RepoPlone:

```shell
uv run repoplone release --dry-run 2.0.0b2
make release VERSION=2.0.0b2
```

`make release` runs `uv run repoplone release $(VERSION)`. RepoPlone no longer uses zest.releaser.

RepoPlone bumps the version, updates the changelog, tags and creates the GitHub release. It does not upload to PyPI itself: its package declares `[package.publishing] mode = "trusted"` in `repository.toml`. Publishing the GitHub release starts the `Release` workflow (`.github/workflows/release.yml`), which builds the package from the tag and publishes it to PyPI with [trusted publishing](https://docs.pypi.org/trusted-publishers/), so no PyPI token is needed. If publishing fails, run that workflow by hand with the release tag; files already on PyPI are skipped.


## Support 📢

Read the [documentation](https://plone.github.io/repoplone/), and ask questions or report problems in the [issue tracker](https://github.com/plone/repoplone/issues).


## This project is supported by

<p align="left">
    <a href="https://plone.org/foundation/">
      <img alt="Plone Foundation Logo" width="200px" src="https://raw.githubusercontent.com/plone/.github/main/plone-foundation.png">
    </a>
</p>

## License

The project is released under the [MIT License](./LICENSE).
