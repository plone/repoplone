---
myst:
  html_meta:
    "description": "Keep running repoplone 1 on a repository that is not ready for repoplone 2: pin it, know what differs, and report bugs."
    "property=og:description": "Keep running repoplone 1 on a repository that is not ready for repoplone 2: pin it, know what differs, and report bugs."
    "property=og:title": "Stay on repoplone 1"
    "keywords": "Plone, repoplone, repoplone 1, 1.x, pin, specification 1"
---

(how-to-stay-on-repoplone-1)=

# Stay on repoplone 1

This guide shows you how to keep a repository on repoplone 1 until you are ready to migrate.
The rest of this site documents repoplone 2.

(how-to-stay-on-repoplone-1-pin)=

## Pin repoplone 1

Ask uv for a version below 2.

```shell
uvx --from "repoplone<2" repoplone versions current
```

In a project's development dependencies, use the same range.

```toml
[dependency-groups]
dev = [
    "repoplone<2",
]
```

repoplone 1 runs on Python 3.10 or later.

(how-to-stay-on-repoplone-1-differences)=

## Know what differs from this site

repoplone 1 reads only specification 1 of `repository.toml`.
{doc}`/reference/repository-toml-spec-1` lists its keys.

Its commands carry the same names as in repoplone 2, with these differences.

- `repoplone changelog` prints the draft of the changelog entry.
  repoplone 2 moved it to `repoplone changelog preview`.
- `changelog check`, `settings migrate`, and `settings github-outputs` do not exist.
- A repository has one Python package and one Node package at most, and no `[[component]]` tables.

The guides on this site use repoplone 2 commands and specification 2 files.
Follow them only after you migrate.

(how-to-stay-on-repoplone-1-bugs)=

## Report a bug

repoplone 1 is maintained on the `1.x` branch of the repository.
Bug fixes go there first.
When you open an issue, give the version that `repoplone --version` prints.

```{seealso}
- {doc}`migrate-from-1x`, when you are ready to move to repoplone 2.
- The [changelog](https://github.com/plone/repoplone/blob/1.x/CHANGELOG.md) of the `1.x` branch.
```
