---
myst:
  html_meta:
    "description": "Adopt repoplone in a Plone project that has a backend and a frontend: describe it in repository.toml, check the description, and rehearse a release."
    "property=og:description": "Adopt repoplone in a Plone project that has a backend and a frontend: describe it in repository.toml, check the description, and rehearse a release."
    "property=og:title": "Adopt repoplone in an existing project"
    "keywords": "Plone, repoplone, tutorial, adopt, repository.toml, backend, frontend, Volto"
---

(tutorial-adopt)=

# Adopt repoplone in an existing project

In this tutorial, we will bring repoplone to a Plone project that already has a backend and a frontend.
We will describe the project in `repository.toml`, check that repoplone reads it as we meant, and rehearse a release.

The project lives only on your computer.
Nothing leaves your computer.

You need [uv](https://docs.astral.sh/uv/), git, and make.

(tutorial-adopt-project)=

## Create the project

Our project stands for one you already have.
It has a Python backend that builds on Plone, a Volto add-on in its frontend, and a compose file that runs both.

Create the folders and a git repository.

<!-- check: start -->

```shell
mkdir my-site
cd my-site
git init -b main
mkdir -p backend/src/my_site backend/news frontend/packages/volto-my-site/news
```

Create `backend/pyproject.toml`.
It pins Plone, tells hatch where the version is, and tells towncrier where the news fragments go.

<!-- check: file backend/pyproject.toml -->
```toml
[project]
name = "my.site"
dynamic = ["version"]
description = "The backend of my site."
requires-python = ">=3.12"
dependencies = [
    "Products.CMFPlone==6.1.1",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.version]
path = "src/my_site/__init__.py"

[tool.hatch.build.targets.wheel]
packages = ["src/my_site"]

[tool.towncrier]
directory = "news/"
filename = "CHANGELOG.md"
start_string = "<!-- towncrier release notes start -->\n"
title_format = "## {version} ({project_date})"
underlines = ["", "", ""]
```

Create `backend/src/my_site/__init__.py`.

<!-- check: file backend/src/my_site/__init__.py -->
```python
__version__ = "1.0.0"
```

Create `frontend/mrs.developer.json`.
It pins Volto, as in every Volto project.

<!-- check: file frontend/mrs.developer.json -->
```json
{
  "core": {
    "output": "./",
    "package": "@plone/volto",
    "url": "git@github.com:plone/volto.git",
    "https": "https://github.com/plone/volto.git",
    "tag": "18.10.0"
  }
}
```

Create `frontend/packages/volto-my-site/package.json`.

<!-- check: file frontend/packages/volto-my-site/package.json -->
```json
{
  "name": "volto-my-site",
  "version": "1.0.0",
  "private": true
}
```

Create `frontend/packages/volto-my-site/towncrier.toml`.

<!-- check: file frontend/packages/volto-my-site/towncrier.toml -->
```toml
[tool.towncrier]
directory = "news/"
filename = "CHANGELOG.md"
start_string = "<!-- towncrier release notes start -->\n"
title_format = "## {version} ({project_date})"
underlines = ["", "", ""]
```

Create `docker-compose.yml`.

<!-- check: file docker-compose.yml -->
```yaml
services:
  backend:
    image: ghcr.io/my-org/my-site-backend:1.0.0
  frontend:
    image: ghcr.io/my-org/my-site-frontend:1.0.0
```

Create a `Makefile` with a target that installs each app.
A real project installs Plone and Volto there.
Ours only prints a line.

<!-- check: file Makefile -->
```make
.PHONY: backend-install frontend-install
backend-install:
	@echo "Install the backend"
frontend-install:
	@echo "Install the frontend"
```

Create the version file, the changelogs, and empty news folders, then commit everything.

```shell
echo "1.0.0" > version.txt
for changelog in CHANGELOG.md backend/CHANGELOG.md frontend/CHANGELOG.md frontend/packages/volto-my-site/CHANGELOG.md; do
  printf '# Changelog\n\n<!-- towncrier release notes start -->\n' > "$changelog"
done
touch backend/news/.gitkeep frontend/packages/volto-my-site/news/.gitkeep
git add .
git commit -m "Start my-site"
```

Notice that `frontend/CHANGELOG.md` is a second changelog for the frontend.
The frontend app keeps a copy of its package's changelog, and repoplone updates it on each release.

(tutorial-adopt-describe)=

## Describe the project

Create `repository.toml` at the root of the project.

<!-- check: file repository.toml -->
```toml
spec_version = "2"

[repository]
name = "my-site"
changelog = "CHANGELOG.md"
version = "version.txt"
container_images_prefix = "ghcr.io/my-org/my-site"
compose = ["docker-compose.yml"]

[repository.release]
steps = ["changelog", "version", "repository", "release_python", "release_node", "git", "bye"]

[[package]]
type = "python-plone"
name = "my.site"
path = "backend"
changelog = "backend/CHANGELOG.md"
publish = false

[[package]]
type = "node-volto"
name = "volto-my-site"
path = "frontend/packages/volto-my-site"
changelog = "frontend/packages/volto-my-site/CHANGELOG.md"
publish = false
```

The `[repository]` table describes the project as a whole.
`container_images_prefix` and `compose` let a release update the image tags in the compose file.

Each `[[package]]` table declares a package.
Its `type` tells repoplone how to version and release it, and which base package it builds on: Plone for `python-plone`, Volto for `node-volto`.
`publish = false` keeps both packages off PyPI and npm.

The step list leaves out `gh_release`, because this project is not on GitHub.

(tutorial-adopt-check)=

## Check the description

Ask repoplone whether the file is valid.

```shell
uvx repoplone@{{ repoplone_version }} settings sanity-check
```

```console
Settings OK — 7 release steps resolved.
```

Ask for the versions.

```shell
uvx repoplone@{{ repoplone_version }} versions current
```

```console
             Current versions
┏━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━┳━━━━━━━━━┓
┃ Section      ┃ Name          ┃ Version ┃
┡━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━╇━━━━━━━━━┩
│ Repository   │ my-site       │ 1.0.0   │
│ python-plone │ my.site       │ 1.0.0   │
│ node-volto   │ volto-my-site │ 1.0.0   │
└──────────────┴───────────────┴─────────┘
```

Notice the three versions.
The repository version comes from `version.txt`, the backend version from its `__init__.py`, and the frontend version from its `package.json`.

Ask which base package each app builds on.

```shell
uvx repoplone@{{ repoplone_version }} deps info
```

```console
          Base packages
┏━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━┓
┃ Component ┃ Package Name      ┃
┡━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━┩
│ Backend   │ Products.CMFPlone │
│ Frontend  │ @plone/volto      │
└───────────┴───────────────────┘
```

repoplone found two {term}`components <component>`, the backend and the frontend, without any `[[component]]` table.
It derived them from the packages.

Commit the file.

```shell
git add repository.toml
git commit -m "Describe the repository for repoplone"
```

(tutorial-adopt-preview)=

## Preview a changelog

Write one news fragment for each package.

```shell
echo "Add a content type for events." > backend/news/1.feature
echo "Show events on the home page." > frontend/packages/volto-my-site/news/2.feature
git add .
git commit -m "Add events"
```

See the entry a release would write in the repository changelog.

```shell
uvx repoplone@{{ repoplone_version }} changelog preview
```

```console
==================================================
## 1.0.0 (2026-12-04)

### my.site

#### Features

- Add a content type for events. (#1)




### volto-my-site

#### Features

- Show events on the home page. (#2)




==================================================
```

Notice that the entry gathers both packages, each under its own name.

(tutorial-adopt-rehearse)=

## Rehearse a release

Run the release with `--dry-run`, and answer `y` to each question.

<!-- check: stdin y y y y -->
```shell
uvx repoplone@{{ repoplone_version }} release --dry-run minor
```

```console
Release my-site

Warnings:
- GITHUB_TOKEN is not present or does not have correct permissions. GitHub release will be skipped. Set the environment variable or authenticate with the `gh` CLI.
   Do you want to continue the release? [y/n] (y):
01/07 Display Changelog
   ==================================================
   ## 1.1.0 (2026-12-04)

   ### my.site

   #### Features

   - Add a content type for events. (#1)




   ### volto-my-site

   #### Features

   - Show events on the home page. (#2)




   ==================================================
   Continue? [y/n] (y):
02/07 Next version
   - Bump version from 1.0.0 to 1.1.0
   Continue? [y/n] (y):
03/07 Update repository components
   - Would update ~/my-site/CHANGELOG.md file
   - Would update ~/my-site/version.txt file
   - Would update ~/my-site/docker-compose.yml file

04/07 Release Python packages
   - Released my.site: 1.1.0

05/07 Release Node packages
   - Released volto-my-site: 1.1.0

06/07 Commit changes, create tag
   - Skipped creating tag 1.1.0

07/07 Summary and goodbye
   - Completed the release of version 1.1.0 from version 1.0.0
   Continue? [y/n] (y):
```

The dry run walked through every step.
It wrote no file, committed nothing, and created no tag.

```shell
git status --short
git tag
```

Both commands print nothing.

<!-- check: stop -->

The project is now described, checked, and ready to release.

```{seealso}
- {doc}`release-a-backend-and-frontend`, to release this project.
- {doc}`/reference/repository-toml`, for every key of the file you wrote.
- {doc}`/explanation/components`, for how repoplone derives the components.
```
