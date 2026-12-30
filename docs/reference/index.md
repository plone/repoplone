---
myst:
  html_meta:
    "description": "Reference for repoplone: commands, repository.toml, release steps, CI outputs, environment variables, and exit codes."
    "property=og:description": "Reference for repoplone: commands, repository.toml, release steps, CI outputs, environment variables, and exit codes."
    "property=og:title": "Reference"
    "keywords": "Plone, repoplone, reference"
---

(reference-index)=

# Reference

These pages list facts: every command, every key, every step.
They explain nothing: the {doc}`/explanation/index` pages do.

{doc}`cli`
: Every command, with its arguments, options, and defaults.

{doc}`repository-toml`
: Every key of a specification 2 `repository.toml`: the repository, its packages, its apps, its news fragments, and its release pipeline.

{doc}`repository-toml-spec-1`
: The keys of a specification 1 file, the format of repoplone 1, and the specification 2 form of each.

{doc}`release-steps`
: The built-in release steps, what each one reads and writes, what a dry run does, and the contract of a `local_step`.

{doc}`user-config`
: The keys of the user configuration file, the arguments of a hook, and the errors that stop a release.

{doc}`github-outputs`
: The outputs of `settings github-outputs` and `changelog check` for GitHub Actions, and the JSON report of `changelog check`.

{doc}`github-actions`
: The inputs and outputs of the `settings` and `packages` composite actions, and the repoplone version they run.

{doc}`requirements`
: Platforms, Python, the tools each command needs, the `Makefile` targets, and the setup of a Node package release.

{doc}`environment-variables`
: The environment variables repoplone reads, the commands it runs, and the network endpoints it reads.

{doc}`exit-codes`
: The exit code of each command, and the situations that produce it.

```{toctree}
:maxdepth: 1
:hidden:

cli
repository-toml
repository-toml-spec-1
release-steps
user-config
github-outputs
github-actions
requirements
environment-variables
exit-codes
```
