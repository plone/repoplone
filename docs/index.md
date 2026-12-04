---
myst:
  html_meta:
    "description": "repoplone releases and maintains Plone project repositories: one repository.toml, one version, one release command for every Python and Node package."
    "property=og:description": "repoplone releases and maintains Plone project repositories: one repository.toml, one version, one release command for every Python and Node package."
    "property=og:title": "repoplone"
    "keywords": "Plone, repoplone, release, monorepo, Volto, Aurora, towncrier, uv, npm, CLI"
---

(index)=

# repoplone

repoplone releases and maintains the repository of a Plone project.

A Plone project repository holds a Python backend, one or more Node frontends, and the files that deploy them.
repoplone reads one file, `repository.toml`, that describes all of it.
From that file, one command versions, changelogs, and publishes every package together.
Other commands keep Plone, Volto, and Aurora up to date, and feed your CI.

```{admonition} Alpha
:class: warning
repoplone 2 is in alpha.
Its commands and its `repository.toml` specification can change before 2.0.0.
Read the {doc}`changelog` before you upgrade.
```

(index-start)=

## Start here

{doc}`start/index` gives the path that fits your repository: a cookieplone project, an add-on or a package, a repository on repoplone 1, or CI.
{doc}`explanation/index` describes the problems repoplone solves, and the codebases it serves.

`````{grid} 1 1 2 2
:gutter: 3

````{grid-item-card} 🧭 Get started
:link: start/index
:link-type: doc

Pick the path for your repository, and learn the words this documentation uses.
````

````{grid-item-card} 💡 Why repoplone
:link: explanation/index
:link-type: doc

The work every Plone project release repeats, and how repoplone takes it over.
````

````{grid-item-card} 🚀 Your first release
:link: tutorials/first-release
:link-type: doc

Describe a project in `repository.toml`, write a news fragment, and run a release without publishing anything.
````

````{grid-item-card} 🛠️ How-to guides
:link: how-to/index
:link-type: doc

Release, upgrade Plone or Volto, check news fragments in CI, declare several frontends, and more.
````

````{grid-item-card} 📖 Reference
:link: reference/index
:link-type: doc

Every command, every `repository.toml` key, every release step, and every environment variable.
````
`````

(index-try)=

## Try it now

You need [uv](https://docs.astral.sh/uv/).
Run repoplone from any folder, without installing it.

<!-- check: start -->

```shell
uvx repoplone@{{ repoplone_version }} --version
```

```console
repoplone {{ repoplone_version }}
```

<!-- check: stop -->

At the root of a repository that has a `repository.toml` file, ask for its versions.

```shell
uvx repoplone@{{ repoplone_version }} versions current
```

It prints the version of the repository and of each of its packages.
{doc}`tutorials/first-release` creates such a repository in a few minutes.

```{toctree}
:maxdepth: 2
:hidden:

start/index
explanation/index
tutorials/index
how-to/index
reference/index
glossary
changelog
```
