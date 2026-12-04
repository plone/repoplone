---
myst:
  html_meta:
    "description": "Learn repoplone by doing: a first release of a Plone project, without publishing anything."
    "property=og:description": "Learn repoplone by doing: a first release of a Plone project, without publishing anything."
    "property=og:title": "Tutorials"
    "keywords": "Plone, repoplone, tutorials"
---

(tutorials-index)=

# Tutorials

A tutorial walks you through a complete task, from start to finish.
It never publishes anything.
You need a terminal, [uv](https://docs.astral.sh/uv/), git, and make.

Follow them in this order.

{doc}`first-release`
: Describe a small package in `repository.toml`, write a news fragment, and release it on your own machine.
  You see every step of a release.

{doc}`adopt-in-an-existing-project`
: Bring repoplone to a Plone project with a backend and a frontend, check how it reads the project, and rehearse a release.

{doc}`release-a-backend-and-frontend`
: Release that project to a remote, read what changed, and recover from a release whose push fails.

{doc}`upgrade-a-project`
: Upgrade Plone and Volto in that project, and record the upgrade for the next release.

The last two tutorials go on from the project of the second.

```{toctree}
:maxdepth: 1
:hidden:

first-release
adopt-in-an-existing-project
release-a-backend-and-frontend
upgrade-a-project
```
