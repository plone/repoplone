---
myst:
  html_meta:
    "description": "Upgrade Plone and Volto in a project with repoplone: compare the versions in use with the latest releases, upgrade the backend and the frontend, and record the change."
    "property=og:description": "Upgrade Plone and Volto in a project with repoplone: compare the versions in use with the latest releases, upgrade the backend and the frontend, and record the change."
    "property=og:title": "Upgrade a project"
    "keywords": "Plone, repoplone, tutorial, upgrade, Plone, Volto, constraints, deps"
---

(tutorial-upgrade)=

# Upgrade a project

In this tutorial, we will upgrade Plone in the backend and Volto in the frontend of a project.
We will compare the versions in use with the latest releases.
Then we will upgrade each app to a version we choose, and record the upgrade for the next release.

We start from the project of {doc}`adopt-in-an-existing-project`.
Follow that tutorial first, and stay in its `my-site` folder.
repoplone reads the versions from PyPI, npm, and `dist.plone.org`.
You need a network connection.

(tutorial-upgrade-check)=

## Compare the versions

Ask repoplone which versions the apps use, and which are the latest.

<!-- check: start -->
<!-- check: after tutorials/adopt-in-an-existing-project.md -->

```shell
uvx repoplone@{{ repoplone_version }} deps check
```

The table has one row per app.
`Current Version` is the version the project pins: Plone 6.1.1 in the backend, and Volto 18.10.0 in the frontend.
`Latest Version` is the newest release on `dist.plone.org` for Plone, or on PyPI or npm for the other packages, which changes over time.

We will upgrade to the next patch release of each, a small and safe step.

(tutorial-upgrade-backend)=

## Upgrade Plone

Upgrade the backend to Plone 6.1.2.

```shell
uvx repoplone@{{ repoplone_version }} deps upgrade backend 6.1.2
```

```console
Upgrade Products.CMFPlone (Backend) from 6.1.1 to 6.1.2
Getting Products.CMFPlone constraints for version 6.1.2
- Products.CMFPlone (Backend) at version 6.1.2.
 - Will update lockfile by running 'make backend-install'


Now, please, add a news entry in ~/my-site/backend/news.
```

repoplone changed the pin in `backend/pyproject.toml`.

```shell
grep CMFPlone backend/pyproject.toml
```

```console
    "Products.CMFPlone==6.1.2",
    "Products.CMFPlone==6.1.2",
```

The pin shows twice: once in the dependencies, and once in the constraints that come next.

It also wrote the versions that Plone 6.1.2 was tested with, as uv constraints.
uv then installs those exact versions of every Plone package.

```shell
grep -A 3 "constraint-dependencies" backend/pyproject.toml
```

```console
constraint-dependencies = [
    "AccessControl==7.2",
    "Acquisition==6.1",
    "AuthEncoding==6.0",
```

Then it ran `make backend-install`, which updates the lockfile in a real project.

(tutorial-upgrade-frontend)=

## Upgrade Volto

Upgrade the frontend to Volto 18.10.1.

```shell
uvx repoplone@{{ repoplone_version }} deps upgrade frontend 18.10.1
```

```console
Upgrade @plone/volto (Frontend) from 18.10.0 to 18.10.1
- @plone/volto (Frontend) at version 18.10.1.
 - Will update lockfile by running 'make frontend-install'


Now, please, add a news entry in ~/my-site/frontend/packages/volto-my-site/news.
```

This time, the pin lives in `frontend/mrs.developer.json`.

```shell
grep tag frontend/mrs.developer.json
```

```console
    "tag": "18.10.1"
```

Volto versions follow semantic versioning.
A pre-release of Volto is written like `19.0.0-alpha.7`, not `19.0.0a7`.

(tutorial-upgrade-record)=

## Record the upgrade

Both commands ended by asking for a news entry.
Write one for each app, then commit the upgrade.

```shell
echo "Upgrade Plone to 6.1.2." > backend/news/4.feature
echo "Upgrade Volto to 18.10.1." > frontend/packages/volto-my-site/news/4.feature
git add .
git commit -m "Upgrade Plone and Volto"
```

Ask for the versions of the base packages again.

```shell
uvx repoplone@{{ repoplone_version }} versions dependencies
```

```console
          Dependencies versions
┏━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━┓
┃ Section  ┃ Name              ┃ Version ┃
┡━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━┩
│ Backend  │ Products.CMFPlone │ 6.1.2   │
│ Frontend │ @plone/volto      │ 18.10.1 │
└──────────┴───────────────────┴─────────┘
```

The next release of the project carries the upgrade.
Preview the changelog entry it will write.

```shell
uvx repoplone@{{ repoplone_version }} changelog preview
```

```console
==================================================
## 1.0.0 (2026-12-04)

### my.site

#### Features

- Add a content type for events. (#1)
- Upgrade Plone to 6.1.2. (#4)

### volto-my-site

#### Features

- Show events on the home page. (#2)
- Upgrade Volto to 18.10.1. (#4)
==================================================
```

<!-- check: stop -->

```{seealso}
- {doc}`/how-to/upgrade-plone-or-volto`, for the other ways to pin a base package.
- {doc}`/how-to/upgrade-a-volto-distribution`, when the frontend builds on a Volto distribution.
- {doc}`release-a-backend-and-frontend`, to release the project.
```
