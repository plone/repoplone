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

Read {doc}`explanation/why-repoplone` first.
It describes the problems repoplone solves, and why a Plone project needs a tool for them.

`````{grid} 1 1 2 2
:gutter: 3

````{grid-item-card} 💡 Why repoplone
:link: explanation/why-repoplone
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
Run this command at the root of a repository that has a `repository.toml` file.

```shell
uvx repoplone versions current
```

It prints the version of the repository and of each of its packages.

```{toctree}
:caption: Explanation
:maxdepth: 2
:hidden:

explanation/index
```

```{toctree}
:caption: Tutorials
:maxdepth: 2
:hidden:

tutorials/index
```

```{toctree}
:caption: How-to guides
:maxdepth: 2
:hidden:

how-to/index
```

```{toctree}
:caption: Reference
:maxdepth: 2
:hidden:

reference/index
glossary
changelog
```
